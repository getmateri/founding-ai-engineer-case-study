"""
Conflict Resolution Sub-Graph

LangGraph sub-graph for detecting and resolving conflicts between rules:
1. Check for conflicts across all rules
2. Identify conflicting rules and build merged feedback
3. Refine conflicting rules in parallel
4. Re-check for conflicts (loop)
5. Finalize when no conflicts or max iterations reached

Rules with unresolved conflicts after max iterations are marked for human review.
"""
from typing import TypedDict, Optional, Annotated
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Send

from models.policy_rules import PolicyRule
from models.policy_validation import (
    ConflictCheckResult,
    ConflictResolutionMetadata,
)
from agents.policy.accuracy_validator import AccuracyValidator
from agents.policy.refiner import RefinerAgent


# === Reducers ===

def _rules_reducer(existing: list[PolicyRule], new: list[PolicyRule]) -> list[PolicyRule]:
    """
    Custom reducer for current_rules that merges rule lists by rule_id.

    Same logic as create_rules.py - refined rules replace originals by ID.
    """
    if not existing:
        return new
    if not new:
        return existing

    merged = {rule.rule_id: rule for rule in existing}
    for rule in new:
        merged[rule.rule_id] = rule

    return list(merged.values())


# === State Definitions ===

class ConflictResolutionState(TypedDict):
    """State for conflict resolution subgraph."""
    # Input
    all_rules: list[PolicyRule]
    policy_content: str
    max_iterations: int

    # Processing state - uses reducer for parallel refinement fan-in
    current_rules: Annotated[list[PolicyRule], _rules_reducer]
    conflict_result: Optional[ConflictCheckResult]
    iteration_count: int
    has_conflicts: bool
    initial_conflict_count: int  # Track for metadata

    # Output
    final_rules: list[PolicyRule]
    conflict_metadata: ConflictResolutionMetadata


class RuleConflictRefineSendState(TypedDict):
    """State passed to each parallel rule refinement via Send."""
    rule: PolicyRule
    feedback: str  # Merged conflict descriptions/resolutions
    policy_content: str


# === Node Functions ===

def check_conflicts_node(state: ConflictResolutionState) -> dict:
    """Check for conflicts between all rules."""
    validator = AccuracyValidator()
    rules = state.get("current_rules") or state["all_rules"]
    iteration = state.get("iteration_count", 0)

    print(f"[Conflict Check] Iteration {iteration}: Checking {len(rules)} rules for conflicts...")

    result = validator.check_conflicts(rules, state["policy_content"])

    conflict_count = len(result.conflicts) if result.has_conflicts else 0
    status = f"{conflict_count} conflicts found" if result.has_conflicts else "No conflicts"
    print(f"[Conflict Check] Iteration {iteration}: {status}")

    # Track initial conflict count on first iteration
    initial_count = state.get("initial_conflict_count", 0)
    if iteration == 0:
        initial_count = conflict_count

    return {
        "current_rules": rules,
        "conflict_result": result,
        "has_conflicts": result.has_conflicts,
        "initial_conflict_count": initial_count,
    }


def refine_conflicting_rule_node(state: RuleConflictRefineSendState) -> dict:
    """Refine a single conflicting rule - runs in parallel with other rules."""
    refiner = RefinerAgent()
    rule = state["rule"]

    print(f"[{rule.rule_id}] Refining for conflict resolution")

    refined = refiner.refine_rule(
        rule=rule,
        feedback=state["feedback"],
        section=rule.source_text
    )

    # Preserve original rule_id
    refined.rule_id = rule.rule_id

    print(f"[{rule.rule_id}] Refined for conflict resolution")

    # Return as list for reducer aggregation
    return {"current_rules": [refined]}


def increment_iteration_node(state: ConflictResolutionState) -> dict:
    """Increment the iteration counter after refinement."""
    new_iteration = state["iteration_count"] + 1
    print(f"[Conflict Resolution] Completed iteration {new_iteration}")
    return {"iteration_count": new_iteration}


