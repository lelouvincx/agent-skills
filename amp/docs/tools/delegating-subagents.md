---
doc_schema: "amp-artifact/v2"
title: "Delegating Subagents"
slug: "delegating-subagents"
status: "active"
summary: "Records Chinh's delegation shortcuts and named-specialist preferences; native tools own execution and lifecycle rules."
artifact:
  id: "delegating-subagents"
  type: "skill"
  surface: "agent_context"
  invocation: "skill_load"
  api_stability: "stable"
source:
  kind: "skill"
  file: "skills/delegating-subagents/SKILL.md"
  scope: "system"
  install_source: "local"
  registration_api: null
  metadata_comments: []
amp:
  docs_sources:
    api_docs: null
    agent_options: null
  last_verified: "2026-12-10"
contract:
  input_kind: "natural_language"
  output_kind: "instructions"
  trigger: "description_match_or_explicit_load"
  allowed_tools: []
  event: null
  command_id: null
  agent_mode_key: null
runtime:
  uses:
    - "claude_code_subagent"
    - "claude_design_subagent"
    - "pi_code_subagent"
    - "built-in Task"
    - "built-in create_thread"
  dependencies:
    - "live native delegation tool contracts"
  env: []
  reads:
    - "user's delegation request"
  writes: []
  network: []
  logs: []
safety:
  permission_level: "guidance-only"
  user_gate: "description match or explicit skill load"
  constraints:
    - "Use the requested named specialist; generic agent wording does not select one."
    - "Follow live tool contracts for execution, placement, change transfer and completion."
  risks:
    - "Personal shortcuts can be confused with native tool terminology."
    - "Copied tool contracts can become stale."
related:
  - "claude-code-subagent"
  - "claude-design-subagent"
  - "pi-code-subagent"
tags:
  - "skill"
  - "delegation"
  - "subagent"
---

# Delegating Subagents

## Summary

This skill records Chinh's delegation preferences. The live agent instructions and tool descriptions own general delegation, briefing, verification and thread lifecycle rules.

## Invocation

`amp/AGENTS.md` points to this skill before delegation or expert consultation, including `/subagent`, `|subagent`, `btw` and `|btw` requests.

## Contract

### Personal routing preferences

- A request to create or spawn a “thread” selects `create_thread`.
- “Subagent”, including “spawn a subagent”, `/subagent` and `|subagent`, selects `Task`. Remove shortcut triggers from the brief.
- “Ask an agent” and “run this in parallel” select `Task` for bounded work unless the request also explicitly selects a separate thread or a named specialist.
- `btw` and `|btw` delegate the side question through `Task` without displacing the parent task. Remove the trigger from the brief. Use a separate thread only when the request or live tool contract calls for one.

### Use named specialists only when requested

- Claude or Claude Code selects `claude_code_subagent`.
- Claude Design selects `claude_design_subagent`.
- Pi, pi.dev or Pi Coding Agent selects `pi_code_subagent`.

Use the matching integration's current tool description for its capabilities and permissions. Generic “agent” or “subagent” wording does not select a named specialist, and one named specialist must not substitute for another.

## Behavior

Apply these preferences within the live agent instructions and tool contracts. Those contracts determine whether to delegate, execution environment, asynchronous operation, change transfer, completion and verification. This document does not maintain a second version of them.

## Permissions and side effects

Loading the skill adds instructions only. Each selected tool owns its permissions and side effects.

## Examples

“Spawn a subagent to investigate this” and “Use a subagent to investigate this” both select `Task`. “Create a thread to investigate this” selects `create_thread`.

## Troubleshooting

If a named integration is unavailable, report that limitation rather than substituting another specialist. Resolve execution and lifecycle questions from the available tool descriptions.

## Maintenance notes

Keep this document as the source of truth for the skill's personal routing preferences. Keep the skill concise; refer to live tool descriptions rather than copying their rules.
