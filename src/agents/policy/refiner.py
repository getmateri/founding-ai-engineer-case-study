"""
Refiner Agent

Responsible for refining and generating policy rules based on validation feedback.
Uses structured output to ensure consistent PolicyRule objects.
"""
from typing import cast
import prompts
from models.policy_rules import PolicyRule, ParsedRulesOutput
from .base import BaseAgent


class RefinerAgent(BaseAgent):
    """Agent that refines rules based on feedback and generates missing rules"""

    def __init__(self):
        super().__init__()
        self.refine_chain = self.create_chain(
            PolicyRule,
            prompts.POLICY_PARSER_REFINE_SYSTEM_PROMPT,
            prompts.POLICY_PARSER_REFINE_USER_PROMPT
        )
        self.generate_chain = self.create_chain(
            ParsedRulesOutput,
            prompts.POLICY_PARSER_SYSTEM_PROMPT,
            prompts.POLICY_PARSER_MISSING_RULES
        )
        self.section_generate_chain = self.create_chain(
            ParsedRulesOutput,
            prompts.POLICY_PARSER_SYSTEM_PROMPT,
            prompts.SECTION_MISSING_RULES_PROMPT
        )

    def refine_rule(
        self,
        rule: PolicyRule,
        feedback: str,
        section: str
    ) -> PolicyRule:
        """
        Refine a rule based on validation feedback.

        Args:
            rule: The rule to refine
            feedback: Feedback from validators
            section: Policy section

        Returns:
            Refined PolicyRule
        """
        result = self.invoke_with_retry(self.refine_chain, {
            "rule_json": rule.model_dump_json(indent=2),
            "feedback": feedback,
            "policy": section
        })

        return cast(PolicyRule, result)

    def generate_missing_rules(
        self,
        missing_areas: list[str],
        full_policy: str,
        existing_rules: list[PolicyRule]
    ) -> list[PolicyRule]:
        """
        Generate rules for areas identified as missing by completeness validator.

        Args:
            missing_areas: List of policy areas missing rules
            full_policy: Full policy document
            existing_rules: Already extracted rules

        Returns:
            List of new PolicyRule objects
        """
        existing_rules_summary = "\n".join(
            f"- {r.rule_id}: {r.name} - {r.description[:100]}..."
            if len(r.description) > 100
            else f"- {r.rule_id}: {r.name} - {r.description}"
            for r in existing_rules
        )

        result = self.invoke_with_retry(self.generate_chain, {
            "missing_areas": "\n".join(f"- {area}" for area in missing_areas),
            "policy": full_policy,
            "existing_rule_ids": existing_rules_summary
        })

        return cast(ParsedRulesOutput, result).rules

    def generate_section_missing_rules(
        self,
        missing_areas: list[str],
        section_content: str,
        section_title: str,
        existing_rules: list[PolicyRule]
    ) -> list[PolicyRule]:
        """
        Generate rules for areas identified as missing in a specific section.

        Args:
            missing_areas: List of areas missing rules within the section
            section_content: Content of the section
            section_title: Title of the section
            existing_rules: Already extracted rules for this section

        Returns:
            List of new PolicyRule objects for the section
        """
        existing_rules_summary = ParsedRulesOutput.build_rules_summary(existing_rules)

        result = self.invoke_with_retry(self.section_generate_chain, {
            "section_title": section_title,
            "section_content": section_content,
            "missing_areas": "\n".join(f"- {area}" for area in missing_areas),
            "existing_rule_ids": existing_rules_summary
        })

        return cast(ParsedRulesOutput, result).rules