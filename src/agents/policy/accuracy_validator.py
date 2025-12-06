"""
Accuracy Validator Agent

Responsible for validating that each rule accurately reflects the policy document.
Checks for correctness, conflicts, and alignment with source text.
Uses structured output to ensure consistent ValidationResult objects.
"""
import json
from typing import cast
import prompts
from models.policy_rules import PolicyRule
from models.policy_validation import ValidationResult, ConflictCheckResult
from .base import BaseAgent


class AccuracyValidator(BaseAgent):
    """Agent that validates accuracy of individual rules"""

    def __init__(self):
        super().__init__()
        self.chain = self.create_chain(
            ValidationResult,
            prompts.POLICY_VALIDATION_ACCURACY_SYSTEM_PROMPT,
            prompts.POLICY_VALIDATION_ACCURACY_USER_PROMPT
        )
        self.conflict_chain = self.create_chain(
            ConflictCheckResult,
            prompts.POLICY_VALIDATION_RULES_CONFLICT_SYSTEM_PROMPT,
            prompts.POLICY_VALIDATION_RULES_CONFLICT_USER_PROMPT
        )

    def validate_rule(
        self,
        rule: PolicyRule,
        policy_content: str
    ) -> ValidationResult:
        """
        Validate a single rule against the policy document.

        Args:
            rule: The rule to validate
            policy_content: Full policy document text

        Returns:
            ValidationResult with validation details
        """
        result = self.invoke_with_retry(self.chain, {
            "rule_json": rule.model_dump_json(indent=2),
            "policy_content": policy_content
        })

        validation_result = cast(ValidationResult, result)
        validation_result.rule_id = rule.rule_id
        return validation_result

    def validate_rules_batch(
        self,
        rules: list[PolicyRule],
        policy_content: str
    ) -> list[ValidationResult]:
        """
        Validate multiple rules sequentially.

        Args:
            rules: List of rules to validate
            policy_content: Full policy document text

        Returns:
            List of ValidationResult objects
        """
        results = []
        for rule in rules:
            result = self.validate_rule(rule, policy_content)
            results.append(result)
        return results

    def check_conflicts(
        self,
        rules: list[PolicyRule],
        policy_content: str
    ) -> ConflictCheckResult:
        """
        Check for conflicts between rules.

        Args:
            rules: All extracted rules
            policy_content: Full policy document

        Returns:
            ConflictCheckResult with conflict analysis
        """
        rules_json = json.dumps([r.model_dump() for r in rules], indent=2)

        result = self.invoke_with_retry(self.conflict_chain, {
            "rules_json": rules_json,
            "policy": policy_content
        })

        return cast(ConflictCheckResult, result)