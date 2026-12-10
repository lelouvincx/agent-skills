---
name: delegating-subagents
description: "Applies Chinh's delegation shortcuts and specialist preferences. Use before delegation or expert consultation, or for /subagent, |subagent, btw or |btw requests."
---

# Delegating subagents

Apply these personal routing preferences within the live agent instructions and tool contracts. Use those contracts for general delegation, environment selection, change transfer, completion and verification.

- Create or spawn a “thread”: use `create_thread`.
- “Subagent”, including “spawn a subagent”, `/subagent` or `|subagent`: use `Task`. Remove shortcut triggers from the brief.
- “Ask an agent” or “run this in parallel”: use `Task` for bounded work unless the request also explicitly selects a separate thread or a named specialist.
- `btw` or `|btw`: delegate the side question through `Task` without displacing the parent task; remove the trigger from the brief. Use a separate thread only when the request or live tool contract calls for one.
- Claude or Claude Code: use `claude_code_subagent`. Claude Design: use `claude_design_subagent`. Pi, pi.dev or Pi Coding Agent: use `pi_code_subagent`. Follow the selected integration's current tool description for capabilities and permissions; generic agent wording selects none of these, and one named specialist must not substitute for another.
