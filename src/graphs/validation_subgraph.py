"""
Rule Validation Sub-Graph

LangGraph sub-graph for validating and refining a single policy rule through:
1. Validate rule -> check accuracy against policy
2. Check validity
3. Refine rule (if invalid, loop back to validation)
4. Finalize when valid or max iterations reached

This sub-graph is invoked in parallel for each rule by the parent graph.
"""
from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph

from models.policy_rules import PolicyRule
from models.policy_validation import (
    ValidationResult,
    RuleValidationMetadata,
    RuleValidationStatus,
)
from agents.policy.accuracy_validator import AccuracyValidator
from agents.policy.refiner import RefinerAgent


# === Validation Sub-Graph State ===

class RuleValidationSubgraphState(TypedDict):
    """State for per-rule validation subgraph."""
    # Input (from parent via Send)
    rule: PolicyRule
    rule_idx: int
    policy_content: str
    max_iterations: int

    # Processing state
    current_rule: PolicyRule  # The rule being validated (may be refined)
    validation_result: Optional[ValidationResult]
    iteration_count: int
    is_valid: bool

    # Output
    final_rule: PolicyRule
    validation_metadata: RuleValidationMetadata


# === Validation Sub-Graph Node Functions ===

def validate_rule_node(state: RuleValidationSubgraphState) -> dict:
    """Validate the current rule against the policy document."""
    validator = AccuracyValidator()
    rule = state.get("current_rule") or state["rule"]
    idx = state["rule_idx"]
    iteration = state["iteration_count"]

    print(f"[{rule.rule_id}] Validating (iteration {iteration})")

    result = validator.validate_rule(rule, state["policy_content"])

    status = "VALID" if result.is_valid else f"INVALID - {len(result.issues)} issues"
    print(f"[{rule.rule_id}] Validation: {status}")

    return {
        "current_rule": rule,
        "validation_result": result,
        "is_valid": result.is_valid,
    }


def check_validity_node(state: RuleValidationSubgraphState) -> dict:
    """
    Check validation result and prepare for next step.

    This is primarily a routing node - actual logic is in the conditional edge.
    """
    # Pass-through for routing decisions
    return {}


def refine_rule_node(state: RuleValidationSubgraphState) -> dict:
    """Refine the rule based on validation feedback."""
    refiner = RefinerAgent()
    rule = state["current_rule"]
    validation_result = state["validation_result"]
    idx = state["rule_idx"]
    iteration = state["iteration_count"]

    print(f"[{rule.rule_id}] Refining (iteration {iteration + 1})")

    # Build feedback string from validation result
    feedback_str = f"Issues: {validation_result.issues}\nSuggestions: {validation_result.suggestions}"

    refined_rule = refiner.refine_rule(
        rule=rule,
        feedback=feedback_str,
        section=rule.source_text
    )

    # Preserve the original rule_id
    refined_rule.rule_id = rule.rule_id

    print(f"[{rule.rule_id}] Refined")

    return {
        "current_rule": refined_rule,
        "iteration_count": iteration + 1,
        "validation_result": None,  # Clear for re-validation
        "is_valid": False,
    }


def finalize_rule_node(state: RuleValidationSubgraphState) -> dict:
    """Finalize rule processing and prepare output for parent graph."""
    idx = state["rule_idx"]
    rule = state["current_rule"]
    validation_result = state["validation_result"]
    iteration = state["iteration_count"]
    is_valid = state["is_valid"]

    # Determine final status
    if is_valid:
        if iteration > 0:
            final_status = RuleValidationStatus.FIXED
        else:
            final_status = RuleValidationStatus.VALID
    else:
        final_status = RuleValidationStatus.NEEDS_HUMAN_REVIEW

    # Collect all issues found (from last validation)
    issues_found = validation_result.issues if validation_result else []

    # Set HITL fields if human review is needed
    if final_status == RuleValidationStatus.NEEDS_HUMAN_REVIEW:
        rule.hitl_needed = True
        rule.hitl_reason = f"Accuracy validation failed: {'; '.join(issues_found)}" if issues_found else "Accuracy validation failed after max iterations"

    was_refined = iteration > 0

    metadata = RuleValidationMetadata(
        rule_id=rule.rule_id,
        final_status=final_status,
        iterations_used=iteration,
        issues_found=issues_found,
        was_refined=was_refined,
    )

    status_str = final_status.value.upper()
    print(f"[{rule.rule_id}] Finalized: {status_str} after {iteration} iterations")

    return {
        "final_rule": rule,
        "validation_metadata": metadata,
    }


# === Validation Sub-Graph Conditional Edge ===

def should_continue_validation(state: RuleValidationSubgraphState) -> str:
    """Decide whether to refine the rule or finalize."""
    is_valid = state["is_valid"]
    iteration = state["iteration_count"]
    max_iter = state["max_iterations"]
    idx = state["rule_idx"]

    rule_id = state["current_rule"].rule_id
    if not is_valid:
        if iteration < max_iter:
            print(f"[{rule_id}] Invalid, refining...")
            return "refine"
        else:
            print(f"[{rule_id}] Max iterations ({max_iter}) reached, finalizing as needs_human_review")

    return "finalize"


# === Build Validation Sub-Graph ===

def create_validation_subgraph() -> CompiledStateGraph:
    """
    Create the per-rule validation subgraph.

    Flow:
    validate_rule -> check_validity -> (refine_rule <-> validate_rule) -> finalize

    Returns:
        Compiled subgraph ready for invocation
    """
    subgraph = StateGraph(RuleValidationSubgraphState)

    # Add nodes
    subgraph.add_node("validate_rule", validate_rule_node)
    subgraph.add_node("check_validity", check_validity_node)
    subgraph.add_node("refine_rule", refine_rule_node)
    subgraph.add_node("finalize", finalize_rule_node)

    # Set entry point
    subgraph.set_entry_point("validate_rule")

    # Edges
    subgraph.add_edge("validate_rule", "check_validity")

    # Conditional: check_validity -> refine OR finalize
    subgraph.add_conditional_edges(
        "check_validity",
        should_continue_validation,
        {
            "refine": "refine_rule",
            "finalize": "finalize",
        }
    )

    # Loop back: refine_rule -> validate_rule
    subgraph.add_edge("refine_rule", "validate_rule")

    # Terminal
    subgraph.add_edge("finalize", END)

    return subgraph.compile()


# Pre-compile the subgraph (singleton for performance)
VALIDATION_SUBGRAPH = create_validation_subgraph()
