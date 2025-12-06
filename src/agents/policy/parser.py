"""
Parser Agent

Responsible for parsing policy document sections and extracting structured rules.
Uses structured output to ensure consistent PolicyRule objects.
"""
from typing import cast
import prompts
from models.policy_rules import PolicyRule, ParsedRulesOutput
from models.policy_validation import SectionInfo
from .base import BaseAgent


class ParserAgent(BaseAgent):
    """Agent that parses policy sections and extracts structured rules"""

    def __init__(self):
        super().__init__()
        self.chain = self.create_chain(
            ParsedRulesOutput,
            prompts.POLICY_PARSER_SYSTEM_PROMPT,
            prompts.POLICY_PARSER_USER_PROMPT
        )

    def parse_section(self, section: SectionInfo) -> list[PolicyRule]:
        """
        Parse a policy section and extract rules.

        Args:
            section: The section to parse

        Returns:
            List of extracted PolicyRule objects
        """
        result = self.invoke_with_retry(self.chain, {
            "section_number": section.section_number,
            "section_title": section.section_title,
            "section_content": section.content
        })

        return cast(ParsedRulesOutput, result).rules