def finalize_node(state: ConflictResolutionState) -> dict:
    """Finalize conflict resolution and prepare output."""
    rules = state["current_rules"]
    conflict_result = state["conflict_result"]
    iteration = state["iteration_count"]
    has_conflicts = state["has_conflicts"]
    initial_count = state.get("initial_conflict_count", 0)

    # Identify unresolved rules (still in conflicts after max iterations)
    unresolved_ids = []
    final_conflict_count = 0
    rule_conflict_map: dict[str, list[str]] = {}  # rule_id -> list of conflicting rule_ids
    if conflict_result and conflict_result.has_conflicts:
        final_conflict_count = len(conflict_result.conflicts)
        for conflict in conflict_result.conflicts:
            unresolved_ids.extend(conflict.rule_ids)
            # Build map of rule_id -> conflicting rules for HITL reason
            for rule_id in conflict.rule_ids:
                if rule_id not in rule_conflict_map:
                    rule_conflict_map[rule_id] = []
                # Add other rules in this conflict
                other_ids = [rid for rid in conflict.rule_ids if rid != rule_id]
                rule_conflict_map[rule_id].extend(other_ids)
        unresolved_ids = list(set(unresolved_ids))
        # Dedupe conflicting rule lists
        for rule_id in rule_conflict_map:
            rule_conflict_map[rule_id] = list(set(rule_conflict_map[rule_id]))

    # Set HITL fields on unresolved rules
    for rule in rules:
        if rule.rule_id in unresolved_ids:
            rule.hitl_needed = True
            conflicting = rule_conflict_map.get(rule.rule_id, [])
            rule.hitl_reason = f"Unresolved conflict with rules: {', '.join(conflicting)}" if conflicting else "Unresolved conflict after max iterations"

    # Calculate resolved conflicts
    conflicts_resolved = max(0, initial_count - final_conflict_count)

    metadata = ConflictResolutionMetadata(
        total_conflicts_found=initial_count,
        conflicts_resolved=conflicts_resolved,
        iterations_used=iteration,
        unresolved_rule_ids=unresolved_ids,
        final_has_conflicts=has_conflicts,
    )

    if has_conflicts:
        status = f"UNRESOLVED - {len(unresolved_ids)} rules need human review"
    else:
        status = "RESOLVED - All conflicts resolved"
    print(f"[Conflict Resolution] Finalized: {status} after {iteration} iterations")

    return {
        "final_rules": rules,
        "conflict_metadata": metadata,
    }


# === Conditional Edge Functions ===

def should_continue_resolution(state: ConflictResolutionState) -> str:
    """Decide whether to continue refining or finalize."""
    has_conflicts = state["has_conflicts"]
    iteration = state["iteration_count"]
    max_iter = state["max_iterations"]

    if has_conflicts and iteration < max_iter:
        print(f"[Conflict Resolution] Conflicts found, preparing refinements (iteration {iteration + 1}/{max_iter})...")
        return "continue"

    if has_conflicts:
        print(f"[Conflict Resolution] Max iterations ({max_iter}) reached with unresolved conflicts")

    return "finalize"


def prepare_refinements(state: ConflictResolutionState) -> list[Send]:
    """
    Build merged feedback per rule and fan-out to parallel refinement.

    Returns a list of Send objects, one per conflicting rule.
    """
    conflicts = state["conflict_result"].conflicts
    rules_map = {r.rule_id: r for r in state["current_rules"]}

    # Merge feedback for rules involved in multiple conflicts
    rule_feedback: dict[str, list[str]] = {}
    for conflict in conflicts:
        for rule_id in conflict.rule_ids:
            if rule_id not in rule_feedback:
                rule_feedback[rule_id] = []
            feedback = f"Conflict with rules {conflict.rule_ids}: {conflict.description}"
            if conflict.resolution:
                feedback += f"\nSuggested resolution: {conflict.resolution}"
            rule_feedback[rule_id].append(feedback)

    # Create Send for each conflicting rule
    sends = []
    for rule_id, feedbacks in rule_feedback.items():
        if rule_id not in rules_map:
            print(f"[Warning] Rule {rule_id} not found in current rules, skipping")
            continue
        merged_feedback = "\n---\n".join(feedbacks)
        sends.append(Send("refine_conflicting_rule", {
            "rule": rules_map[rule_id],
            "feedback": merged_feedback,
            "policy_content": state["policy_content"],
        }))

    print(f"[Conflict Resolution] Distributing {len(sends)} conflicting rules for parallel refinement")
    return sends


# === Build Conflict Resolution Sub-Graph ===

def create_conflict_resolution_subgraph() -> CompiledStateGraph:
    """
    Create the conflict resolution subgraph.

    Flow:
    check_conflicts -> should_continue?
        -> YES: [Fan-out] refine_conflicting_rule (parallel) -> [Fan-in] increment_iteration -> check_conflicts
        -> NO: finalize -> END

    Returns:
        Compiled subgraph ready for invocation
    """
    subgraph = StateGraph(ConflictResolutionState)

    # Add nodes
    subgraph.add_node("check_conflicts", check_conflicts_node)
    subgraph.add_node("refine_conflicting_rule", refine_conflicting_rule_node)
    subgraph.add_node("increment_iteration", increment_iteration_node)
    subgraph.add_node("finalize", finalize_node)

    # Set entry point
    subgraph.set_entry_point("check_conflicts")

    # After check_conflicts: decide continue (fan-out) or finalize
    # Using conditional edges with function that returns either string or list[Send]
    subgraph.add_conditional_edges(
        "check_conflicts",
        lambda state: prepare_refinements(state) if should_continue_resolution(state) == "continue" else "finalize",
        ["refine_conflicting_rule", "finalize"]
    )

    # Fan-in: all refinements converge to increment_iteration
    subgraph.add_edge("refine_conflicting_rule", "increment_iteration")

    # After increment, loop back to check_conflicts
    subgraph.add_edge("increment_iteration", "check_conflicts")

    # Terminal
    subgraph.add_edge("finalize", END)

    return subgraph.compile()


# Pre-compile the subgraph (singleton for performance)
CONFLICT_RESOLUTION_SUBGRAPH = create_conflict_resolution_subgraph()
