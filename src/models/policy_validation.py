"""
State Models for LangGraph during policy validation
"""
from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional, Union
from models.policy_rules import RuleSeverity


class SectionInfo(BaseModel):
    """Information about a policy section"""
    section_number: str
    section_title: str
    content: str


class ValidationResult(BaseModel):
    """Result of validating a rule"""
    rule_id: str
    is_valid: bool
    issues: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class CompletenessResult(BaseModel):
    """Result of completeness validation"""
    is_complete: bool
    missing_areas: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)


class SectionCompletenessResult(BaseModel):
    """Result of completeness validation for a single section."""
    section_title: str = Field(description="Title of the section being validated")
    is_complete: bool = Field(description="Whether the section has complete rule coverage")
    missing_areas: list[str] = Field(default_factory=list, description="Areas in the section missing rule coverage")
    suggestions: list[str] = Field(default_factory=list, description="Suggested rules to add")
    iteration: int = Field(default=0, description="Which iteration this check was on")


class DocumentValidationResult(BaseModel):
    """Result of validating a document against a rule"""
    rule_id: str
    rule_name: str
    compliant: bool
    severity: RuleSeverity
    findings: list[str] = Field(default_factory=list)
    extracted_value: Optional[Union[str, int, float, bool, list[str]]] = None
    expected_value: Optional[Union[str, int, float, bool, list[str]]] = None


class DocumentComplianceReport(BaseModel):
    """Full compliance report for a document"""
    document_name: str
    validation_time: str
    total_rules: int
    passed_rules: int
    failed_rules: int
    hard_failures: list[DocumentValidationResult] = Field(default_factory=list)
    soft_failures: list[DocumentValidationResult] = Field(default_factory=list)
    escalation_required: list[DocumentValidationResult] = Field(default_factory=list)
    all_results: list[DocumentValidationResult] = Field(default_factory=list)


class ConflictInfo(BaseModel):
    """Information about a conflict between rules"""
    rule_ids: list[str] = Field(description="IDs of conflicting rules")
    description: str = Field(description="Description of the conflict")
    resolution: Optional[str] = Field(default=None, description="Suggested resolution")


class ConflictCheckResult(BaseModel):
    """Result of checking for conflicts between rules"""
    has_conflicts: bool = Field(description="Whether conflicts were found")
    conflicts: list[ConflictInfo] = Field(default_factory=list)


class CoverageArea(BaseModel):
    """Coverage information for a policy area"""
    area: str = Field(description="Name of the policy area")
    coverage_percentage: float = Field(description="Estimated coverage percentage")
    covered_rules: list[str] = Field(default_factory=list, description="Rule IDs covering this area")
    gaps: list[str] = Field(default_factory=list, description="Identified gaps in coverage")


class CoverageReport(BaseModel):
    """Detailed coverage report for policy rules"""
    total_rules: int = Field(description="Total number of rules analyzed")
    overall_coverage: float = Field(description="Overall coverage percentage estimate")
    areas: list[CoverageArea] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class RuleValidationStatus(str, Enum):
    """Status of a rule after validation subgraph processing"""
    VALID = "valid"  # Passed validation on first try
    FIXED = "fixed"  # Failed initially, fixed and passed after refinement
    NEEDS_HUMAN_REVIEW = "needs_human_review"  # Max iterations exhausted, still invalid


class RuleValidationMetadata(BaseModel):
    """Metadata from validation subgraph processing for a single rule."""
    rule_id: str = Field(description="ID of the validated rule")
    final_status: RuleValidationStatus = Field(description="Final validation status")
    iterations_used: int = Field(default=0, description="Number of validation/refinement iterations")
    issues_found: list[str] = Field(default_factory=list, description="All issues found during validation")
    was_refined: bool = Field(default=False, description="Whether the rule was refined")


class ConflictResolutionMetadata(BaseModel):
    """Metadata from conflict resolution subgraph processing."""
    total_conflicts_found: int = Field(default=0, description="Total number of conflicts detected in first check")
    conflicts_resolved: int = Field(default=0, description="Number of conflicts that were resolved")
    iterations_used: int = Field(default=0, description="Number of resolution iterations performed")
    unresolved_rule_ids: list[str] = Field(default_factory=list, description="Rule IDs still in conflict after max iterations")
    final_has_conflicts: bool = Field(default=False, description="Whether conflicts remain after resolution")
