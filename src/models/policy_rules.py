"""
I design policy rules as such, that each rule could be independently stored in a structured format
To allow the validator to validate over all policy rules in parallel
"""
from pydantic import BaseModel, Field
from typing import Optional, Union
from enum import Enum

class RuleSeverity(str, Enum):
    HARD = "hard"               # Must comply, no exceptions
    SOFT = "soft"               # Standard but negotiable
    ESCALATION = "escalation"   # Requires IC approval to deviate


class RuleCategory(str, Enum):
    ECONOMIC = "economic"
    GOVERNANCE = "governance"
    FOUNDER = "founder"
    TRANSACTION = "transaction"


class ComparisonOperator(str, Enum):
    EQ = "eq"
    NEQ = "neq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    IN = "in"
    NOT_IN = "not_in"
    BETWEEN = "between"
    MATCHES = "matches"  # Regex or semantic match


class RuleCondition(BaseModel):
    """For conditional rules like 'if investment > $3M, require 2 board seats'"""
    field: str = Field(description="The field name to check")
    operator: ComparisonOperator = Field(description="Comparison operator")
    value: Union[str, int, float, bool, list[str]] = Field(description="Value to compare against")  # To account for rule ambiguity and keep JSON friendly


class PolicyRule(BaseModel):
    """Individual policy rule that can be independently validated"""
    rule_id: str = Field(description="Unique identifier like ECON-001")
    name: str = Field(description="Human-readable rule name")
    description: str = Field(description="Full description of the rule")
    category: RuleCategory = Field(description="Category of the rule")
    severity: RuleSeverity = Field(description="How strictly this rule must be followed")
    
    # Context-dependent rules
    conditions: Optional[list[RuleCondition]] = Field(
        default=None,
        description="Conditions that define this rule's requirements"
    )
    
    # Where in the policy document this comes from
    source_section: str = Field(description="Section heading from policy document")
    source_text: str = Field(description="Exact text from policy that defines this rule")

    # HITL (Human-in-the-Loop) tracking
    hitl_needed: bool = Field(default=False, description="Whether human review is needed")
    hitl_reason: Optional[str] = Field(default=None, description="Reason for HITL: e.g., 'Conflict with ECON-002' or 'Accuracy failed: description mismatch'")


class ParsedRulesOutput(BaseModel):
    """List of policy rules extracted from a section"""
    rules: list[PolicyRule] = Field(
        description="List of policy rules extracted from this section"
    )

    @staticmethod
    def build_rules_summary(rules: list[PolicyRule]) -> str:
        """Build a concise summary of all rules for the prompt"""
        summary_parts = []

        by_category = {}
        for rule in rules:
            cat = rule.category.value
            if cat not in by_category:
                by_category[cat] = []
            by_category[cat].append(rule)

        for category, cat_rules in sorted(by_category.items()):
            summary_parts.append(f"\n### {category.upper()}")
            for rule in cat_rules:
                summary_parts.append(
                    f"- [{rule.rule_id}] {rule.name}: {rule.description[:100]}..."
                    if len(rule.description) > 100
                    else f"- [{rule.rule_id}] {rule.name}: {rule.description}"
                )
                summary_parts.append(f"  Source: {rule.source_section}")

        return "\n".join(summary_parts)


class PolicyRuleSet(BaseModel):
    """Complete set of policy rules with metadata"""
    policy_version: str = Field(description="Version of the policy document")
    last_updated: str = Field(description="When the policy was last updated")
    rules: ParsedRulesOutput

"""
Example:
{
  "policy_version": "1.2",
  "last_updated": "2025-09",
  "rules": [
    {
      "rule_id": "ECON-001",
      "name": "Option Pool Minimum",
      "description": "Option pool must be at least 15% of post-money fully-diluted capitalization",
      "category": "economic",
      "severity": "hard",
      "conditions": 
      [
        {
            "field": "option pool percent",
            "operator": "gte",
            "value": 0.15
        }
      ],
      "source_section": "2.3 Option Pool Requirements",
      "source_text": "Standard policy: Option pool must be at least 15% of post-money fully-diluted capitalization."
    },
    {
      "rule_id": "ECON-002",
      "name": "Liquidation Preference Type",
      "description": "Must use 1x non-participating liquidation preference",
      "category": "economic",
      "severity": "hard",
      "conditions": 
      [
        {
            "field": "liquidation preference type",
            "operator": "eq",
            "value": "1x_non_participating"
        }
      ],
      "source_section": "2.4 Liquidation Preference",
      "source_text": "Standard policy: 1x non-participating liquidation preference. We do not seek participating preferred."
    },
    ...
}
"""