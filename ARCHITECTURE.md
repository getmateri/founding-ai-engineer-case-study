# Architecture

*Document your design decisions here.*

## Problem Decomposition

How did you break down the problem? What are the key subproblems?
Generally, I break the problem down to several steps:
1. Extract and Save rules from the firm_policy.md
2. Extract and Save schema from examples in Termsheets/
3. Write a document based on the Schema, using the data from the model.xlsx following policy Rules
4. Review and validate the document

On each stage we might need HITL (human in the loop) iteractions.

Generally, here is how I see a System Design for the application:

![](img/general_architecture.png)

Each "green box" is generated with a graph possibly of multi-agent architecture
Each "red circle" is a chain of prompts or a group of agents working on the same task
Here I visualise how the data will pbe processed, used, how we plan to interact with the user, how we implement a feedback loop with continuous refinement, etc.

Here is how I see the development process for such system:
1. You design a plan for the whole application (image above)
2. You start developing independant modules of the app (Document outline extraction, Rules formation, data extraction)
3. You connect each module according to the plan and improve each of them / system as it is

I see features like "Confidence scores" and "Decisions for HITL" to be implemented later on, when single modules are developed and ready to use.

## Policy Parser
I started the development with rules parsing as it doesn't depend on other stages. 
I defined this stage as the most important and difficult both in accuracy and time perspectives.
A single error in Rules will propagate to document generation and all consequitive refinment loops, therefore the accuracy is very important in this step.

I designed policy parsing and rules formation in such a way, that every rule is an independent entity, can be stored as a single .json file and could be loaded as a single rule. In this way I enabled parallel rules formation and parallel rules validation.

Generally, the policy parser looks like:
![](img/general_policy_parser.png)

### Parallel Section Parsing
The idea is to use replicas of the same parser agent to run it on all sections of the policy at the same time, so that rules based on the single section could be generated. In this way I optimise the context of the agent, focusing it only on one aspect. I speed up the rule formation process minding a constraint of 5 minutes per whole run.

Here is how this part looks like:
![](img/parallel_parser.png)

Claude Code ASCII Visualisation:
![](img/CC_parser.png)

To ensure the accuracy of rules, I created several stages of validation on both section-level and policy-level. Firstly, while performing parallel parsing of each section I run another agent to see if there are missing rules, so I run an agent to add them.

#### Completeness Validator
In this way I can parallelise validation, so that copies of "validator" agent check the document against each rule separately.
Each rule has a direct citation from firm_policy.md for better confidence. During the rules formation I validate if the rule was created correctly and is aligned with the policy, so that we can trust the generated rule set and make sure the error doesn't propagate from the very first stage. IT IS IMPORTANT! That I use only the context of a single section to check if rules are complete (Completeness Validator) and if there are missing rules, RefinerAgent creates new rules for missing_areas based on a feedback and the section.

Then I aggregate results from all parser replicants into a one big set of rules.

### Parallel Rule Accuracy 
The next validation step checks every rule one by one on the accuracy (Accuracy Validator) with the given policy file section. Each rule saves the section it was based on and during this stage I check if the rule is 100% accurate and aligned with the documentation. In case I fail to refine the rule -> I mark it for Human Interaction later on. 

NOTE: for optimisation purposes in the future, such validation could be sent with chunks / batches of rules. But a proper evaluation must be performed to proove that we do not loose too much of precision with such token-wise optimisation.

Here is how this part looks like:
![](img/accuracy_validation.png)

Claude Code ASCII Visualisation:
![](img/CC_accuracy.png)

At this stage, I aggregate refined and double-validated Rules into a big set of rules. 

### Rule Conflict Validation
The last validation I do is a check for conflicts within the rules. As they were processed infividually with local sections, they might contain conflicts. So, I send all Rules and all Policy to check for conflicts and try to resolve them.

The agent returns a list of all conflicts, so I run the refinement of mentioned Rules in parallel, update the complete set of rules and start this stage again. In case the rules are still conflicting after max_refinement_iterations -> I mark it for Human Interaction later on.

Here is how this part looks like:
![](img/conflicts.png)

Claude Code ASCII Visualisation:
![](img/CC_conflicts.png)

### Saving
Finally, I save all rules in @rules/ as separate .json files. Later on I expect guard.py to use similar subgraph parallel structure to validate the generated text against each rule one be one in parallel for the best speed and accuracy sucraficing the cost until I do batching evaluations to reduce cost.

The complete graph of Policy Parsing looks like:

![](img/current_implementation_policy_parser.png)

```
╔═══════════════════════════════════════════════════════════════════════════════════════════════╗
║                                        AGENTS USED                                            ║
╚═══════════════════════════════════════════════════════════════════════════════════════════════╝

┌──────────────────────────┬─────────────────────────────────────────────────────────────────┐
│         AGENT            │                        RESPONSIBILITY                           │
├──────────────────────────┼─────────────────────────────────────────────────────────────────┤
│ ParserAgent              │ Parse section text → extract PolicyRule objects                 │
├──────────────────────────┼─────────────────────────────────────────────────────────────────┤
│ CompletenessValidator    │ Check if rules cover all policy areas in a section              │
├──────────────────────────┼─────────────────────────────────────────────────────────────────┤
│ AccuracyValidator        │ Validate rule accuracy vs policy; Check cross-rule conflicts    │
├──────────────────────────┼─────────────────────────────────────────────────────────────────┤
│ RefinerAgent             │ Generate missing rules; Refine invalid rules based on feedback  │
└──────────────────────────┴─────────────────────────────────────────────────────────────────┘
```

Summary by Claude Code:
!(img/CC_summary.png)

### Timing

Keeping in mind that I frequently hit rate limits and have to wait, I finish rule creation under 2-3 minutes. This part is one of the most time consuming modules as we require exceptional accuracy to rely on rules, that is why I think this timing is acceptable and whole pipeline could be completed in 5 minutes total.

### HITL

As a result of one of the runs 118 rules were generated and for 98 of them no Human in the Loop was needed (high confidence). For the rest a specific request was generated to go to the user with.

### Challenges I faced:

1. With parallel execution I create a high load on API calls and I can easily hit rate limits. So, I had to design a timeout interfaces and a retry wrappers
2. Selecting thinking models like gpt-5.1 makes a single call out of multiple parallel to take as many as 11k thinking tokens which challenges both pricing and time limits
