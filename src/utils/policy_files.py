"""
File Utilities

Functions for loading policies, saving rules, and managing file I/O.
"""
import json
import os
import re
from pathlib import Path
from typing import Optional

from models.policy_rules import PolicyRule
from models.policy_validation import SectionInfo


def load_policy_document(filepath: str = "data/firm_policy.md") -> str:
    """Load a markdown policy document"""
    with open(filepath, 'r', encoding='utf-8') as f:
        return f.read()


def parse_sections(policy_content: str) -> list[SectionInfo]:
    """
    Parse a markdown document into sections based on ## headers.
    Returns list of SectionInfo objects.
    """
    sections = []
    
    # Split by ## headers (level 2)
    pattern = r'^## (\d+\.?\d*\.?\s*.+?)$'
    
    # Find all section headers
    lines = policy_content.split('\n')
    current_section = None
    current_content = []
    
    for line in lines:
        match = re.match(pattern, line)
        if match:
            # Save previous section if exists
            if current_section:
                sections.append(SectionInfo(
                    section_number=current_section['number'],
                    section_title=current_section['title'],
                    content='\n'.join(current_content).strip()
                ))
            
            # Start new section
            header = match.group(1).strip()
            # Extract section number and title
            num_match = re.match(r'^(\d+\.?\d*\.?)\s*(.+)$', header)
            if num_match:
                current_section = {
                    'number': num_match.group(1),
                    'title': num_match.group(2)
                }
            else:
                current_section = {
                    'number': '',
                    'title': header
                }
            current_content = []
        else:
            if current_section:
                current_content.append(line)
    
    # Don't forget the last section
    if current_section:
        sections.append(SectionInfo(
            section_number=current_section['number'],
            section_title=current_section['title'],
            content='\n'.join(current_content).strip()
        ))
    
    return sections


def save_rule(rule: PolicyRule, rules_dir: str = "rules") -> str:
    """
    Save a single rule as a JSON file.
    Returns the filepath.
    """
    os.makedirs(rules_dir, exist_ok=True)
    filepath = os.path.join(rules_dir, f"{rule.rule_id}.json")
    
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(rule.model_dump(), f, indent=2)
    
    return filepath


def load_rule(rule_id: str, rules_dir: str = "rules") -> Optional[PolicyRule]:
    """Load a single rule from JSON file"""
    filepath = os.path.join(rules_dir, f"{rule_id}.json")
    
    if not os.path.exists(filepath):
        return None
    
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
        return PolicyRule(**data)


def load_all_rules(rules_dir: str = "rules") -> list[PolicyRule]:
    """Load all rules from the rules directory"""
    rules = []
    rules_path = Path(rules_dir)
    
    if not rules_path.exists():
        return rules
    
    for filepath in rules_path.glob("*.json"):
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            rules.append(PolicyRule(**data))
    
    return rules


def delete_rule(rule_id: str, rules_dir: str = "rules") -> bool:
    """Delete a rule file"""
    filepath = os.path.join(rules_dir, f"{rule_id}.json")
    
    if os.path.exists(filepath):
        os.remove(filepath)
        return True
    return False


def clear_rules_directory(rules_dir: str = "rules") -> int:
    """Clear all rules from directory. Returns count of deleted files."""
    rules_path = Path(rules_dir)
    count = 0
    
    if rules_path.exists():
        for filepath in rules_path.glob("*.json"):
            os.remove(filepath)
            count += 1
    
    return count


def generate_rule_id(category: str, existing_rules: list[PolicyRule]) -> str:
    """Generate a unique rule ID based on category"""
    prefix_map = {
        "economic": "ECON",
        "governance": "GOV",
        "founder": "FNDR",
        "transaction": "TXN"
    }
    
    prefix = prefix_map.get(category.lower(), "RULE")
    
    # Find highest existing number for this prefix
    existing_numbers = []
    for rule in existing_rules:
        if rule.rule_id.startswith(prefix):
            try:
                num = int(rule.rule_id.split('-')[1])
                existing_numbers.append(num)
            except (IndexError, ValueError):
                pass
    
    next_num = max(existing_numbers, default=0) + 1
    return f"{prefix}-{next_num:03d}"
