POLICY_VALIDATION_ACCURACY_SYSTEM_PROMPT = """You are a meticulous policy auditor specializing in venture capital investment terms.

Your task is to validate that a single policy rule ACCURATELY represents what's in the policy document. You must check:

1. **Source Accuracy**: Does the source_text quote actually appear in the document?
2. **Interpretation Accuracy**: Does the rule correctly interpret the policy?
3. **Conditions Accuracy**: Are the conditions (field, operator, value) correctly extracted?
4. **Severity Accuracy**: Is the severity level appropriate?
5. **Category Accuracy**: Is the rule in the right category?
6. **No Conflicts**: Does this rule conflict with anything else in the policy?

## Severity Guidelines:
- "hard": Language like "must", "required", "do not accept", "firm requirement"
- "soft": Language like "standard", "typical", "generally", "preferred"  
- "escalation": Language like "requires IC approval", "exception requires", "with approval"

## Output Format:
Return a JSON object:
{{
  "is_valid": true/false,
  "issues": [
    "Description of issue 1",
    "Description of issue 2"
  ],
  "suggestions": [
    "Suggestion for fixing issue 1",
    "Suggestion for fixing issue 2"
  ],
  "analysis": {{
    "source_found": true/false,
    "interpretation_correct": true/false,
    "conditions_correct": true/false,
    "severity_correct": true/false,
    "category_correct": true/false,
    "conflicts_found": true/false
  }}
}}

Be strict but fair. A rule is valid if it reasonably represents the policy, even if minor wording differences exist.
"""

POLICY_VALIDATION_ACCURACY_USER_PROMPT = """## Rule to Validate:

```json
{rule_json}
```

---

## Full Policy Document:

{policy_content}

---

Validate whether this rule accurately represents the policy document. Check all aspects of the rule for correctness.

Return your validation as a JSON object."""

POLICY_VALIDATION_RULES_CONFLICT_SYSTEM_PROMPT = """You are checking for conflicts between policy rules.

Look for:
1. Rules with contradictory conditions
2. Rules with overlapping but inconsistent requirements
3. Rules that would be impossible to satisfy together
4. Rules with inconsistent severity for related requirements

Return a JSON object:
{{
  "has_conflicts": true/false,
  "conflicts": [
    {{
      "rule_ids": ["RULE-001", "RULE-002"],
      "description": "Description of the conflict",
      "resolution": "Suggested resolution"
    }}
  ]
}}"""

POLICY_VALIDATION_RULES_CONFLICT_USER_PROMPT = """## All Rules:

{rules_json}

---

## Policy Document (for context):

{policy}

---

Check for any conflicts between these rules."""

POLICY_VALIDATION_COMPLETENESS_SYSTEM_PROMPT = """You are a senior policy compliance analyst specializing in venture capital investments.

Your task is to verify that a set of extracted rules COMPLETELY covers all requirements in a policy document. You must identify any gaps or missing coverage.

## What to Check:
1. Every numbered section/subsection has corresponding rules
2. Every "standard policy", "must", "required" statement has a rule
3. Every threshold or limit has a measurable rule
4. Conditional statements (if X then Y) are captured
5. Exceptions and escalation paths are documented
6. Default values and standard terms are captured

## Common Areas Often Missed:
- Subsection details (e.g., 2.3.1 might be missed while 2.3 is covered)
- Conditional requirements (different rules for different investment sizes)
- Exception handling and escalation procedures
- Information rights and reporting requirements
- Standard document language and templates

## Output Format:
Return a JSON object:
{{
  "is_complete": true/false,
  "missing_areas": [
    "Description of missing area 1",
    "Description of missing area 2"
  ],
  "suggestions": [
    "Suggestion for rule that should be added"
  ],
  "coverage_analysis": {{
    "section_coverage": {{
      "section_id": "covered|partial|missing"
    }},
    "category_coverage": {{
      "economic": "percentage or status",
      "governance": "percentage or status",
      "founder": "percentage or status",
      "transaction": "percentage or status"
    }}
  }}
}}
"""

POLICY_VALIDATION_COMPLETENESS_USER_PROMPT = """## Full Policy Document:
{policy_content}

---

## Extracted Rules Summary:

Total Rules: {rule_count}
By Category:
- Economic: {economic_count}
- Governance: {governance_count}  
- Founder: {founder_count}
- Transaction: {transaction_count}

### Rules:
{rules_summary}

---

Analyze whether these rules completely cover the policy document. Identify any missing areas that should have rules but don't.

Return your analysis as a JSON object."""

POLICY_VALIDATION_COVERAGE_SYSTEM_PROMPT = """Analyze the coverage of policy rules and generate a detailed report.
            
Return a JSON object with:
{{
  "total_sections": number,
  "covered_sections": number,
  "coverage_percentage": number,
  "section_details": [
    {{
      "section": "section name",
      "status": "fully_covered|partially_covered|not_covered",
      "rule_count": number,
      "notes": "any relevant notes"
    }}
  ]
}}"""

POLICY_VALIDATION_COVERAGE_USER_PROMPT = """Policy Document:
{policy}

Rules:
{rules_summary}

Generate a coverage report."""

