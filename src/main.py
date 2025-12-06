from dotenv import load_dotenv
load_dotenv()
from graphs.create_rules import run_rule_creation


if __name__ == "__main__": 
    run_rule_creation(policy_path="data/firm_policy.md")
