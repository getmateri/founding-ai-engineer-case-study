"""
Rule Creation Graph

LangGraph workflow for parsing policy documents, creating rules,
validating completeness and accuracy, and saving validated rules.

Uses LangGraph's Send API for parallel execution of:
- Section processing (fan-out to multiple sub-graph instances, each handling parse → completeness → refine loop)
- Rule validation (fan-out to multiple validator instances)
"""
import os
import time
import operator
from typing import TypedDict, Annotated, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Send

from models.policy_rules import (
    PolicyRule,
)

from models.policy_validation import (
    SectionInfo,
    RuleValidationMetadata,
    ConflictResolutionMetadata,
)
from utils.policy_files import (
    load_policy_document,
    parse_sections,
    save_rule,
    clear_rules_directory,
)
from graphs.section_subgraph import SECTION_SUBGRAPH, SectionProcessingState
from graphs.validation_subgraph import VALIDATION_SUBGRAPH, RuleValidationSubgraphState
from graphs.conflict_subgraph import CONFLICT_RESOLUTION_SUBGRAPH, ConflictResolutionState




# === State Definitions ===

def _rules_reducer(existing: list[PolicyRule], new: list[PolicyRule]) -> list[PolicyRule]:
    """
    Custom reducer for all_rules that merges rule lists by rule_id.

    Merge logic:
    - If a rule_id exists in both lists → replace with the new version
    - If a rule_id only exists in new → add it
    - If a rule_id only exists in existing → keep it

    This handles both:
    - Parallel aggregation: Rule IDs are prefixed with section index in
      the section sub-graph (e.g., S1-ECON-001) to ensure uniqueness, so
      no overwrites occur during aggregation.
    - Rule updates: fix_invalid_rules uses exact rule_ids to replace rules.
    """
    if not existing:
        return new
    if not new:
        return existing

    # Build a map of existing rules by ID
    merged = {rule.rule_id: rule for rule in existing}

    # Merge new rules (overwrite if ID exists, add if new)
    for rule in new:
        merged[rule.rule_id] = rule

    return list(merged.values())


class RuleCreationState(TypedDict):
    """State for the rule creation workflow.

    Uses custom reducers for automatic list aggregation from parallel node executions.
    """
    # Input
    policy_path: str
    policy_content: str
    sections: list[SectionInfo]
    rules_dir: str

    # Processing state - uses custom reducer for parallel aggregation & updates
    all_rules: Annotated[list[PolicyRule], _rules_reducer]

    # Validation state - uses operator.add for parallel aggregation
    validation_metadata: Annotated[list[RuleValidationMetadata], operator.add]

    # Conflict resolution state
    conflict_metadata: ConflictResolutionMetadata

    # Control flow
    max_refinement_iterations: int

    # Output
    saved_rules: list[str]  # Paths to saved rule files
    status: str
    errors: list[str]


class RuleValidationSendState(TypedDict):
    """State passed to each parallel rule validation subgraph via Send."""
    rule: PolicyRule
    rule_idx: int
    policy_content: str
    max_iterations: int


class SectionSendState(TypedDict):
    """State passed to each parallel section sub-graph processor via Send."""
    section: SectionInfo
    section_idx: int
    max_iterations: int


# === Node Functions ===

def initialize_state(state: RuleCreationState) -> dict:
    """Initialize the workflow state by loading and parsing the policy"""
    policy_content = load_policy_document(state["policy_path"])
    sections = parse_sections(policy_content)

    # Clear existing rules
    rules_dir = state.get("rules_dir", "rules")
    clear_rules_directory(rules_dir)

    print(f"Initialized: found {len(sections)} sections to parse")

    return {
        **state,
        "policy_content": policy_content,
        "sections": sections,
        "all_rules": [],
        "validation_metadata": [],
        "conflict_metadata": None,
        "saved_rules": [],
        "status": "initialized",
        "errors": [],
    }


def process_conflicts_with_subgraph(state: RuleCreationState) -> dict:
    """
    Wrapper node that invokes the conflict resolution sub-graph.

    This handles the entire conflict detection and resolution loop:
    1. Check for conflicts between all rules
    2. If conflicts found, refine conflicting rules in parallel
    3. Re-check for conflicts, loop until resolved or max iterations
    4. Return final rules with conflict metadata
    """
    print("Starting conflict resolution subgraph...")

    subgraph_input: ConflictResolutionState = {
        "all_rules": state["all_rules"],
        "policy_content": state["policy_content"],
        "max_iterations": state.get("max_refinement_iterations", 3),
        "current_rules": state["all_rules"],
        "conflict_result": None,
        "iteration_count": 0,
        "has_conflicts": False,
        "initial_conflict_count": 0,
        "final_rules": [],
        "conflict_metadata": None,
    }

    result = CONFLICT_RESOLUTION_SUBGRAPH.invoke(subgraph_input)

    return {
        "all_rules": result["final_rules"],
        "conflict_metadata": result["conflict_metadata"],
        "status": "conflicts_resolved",
    }


