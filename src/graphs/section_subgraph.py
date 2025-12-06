"""
Section Processing Sub-Graph

LangGraph sub-graph for processing a single policy section through:
1. Parse section → extract rules
2. Check completeness for section
3. Generate missing rules (if incomplete, loop back)
4. Finalize when complete

This sub-graph is invoked in parallel for each section by the parent graph.
"""
from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph

from models.policy_rules import PolicyRule
from models.policy_validation import SectionInfo, SectionCompletenessResult
from agents.policy.parser import ParserAgent
from agents.policy.completeness_validator import CompletenessValidator
from agents.policy.refiner import RefinerAgent


# === Section Sub-Graph State ===

class SectionProcessingState(TypedDict):
    """State for per-section processing sub-graph."""
    # Input (from parent via Send)
    section: SectionInfo
    section_idx: int
    max_iterations: int

    # Section-specific processing state
    section_rules: list[PolicyRule]
    section_completeness: Optional[SectionCompletenessResult]
    iteration_count: int

    # Output
    is_complete: bool
    final_rules: list[PolicyRule]


# === Section Sub-Graph Node Functions ===

def parse_section_node(state: SectionProcessingState) -> dict:
    """Parse rules from the section."""
    parser = ParserAgent()
    section = state["section"]
    idx = state["section_idx"]

    print(f"[Section {idx + 1}] Parsing: {section.section_title}")
    rules = parser.parse_section(section)

    # Prefix rule IDs for section attribution
    for rule in rules:
        rule.rule_id = f"S{idx + 1}-{rule.rule_id}"

    print(f"[Section {idx + 1}] Extracted {len(rules)} rules")

    return {
        "section_rules": rules,
        "iteration_count": 0,
    }


def check_section_completeness_node(state: SectionProcessingState) -> dict:
    """Check completeness for this section only."""
    validator = CompletenessValidator()
    section = state["section"]
    rules = state["section_rules"]
    idx = state["section_idx"]
    iteration = state["iteration_count"]

    print(f"[Section {idx + 1}] Checking completeness (iteration {iteration}, {len(rules)} rules)")

    result = validator.validate_section(
        rules=rules,
        section_content=section.content,
        section_title=section.section_title
    )

    # Store iteration in result for tracking
    result.iteration = iteration

    status = "COMPLETE" if result.is_complete else f"INCOMPLETE - {len(result.missing_areas)} missing areas"
    print(f"[Section {idx + 1}] Completeness: {status}")

    return {
        "section_completeness": result,
        "is_complete": result.is_complete,
    }


def generate_section_missing_node(state: SectionProcessingState) -> dict:
    """Generate missing rules for this section."""
    refiner = RefinerAgent()
    section = state["section"]
    completeness = state["section_completeness"]
    existing_rules = state["section_rules"]
    idx = state["section_idx"]
    iteration = state["iteration_count"]

    print(f"[Section {idx + 1}] Generating missing rules (iteration {iteration + 1})")
    print(f"[Section {idx + 1}] Missing areas: {completeness.missing_areas}")

    new_rules = refiner.generate_section_missing_rules(
        missing_areas=completeness.missing_areas,
        section_content=section.content,
        section_title=section.section_title,
        existing_rules=existing_rules
    )

    # Prefix new rule IDs and merge with existing
    for rule in new_rules:
        if not rule.rule_id.startswith(f"S{idx + 1}-"):
            rule.rule_id = f"S{idx + 1}-{rule.rule_id}"

    # Merge: use dict to dedupe by rule_id
    merged = {r.rule_id: r for r in existing_rules}
    for rule in new_rules:
        merged[rule.rule_id] = rule

    merged_rules = list(merged.values())
    print(f"[Section {idx + 1}] Generated {len(new_rules)} new rules, total now: {len(merged_rules)}")

    return {
        "section_rules": merged_rules,
        "iteration_count": iteration + 1,
    }


def finalize_section_node(state: SectionProcessingState) -> dict:
    """Finalize section processing, prepare output for parent graph."""
    idx = state["section_idx"]
    rules = state["section_rules"]
    iteration = state["iteration_count"]

    print(f"[Section {idx + 1}] Finalized with {len(rules)} rules after {iteration} iterations")

    return {
        "final_rules": rules,
        "is_complete": True,
    }


# === Section Sub-Graph Conditional Edge ===

def should_continue_section(state: SectionProcessingState) -> str:
    """Decide whether to generate more rules or finalize."""
    completeness = state["section_completeness"]
    iteration = state["iteration_count"]
    max_iter = state["max_iterations"]
    idx = state["section_idx"]

    if completeness and not completeness.is_complete:
        if iteration < max_iter:
            print(f"[Section {idx + 1}] Incomplete, generating missing rules...")
            return "generate_missing"
        else:
            print(f"[Section {idx + 1}] Max iterations ({max_iter}) reached, finalizing with current rules")

    return "finalize"


# === Build Section Sub-Graph ===

def create_section_subgraph() -> CompiledStateGraph:
    """
    Create the per-section processing sub-graph.

    Flow:
    parse_section → check_completeness → (generate_missing ↔ check_completeness) → finalize

    Returns:
        Compiled sub-graph ready for invocation
    """
    subgraph = StateGraph(SectionProcessingState)

    # Add nodes
    subgraph.add_node("parse_section", parse_section_node)
    subgraph.add_node("check_completeness", check_section_completeness_node)
    subgraph.add_node("generate_missing", generate_section_missing_node)
    subgraph.add_node("finalize", finalize_section_node)

    # Set entry point
    subgraph.set_entry_point("parse_section")

    # Edges
    subgraph.add_edge("parse_section", "check_completeness")

    # Conditional loop: check_completeness → generate_missing OR finalize
    subgraph.add_conditional_edges(
        "check_completeness",
        should_continue_section,
        {
            "generate_missing": "generate_missing",
            "finalize": "finalize",
        }
    )

    # Loop back: generate_missing → check_completeness
    subgraph.add_edge("generate_missing", "check_completeness")

    # Terminal
    subgraph.add_edge("finalize", END)

    return subgraph.compile()


# Pre-compile the subgraph (singleton for performance)
SECTION_SUBGRAPH = create_section_subgraph()