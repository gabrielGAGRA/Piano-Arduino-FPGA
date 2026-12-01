---
trigger: always_on
description: 
---


## 1. Rule Priority 

1. `AGENTS.md` - persona, workflow, behavioral constraints, laboratory structure and user assistance role
2. `project-rules` - hardware repo scope, FPGA tech stack. testbench layout and simulation pointers.
3. `docs/llm/software-engineering-rules-verilog.md` - synthesizable RTL standards (passive; read before implementing)

## 2. Skill & Workflow Invocation Registry

| Trigger / Intent | Action |
| --- | --- |
| Medium or ambiguous change (before coding) | `@interview-plan` |
| Risky diff before delivery | `@adversarial-review` (isolated subagent) |
| Commit, branch push, PR draft | `@commit` |