def save_all_rules(state: RuleCreationState) -> RuleCreationState:
    """Save all validated rules to JSON files"""
    rules_dir = state.get("rules_dir", "rules")
    os.makedirs(rules_dir, exist_ok=True)

    saved_paths = []

    for rule in state["all_rules"]:
        path = save_rule(rule, rules_dir)
        saved_paths.append(path)
        print(f"Saved: {path}")

    return {
        **state,
        "saved_rules": saved_paths,
        "status": "complete",
    }


# === Parallel Node Functions ===

def process_section_with_subgraph(state: SectionSendState) -> dict:
    """
    Wrapper node that invokes the section sub-graph.

    This is the target of Send() calls. It:
    1. Transforms Send state to subgraph input
    2. Invokes the compiled subgraph (which handles parse → completeness → refine loop)
    3. Returns only the fields that match parent reducers

    Each section runs its own completeness loop independently and in parallel.
    """
    # Build subgraph input from Send state
    subgraph_input: SectionProcessingState = {
        "section": state["section"],
        "section_idx": state["section_idx"],
        "max_iterations": state["max_iterations"],
        "section_rules": [],
        "section_completeness": None,
        "iteration_count": 0,
        "is_complete": False,
        "final_rules": [],
    }

    # Invoke the compiled subgraph
    result = SECTION_SUBGRAPH.invoke(subgraph_input)

    # Return ONLY the field that matches parent's reducer
    # The parent expects "all_rules" with _rules_reducer
    return {"all_rules": result["final_rules"]}


def process_rule_with_subgraph(state: RuleValidationSendState) -> dict:
    """
    Wrapper node that invokes the validation sub-graph.

    This is the target of Send() calls. It:
    1. Transforms Send state to subgraph input
    2. Invokes the compiled subgraph (which handles validate → check → refine → loop)
    3. Returns only the fields that match parent reducers

    Each rule runs its own validation loop independently and in parallel.
    """
    # Build subgraph input from Send state
    subgraph_input: RuleValidationSubgraphState = {
        "rule": state["rule"],
        "rule_idx": state["rule_idx"],
        "policy_content": state["policy_content"],
        "max_iterations": state["max_iterations"],
        "current_rule": state["rule"],
        "validation_result": None,
        "iteration_count": 0,
        "is_valid": False,
        "final_rule": state["rule"],
        "validation_metadata": None,
    }

    # Invoke the compiled subgraph
    result = VALIDATION_SUBGRAPH.invoke(subgraph_input)

    # Return fields that match parent's reducers
    # The parent expects:
    # - "all_rules" with _rules_reducer (for updated rules)
    # - "validation_metadata" with operator.add
    return {
        "all_rules": [result["final_rule"]],
        "validation_metadata": [result["validation_metadata"]],
    }


# === Fan-Out Functions (for Send API) ===

def distribute_to_section_processors(state: RuleCreationState) -> list[Send]:
    """
    Fan out: send each section to parallel sub-graph processor instances.

    Each Send invokes process_section_with_subgraph which runs the complete
    section processing sub-graph (parse → completeness check → generate missing → loop).

    Returns a list of Send objects, one per section. LangGraph will
    execute all sub-graphs in parallel.
    """
    sections = state["sections"]
    max_iterations = state.get("max_refinement_iterations", 3)

    print(f"Distributing {len(sections)} sections to parallel sub-graph processors...")

    return [
        Send("process_section_with_subgraph", {
            "section": section,
            "section_idx": idx,
            "max_iterations": max_iterations,
        })
        for idx, section in enumerate(sections)
    ]


def distribute_to_validators(state: RuleCreationState) -> list[Send]:
    """
    Fan out: send each rule to parallel validation subgraph instances.

    Returns a list of Send objects, one per rule. LangGraph will
    execute all process_rule_with_subgraph nodes in parallel.
    Each subgraph handles its own validation/refinement loop.
    """
    rules = state["all_rules"]
    policy_content = state["policy_content"]
    max_iterations = state.get("max_refinement_iterations", 3)

    print(f"Distributing {len(rules)} rules to parallel validation subgraphs...")

    return [
        Send("process_rule_with_subgraph", {
            "rule": rule,
            "rule_idx": idx,
            "policy_content": policy_content,
            "max_iterations": max_iterations,
        })
        for idx, rule in enumerate(rules)
    ]


# === Graph Builder ===

