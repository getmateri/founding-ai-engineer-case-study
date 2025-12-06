"""
Completeness Validator Agent

Responsible for checking that extracted rules form a complete set
that covers all policy requirements. Identifies missing coverage areas.
Uses structured output to ensure consistent CompletenessResult objects.
"""
from typing import cast
import prompts
from models.policy_rules import PolicyRule, ParsedRulesOutput
from models.policy_validation import CompletenessResult, CoverageReport, SectionCompletenessResult
from .base import BaseAgent


class CompletenessValidator(BaseAgent):
    """Agent that validates completeness of extracted rules"""

    def __init__(self):
        super().__init__()
        self.completeness_chain = self.create_chain(
            CompletenessResult,
            prompts.POLICY_VALIDATION_COMPLETENESS_SYSTEM_PROMPT,
            prompts.POLICY_VALIDATION_COMPLETENESS_USER_PROMPT
        )
        self.coverage_chain = self.create_chain(
            CoverageReport,
            prompts.POLICY_VALIDATION_COVERAGE_SYSTEM_PROMPT,
            prompts.POLICY_VALIDATION_COVERAGE_USER_PROMPT
        )
        self.section_completeness_chain = self.create_chain(
            SectionCompletenessResult,
            prompts.SECTION_COMPLETENESS_SYSTEM_PROMPT,
            prompts.SECTION_COMPLETENESS_USER_PROMPT
        )

    def validate(
        self,
        rules: list[PolicyRule],
        policy_content: str
    ) -> CompletenessResult:
        """
        Validate that rules completely cover the policy document.

        Args:
            rules: List of extracted rules
            policy_content: Full policy document text

        Returns:
            CompletenessResult with analysis
        """
        rules_summary = ParsedRulesOutput.build_rules_summary(rules)

        category_counts = {
            "economic": 0,
            "governance": 0,
            "founder": 0,
            "transaction": 0
        }
        for rule in rules:
            category_counts[rule.category.value] += 1

        result = self.invoke_with_retry(self.completeness_chain, {
            "policy_content": policy_content,
            "rule_count": len(rules),
            "economic_count": category_counts["economic"],
            "governance_count": category_counts["governance"],
            "founder_count": category_counts["founder"],
            "transaction_count": category_counts["transaction"],
            "rules_summary": rules_summary
        })

        return cast(CompletenessResult, result)

    def get_coverage_report(
        self,
        rules: list[PolicyRule],
        policy_content: str
    ) -> CoverageReport:
        """
        Generate a detailed coverage report.

        Args:
            rules: List of extracted rules
            policy_content: Full policy document

        Returns:
            CoverageReport with detailed coverage analysis
        """
        rules_summary = ParsedRulesOutput.build_rules_summary(rules)

        result = self.invoke_with_retry(self.coverage_chain, {
            "policy": policy_content,
            "rules_summary": rules_summary
        })

        return cast(CoverageReport, result)

    def validate_section(
        self,
        rules: list[PolicyRule],
        section_content: str,
        section_title: str
    ) -> SectionCompletenessResult:
        """
        Validate that rules completely cover a single section.

        Args:
            rules: List of extracted rules for this section
            section_content: Content of the section being validated
            section_title: Title of the section

        Returns:
            SectionCompletenessResult with analysis
        """
        rules_summary = ParsedRulesOutput.build_rules_summary(rules)

        result = self.invoke_with_retry(self.section_completeness_chain, {
            "section_title": section_title,
            "section_content": section_content,
            "rule_count": len(rules),
            "rules_summary": rules_summary
        })

        return cast(SectionCompletenessResult, result)