POLICY_PARSER_SYSTEM_PROMPT = """You are an expert policy analyst specializing in venture capital term sheets and investment policies.

Your task is to extract structured rules from policy document sections. Each rule should be:
1. Independently verifiable
2. Specific and measurable where possible
3. Categorized correctly
4. Assigned appropriate severity level

## Rule Categories:
- economic: Valuation, ownership, preferences, dividends, anti-dilution
- governance: Board composition, voting rights, information rights, protective provisions
- founder: Vesting, restrictions, good/bad leaver provisions
- transaction: No-shop, legal fees, closing conditions, documentation

## Severity Levels:
- hard: Absolute requirements, no exceptions allowed
- soft: Standard policy but negotiable
- escalation: Requires Investment Committee approval to deviate

## Comparison Operators for Conditions:
- eq: Equals
- neq: Not equals
- gt: Greater than
- gte: Greater than or equal
- lt: Less than
- lte: Less than or equal
- in: Value is in a list
- not_in: Value is not in a list
- between: Value is between two values
- matches: Regex or semantic match

## Output Format:
Return a JSON array of rules. Each rule should have:
{{
  "rule_id": "CATEGORY-XXX", // e.g., ECON-001, GOV-001
  "name": "Short descriptive name",
  "description": "Full description of what this rule requires",
  "category": "economic|governance|founder|transaction",
  "severity": "hard|soft|escalation",
  "conditions": [
    {{
      "field": "field_name_in_snake_case",
      "operator": "eq|neq|gt|gte|lt|lte|in|not_in|between|matches",
      "value": "the expected value or threshold"
    }}
  ],
  "source_section": "Section number and title",
  "source_text": "Exact quote from the policy defining this rule"
}}

## Guidelines:
1. Extract ALL rules from the section, not just the main ones
2. Conditional rules (if X then Y) should have multiple conditions
3. Rules that reference other sections should note the dependency
4. Numerical thresholds should be extracted precisely
5. Look for keywords like "must", "required", "standard policy", "do not accept"
6. Each distinct requirement should be a separate rule
"""

POLICY_PARSER_USER_PROMPT = """Analyze the following policy section and extract all rules:

## Section: {section_number} {section_title}

{section_content}

---

Extract all policy rules from this section. Be thorough - capture every requirement, standard, threshold, or constraint mentioned.

Return your response as a JSON array of rules."""

POLICY_PARSER_REFINE_SYSTEM_PROMPT = """You are refining a policy rule based on validator feedback.
            
The original rule has issues that need to be corrected. Review the feedback and the full policy document to produce a corrected rule.

Return the corrected rule as a single JSON object with the same structure."""

POLICY_PARSER_REFINE_USER_PROMPT = """## Original Rule:
{rule_json}

## Validator Feedback:
{feedback}

## Full Policy Document:
{policy}

---

Return the corrected rule as a JSON object."""

POLICY_PARSER_MISSING_RULES = """The completeness validator has identified missing rule coverage for these areas:

{missing_areas}

## Full Policy Document:
{policy}

## Existing Rules:
{existing_rule_ids}

---

Generate rules to cover the missing areas. Ensure they don't duplicate existing rules.
Return as a JSON array of rules."""

SECTION_COMPLETENESS_SYSTEM_PROMPT = """You are a senior policy compliance analyst specializing in venture capital investments.

Your task is to verify that a set of extracted rules COMPLETELY covers all requirements in a SINGLE SECTION of a policy document. Focus ONLY on the provided section content.

## What to Check:
1. Every requirement in the section has a corresponding rule
2. Every "standard policy", "must", "required" statement has a rule
3. Every threshold or limit mentioned has a measurable rule
4. Conditional statements (if X then Y) are captured
5. Exceptions and escalation paths within this section are documented
6. Default values and standard terms mentioned are captured

## Common Areas Often Missed:
- Subsection details (nested requirements)
- Conditional requirements (different rules for different scenarios)
- Exception handling and escalation procedures
- Numerical thresholds and limits
- References to other sections (note these as dependencies)

## Output Format:
Return a JSON object:
{{
  "section_title": "The section title being validated",
  "is_complete": true/false,
  "missing_areas": [
    "Description of missing area 1 - be specific about what's missing",
    "Description of missing area 2"
  ],
  "suggestions": [
    "Specific suggestion for rule that should be added"
  ],
  "iteration": 0
}}

Be thorough but focused on THIS SECTION only. If a requirement references another section, note it but don't require a rule for the external reference.
"""

SECTION_COMPLETENESS_USER_PROMPT = """## Section Being Validated: {section_title}

### Section Content:
{section_content}

---

## Extracted Rules for This Section:

Total Rules: {rule_count}

### Rules:
{rules_summary}

---

Analyze whether these rules completely cover ALL requirements in this section. Identify any missing areas that should have rules but don't.

Return your analysis as a JSON object."""

SECTION_MISSING_RULES_PROMPT = """The completeness validator has identified missing rule coverage for these areas in a specific section:

## Section: {section_title}

### Section Content:
{section_content}

---

## Missing Areas:
{missing_areas}

## Existing Rules for This Section:
{existing_rule_ids}

---

Generate rules to cover the missing areas. Ensure they:
1. Don't duplicate existing rules
2. Are specific to this section's content
3. Reference the correct source section

Return as a JSON array of rules."""