def create_rule_creation_graph():
    """
    Create the LangGraph workflow for rule creation with parallel execution.

    Workflow with three sub-graphs:
    1. Initialize -> Fan-out to parallel section sub-graph processors
       (each sub-graph handles: parse → completeness check → generate missing → loop)
    2. Fan-in: all section sub-graphs converge when complete
    3. Fan-out to parallel validation sub-graphs
       (each sub-graph handles: validate → check → refine → loop)
    4. Fan-in: all validation sub-graphs converge when complete
    5. Conflict resolution sub-graph
       (handles: check conflicts → refine conflicting rules in parallel → loop)
    6. Save rules

    Uses LangGraph's Send API for map-reduce style parallelism.
    Each section, each rule validation, and conflict resolution runs its own loop.
    """
    workflow = StateGraph(RuleCreationState)

    # Add nodes
    workflow.add_node("initialize", initialize_state)
    workflow.add_node("process_section_with_subgraph", process_section_with_subgraph)
    workflow.add_node("distribute_validation", lambda state: state)  # Pass-through node
    workflow.add_node("process_rule_with_subgraph", process_rule_with_subgraph)
    workflow.add_node("resolve_conflicts", process_conflicts_with_subgraph)
    workflow.add_node("save_rules", save_all_rules)

    # Set entry point
    workflow.set_entry_point("initialize")

    # === Section Processing: Fan-out to parallel sub-graph processors ===
    # Each sub-graph handles its own parse → completeness → refine loop
    workflow.add_conditional_edges(
        "initialize",
        distribute_to_section_processors,
        ["process_section_with_subgraph"]
    )
    # Fan-in: all section sub-graphs converge directly to validation distribution
    workflow.add_edge("process_section_with_subgraph", "distribute_validation")

    # === Validation: Fan-out to parallel validation sub-graphs ===
    # Each sub-graph handles its own validate → check → refine loop
    workflow.add_conditional_edges(
        "distribute_validation",
        distribute_to_validators,
        ["process_rule_with_subgraph"]
    )
    # Fan-in: all validation sub-graphs converge to conflict resolution
    workflow.add_edge("process_rule_with_subgraph", "resolve_conflicts")

    # === Conflict Resolution: Sub-graph handles its own loop ===
    workflow.add_edge("resolve_conflicts", "save_rules")

    # === Final Step ===
    workflow.add_edge("save_rules", END)

    # Compile with memory saver for checkpointing
    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)


def run_rule_creation(
    policy_path: str,
    rules_dir: str = "rules",
    max_iterations: int = 3
) -> Optional[RuleCreationState]:
    """
    Run the rule creation workflow.

    Args:
        policy_path: Path to the policy markdown file
        rules_dir: Directory to save rules
        max_iterations: Maximum refinement iterations

    Returns:
        Final state with created rules
    """
    graph = create_rule_creation_graph()

    initial_state = {
        "policy_path": policy_path,
        "policy_content": "",
        "sections": [],
        "rules_dir": rules_dir,
        "all_rules": [],
        "validation_metadata": [],
        "conflict_metadata": None,
        "max_refinement_iterations": max_iterations,
        "saved_rules": [],
        "status": "pending",
        "errors": [],
    }

    # Run the graph
    config = {"configurable": {"thread_id": "rule_creation_1"}}
    final_state = None

    graph_image = graph.get_graph().draw_mermaid_png()
    with open("img/current_implementation_policy_parser.png", "wb") as f:
        f.write(graph_image)

    # Time tracking
    graph_start_time = time.time()
    node_timings: dict[str, float] = {}
    current_step_name: Optional[str] = None
    step_start_time: Optional[float] = None

    # Nodes that run in parallel - group them under a single timing entry
    parallel_nodes = {"process_section_with_subgraph", "process_rule_with_subgraph"}

    for state in graph.stream(initial_state, config):
        # Get the actual state from the node output
        for node_name, node_state in state.items():
            # Determine the step name (group parallel nodes)
            if node_name in parallel_nodes:
                step_name = f"{node_name} (parallel)"
            else:
                step_name = node_name

            # If we're starting a new step, record timing for the previous step
            if current_step_name is not None and current_step_name != step_name and step_start_time is not None:
                elapsed = time.time() - step_start_time
                if current_step_name in node_timings:
                    # For repeated nodes (loops), accumulate time
                    node_timings[current_step_name] += elapsed
                else:
                    node_timings[current_step_name] = elapsed
                print(f"  ⏱️  {current_step_name}: {elapsed:.2f}s")

            # Start timing the new step
            if current_step_name != step_name:
                current_step_name = step_name
                step_start_time = time.time()

            final_state = node_state
            print(f"\n[{node_name}]")
            for key, value in node_state.items():
                val_str = str(value)
                truncated = val_str[:100] + "..." if len(val_str) > 100 else val_str
                print(f"  {key}: {truncated}")

    # Record timing for the last step
    if current_step_name is not None and step_start_time is not None:
        elapsed = time.time() - step_start_time
        if current_step_name in node_timings:
            node_timings[current_step_name] += elapsed
        else:
            node_timings[current_step_name] = elapsed
        print(f"  ⏱️  {current_step_name}: {elapsed:.2f}s")

    total_elapsed = time.time() - graph_start_time

    # Print timing summary
    print("\n" + "=" * 60)
    print("TIMING SUMMARY")
    print("=" * 60)
    for step_name, elapsed in node_timings.items():
        print(f"  {step_name}: {elapsed:.2f}s")
    print("-" * 60)
    print(f"  TOTAL: {total_elapsed:.2f}s")
    print("=" * 60)

    return final_state
