---
doc_schema: "amp-artifact/v2"
title: "Claude Design Subagent"
slug: "claude-design-subagent"
status: "active"
summary: "Routes explicit Claude Design work through Claude Code's authenticated first-party integration."
artifact:
  id: "claude_design_subagent"
  type: "agent_tool"
  surface: "agent"
  invocation: "tool_call"
  api_stability: "experimental"
source:
  kind: "plugin"
  file: "plugins/claude-code-subagent.ts"
  scope: "system"
  install_source: "local"
  registration_api: "amp.registerTool"
  metadata_comments:
    - "@i-know-the-amp-plugin-api-is-wip-and-very-experimental-right-now"
amp:
  docs_sources:
    api_docs: "amp plugins show-docs"
    agent_options: null
  last_verified: "2026-08-24"
contract:
  input_kind: "json_schema"
  output_kind: "json_text"
  trigger: "tool_call"
  allowed_tools: []
  event: null
  command_id: null
  agent_mode_key: null
  required_inputs:
    - "prompt"
    - "skillSha256"
runtime:
  uses:
    - "spawn: bun amp/plugins/claude-design-sdk-runner.mjs"
    - "collaborating-with-claude-design skill instructions"
    - "Claude Agent SDK canUseTool callback"
    - "Claude Code ToolSearch"
    - "Claude Code DesignSync"
    - "Claude Design MCP tools"
    - "ctx.thread.id"
  dependencies:
    - "Claude Code 2.1.181 or newer on PATH"
    - "@anthropic-ai/claude-agent-sdk 0.3.207"
    - "~/.config/agents/skills/collaborating-with-claude-design/SKILL.md"
    - "Claude Code signed in with a Claude subscription"
    - "Claude Design enabled for the account or organization"
    - "Claude Design consent granted with /design consent"
  env:
    - "AMP_CLAUDE_CODE_SUBAGENT_AUDIT_DIR"
    - "AMP_CLAUDE_CODE_SUBAGENT_DEBUG"
    - "AMP_CLAUDE_DESIGN_SKILL_PATH"
  reads:
    - "workingDirectory"
    - "~/.config/agents/skills/collaborating-with-claude-design/SKILL.md"
    - "local files named by an approvedDesignSyncUpload input"
    - "Claude Design projects"
    - "Claude Code session state when sessionId is supplied"
  writes:
    - "Claude Design projects through mcp__claude-design__*"
    - "approved files through Claude Code DesignSync"
    - "~/.config/amp/logs/claude-code-subagent/*.json"
  network:
    - "Claude Code model provider via claude CLI"
    - "Claude Design MCP through Claude Code"
  logs:
    - "redacted audit log with skill and assembled-prompt hashes"
    - "optional raw transcript"
safety:
  permission_level: "design-write"
  user_gate: "explicit user request to use Claude Design"
  constraints:
    - "Uses Claude Code as the authenticated proxy; Amp does not connect to Claude Design MCP directly."
    - "Allows Read, Grep, Glob, ToolSearch, DesignSync, and mcp__claude-design__* only."
    - "Denies Bash, Edit, Write, and NotebookEdit."
    - "Approves DesignSync only when Amp passes an exact, user-approved upload plan. The approval covers one project, one local directory, exact local-to-remote file mappings, and no deletions."
    - "Loads only Claude Code user settings; project and local settings cannot add hooks, plugins, skills, or permission rules."
    - "Injects the collaborating-with-claude-design skill into the child prompt independently of Claude Code setting sources."
    - "Fails before starting Claude when the skill cannot be read."
    - "Does not load caller-supplied MCP configuration or arbitrary MCP tools."
    - "The spawned Claude process receives a sanitized environment so ambient API keys do not disable claude.ai connectors."
  risks:
    - "Claude Design MCP calls can create or modify cloud-hosted design projects."
    - "Resuming the wrong Claude Code session can apply feedback to the wrong design conversation."
    - "includeRawTranscript stores sensitive raw stdout and stderr."
related:
  - "claude-code-subagent"
tags:
  - "subagent"
  - "claude"
  - "design"
  - "write"
---

# Claude Design subagent

## Summary

`claude_design_subagent` lets Amp create, inspect and refine Claude Design cloud projects. It uses Claude Code's authenticated first-party integration.

The tool is a narrow proxy. Claude may read selected local context. It cannot run shell commands or write local files.

## Invocation

### When to use the tool

Call the tool only after the user explicitly asks to use Claude Design.

Use it for a named new or existing Claude Design project. Supported work includes:

- cloud creation
- inspection
- bounded refinement
- exact source read-back

Use normal Amp tools instead when:

- the user wants only local implementation
- the task would require a cloud write that the user has not requested
- the user expects the proxy to write or export local files

Direct canvas and comment synchronization is unverified. `DesignSync` is experimental. Do not use these capabilities as reasons to invoke the tool automatically.

### Invocation details

- Surface: agent-callable tool
- Registered with: `amp.registerTool`
- Tool name: `claude_design_subagent`
- Plugin file: `plugins/claude-code-subagent.ts`

## Contract

Required input:

| Field | Type | Notes |
| --- | --- | --- |
| `prompt` | `string` | The design task or feedback for Claude Code to execute through Claude Design. |
| `skillSha256` | `string` | SHA-256 of the `collaborating-with-claude-design` skill that Amp loaded. The tool rejects a missing or different hash before starting Claude. |

Optional inputs:

| Field | Type | Default | Notes |
| --- | --- | --- | --- |
| `sessionId` | `string` | none | Resume the Claude Code session returned by an earlier call for iterative work. |
| `model` | `fable \| opus \| sonnet` | `opus` | Use Fable for the most ambitious work or Sonnet for a faster or lighter orchestration turn. |
| `timeoutMinutes` | `number` | `10` | Rounded up and capped at `30`. |
| `workingDirectory` | `string` | plugin process cwd | Repository whose design system or local files Claude may read. |
| `approvedDesignSyncUpload` | `object` | none | Exact upload plan the user approved. Requires `projectId`, `localDir` and `files` with a remote `path` and local `localPath` for each file. Local paths must name existing regular files under `localDir`; globs, traversal and deletions are not supported. |
| `includeRawTranscript` | `boolean` | `false` | Stores raw Claude CLI output for debugging. |

Output is JSON containing:

- `ok`
- `result` on success or `error` on failure
- `sessionId`
- model metadata
- `auditLogPath`
- `skillTrace`, containing the verified skill hash and assembled child-prompt hash

A fresh call assigns its Claude Code session ID before the child starts. A resumed call retains the supplied session ID. The known ID is returned on success, timeout, output-limit failure, non-zero exit, and invalid JSON so an ambiguous cloud mutation can be inspected. A pre-start failure can still leave an ID with no persisted session.

A call is complete when Amp has recorded the audit path and session ID. For project work, Amp must also validate the returned project ID or URL against the intended project.

## Behavior

The tool reads `~/.config/agents/skills/collaborating-with-claude-design/SKILL.md` and injects it into every child prompt. `AMP_CLAUDE_DESIGN_SKILL_PATH` overrides this path for isolated tests or non-standard projections. The tool fails before starting Claude when the selected skill is missing or unreadable.

Amp hashes the raw bytes of the projected skill it loaded immediately before each call. Amp passes the lowercase digest as `skillSha256`. The standard projected path is `~/.config/agents/skills/collaborating-with-claude-design/SKILL.md`; a non-standard skill loader can report another path. The tool compares Amp's digest with the raw bytes it reads. A mismatch fails before Claude starts.

The prompt limits Claude to the cloud-operation part of the shared workflow. Amp retains briefing, browser review, iteration control and handoff ownership.

Each post-start result and audit record contains a `skillTrace` with:

- skill name, selected path, byte count and SHA-256
- Amp's supplied SHA-256 and whether it matched the projected bytes read by the plugin
- SHA-256 of the assembled prompt passed to Claude Code
- whether the assembled prompt contained the complete skill bytes

These fields correlate Amp's supplied digest, the projected bytes read by the plugin, and the wrapper-assembled prompt hash. The containment flag records a wrapper-side check. These fields do not prove provider receipt, instruction use, or private model reasoning.

The tool runs `claude -p` with Claude Code user settings only. This keeps its first-party Claude Design integration and account consent available without loading repository-controlled project or local settings. The injected skill does not depend on Claude Code loading filesystem skills from those setting sources.

Fresh calls receive a wrapper-generated UUID through `--session-id`; iterative calls use `--resume`. Claude's final session ID must match the expected ID. The child is terminated and the call fails explicitly if combined stdout and stderr exceed 5 MiB.

It allows only:

- local read tools
- `ToolSearch`
- `DesignSync`
- `mcp__claude-design__*`

It denies `Bash`, `Edit`, `Write` and `NotebookEdit`.

Claude Design project writes and `DesignSync.finalize_plan` can each request a user-interaction handshake. Claude Code 2.1.199 and newer deliberately prevents `--permission-prompt-tool` from approving tools marked as requiring user interaction, while bare auto-allow rules shadow an SDK callback. The proxy therefore uses the supported Claude Agent SDK `canUseTool` callback and SDK `default` permission mode for design calls. Claude Design MCP tools remain available but are removed from the SDK's auto-allow rules so project-grant handshakes reach the callback. `DesignSync` is also never auto-allowed: without `approvedDesignSyncUpload` the callback denies it; with approval, the callback allows one matching `DesignSync.finalize_plan` request and exact `write_files` mappings from that finalized plan. Claude Code adds internal `__consent*` metadata before these callbacks; the proxy strips every field with that reserved prefix from `updatedInput` before the target tool validates its public schema. The metadata never participates in an approval decision, and every other tool request is denied.

The upload approval must contain:

- one Claude Design project UUID
- one existing local directory inside `workingDirectory`
- 1 to 256 exact local-to-remote path mappings

Each local file must exist inside `localDir`, be a regular file and be no larger than 256 KiB. Local and remote paths cannot contain globs or traversal. The proxy records each approved file's byte size and SHA-256 and rechecks it before upload approval. It approves only the mapped remote paths and no deletions. The existing local tool denylist remains active in both permission modes.

Claude Code discovers deferred Design tools through `ToolSearch`. It returns project IDs, URLs or source in its response when requested.

The child receives a sanitized environment. It does not inherit ambient `ANTHROPIC_API_KEY` or similar secret-looking variables.

API-key authentication disables claude.ai connectors, including Claude Design. Authentication uses the user's existing Claude subscription login.

### Verification status

As of 2026-07-13, the following cloud lifecycle capabilities are verified:

- project and design-system discovery
- one-project creation with a requested design-system ID
- stable ID and URL recovery
- one project-scoped edit and read-back
- continuation with an explicitly passed Claude Code session ID
- fresh-session recovery from a complete handoff packet

Registration, command construction and session validation are also verified. Permission boundaries, environment sanitization, audit behavior and authentication are verified.

Deterministic regression coverage verifies skill-hash matching, complete skill injection, assembled-prompt trace hashes, preassigned fresh-session IDs, resumed-session IDs, user-only setting sources, session-ID preservation on timeout and failure, and the shared output limit.

Design-system attachment remains qualified. The ID was requested during creation and reflected in the project-bound design prompt. However, Claude Design exposes no independent project field for reading the attachment back.

Direct canvas-edit synchronization and inline-comment ingestion remain inconclusive. Helium's approval-only automation target was isolated behind a Cloudflare challenge. No UI mutation was attempted.

`DesignSync` remains experimental. Exact, user-approved local file uploads are covered by deterministic runner-input, permission-callback and source-identity tests. A live upload still needs supervised verification against the target project.

Response-mediated source handoff is verified. A fresh proxy session can reopen a known project and return exact file content.

Amp then materializes that response with normal local tools in a separately authorized step. This was verified for one self-contained HTML deliverable.

Sufficiency for multi-file or design-system-bound projects remains qualified.

### Supervised user and Amp workflow

The `collaborating-with-claude-design` skill implements this workflow at runtime.

```text
╭─────────────╮    brief     ╭──────────────╮    narrow proxy    ╭───────────────╮
│    User     │─────────────▶│     Amp      │───────────────────▶│  Claude Code  │
│ reviews UI  │◀─────────────│ coordinates  │◀───────────────────│ authenticated │
╰──────┬──────╯   project URL╰──────┬───────╯  session + audit  ╰───────┬───────╯
       │                            │                                  │
       │ visual feedback            │ read-back                        │ Design MCP
       │                            │                                  ▼
       │                     ╭──────▼───────╮                  ╭───────────────╮
       ╰────────────────────▶│ Render gate  │                  │ Claude Design │
          acceptance         │ and handoff  │◀── project URL ──┤ cloud project │
                             ╰──────────────╯                  ╰───────────────╯
```

| Stage | User | Amp completion criterion |
| --- | --- | --- |
| Brief | Provides the goal, users, screens or states, constraints, and acceptance criteria. Explicitly opts into Claude Design. | Confirms new versus existing project. Limits `workingDirectory` and local reads to relevant paths. Separates observed style evidence from interpretation. |
| Identity | Confirms the intended project and design system. | Records exact project, deliverable and design-system identities, Claude Code session ID, and audit path. Does not rely only on default design-system status. |
| Cloud operation | Authorizes creation or refinement. | Keeps inspection read-only. Applies one bounded delta for creation or refinement. Broad, destructive, shared-project, or multi-project work gets fresh confirmation. |
| Render gate | Provides browser sign-in when the deliverable requires it. | Opens Present → Fullscreen in dedicated Chrome. Inspects a current, non-blank screenshot at the intended viewport. |
| Iteration | Accepts a direction or names concrete defects. | Sends evidence-based deltas to the same project. Repeats the render gate after every mutation. |
| Handoff | Accepts any remaining limitation. | Writes the versioned handoff manifest and returns it with the deliverable URL and latest verified screenshot. |

The plugin stores no Amp-thread-to-Claude-session mapping.

For each iteration, pass the prior `sessionId` and project ID or URL. Tell Claude to reopen the identified project before applying a delta. The project URL recovers canvas identity. Only the session ID resumes the prior Claude Code conversation.

The handoff manifest records:

- schema version
- project name, ID and URL
- deliverable name, nullable ID and URL
- nullable design-system name and ID
- nullable Claude Code session ID and audit path
- verified skill SHA-256 and assembled Claude Code prompt SHA-256
- viewport width, height and device-scale factor
- separate Claude subscription, Design consent and browser-access states
- approval state, decisions and unresolved feedback
- screenshot path, capture time, `present-fullscreen` mode and review status
- each defect and its `open`, `fixed` or `accepted` status

Use real JSON values and `null` for unavailable fields. Record authentication state only. Do not record credentials or browser state.

If a mutating call times out or is ambiguous:

1. Preserve its audit path and session ID.
2. Inspect the target project.
3. Apply only the missing delta.

Mutation idempotency is not guaranteed.
If Claude failed before session initialization, the preassigned ID may not have a persisted conversation; project inspection remains authoritative.

## Permissions and side effects

Claude may read the selected working directory. It may create or modify Claude Design cloud projects.

`includeRawTranscript: true` stores sensitive raw stdout and stderr. Use it only for necessary debugging.

`DesignSync` may read the approved local source directory and sync only the mapped files to the named Claude Design project. Use the narrowest source directory that contains those files. It remains experimental.

Setup is a one-time local prerequisite:

```bash
claude update
claude mcp add --scope user --transport http claude-design https://api.anthropic.com/v1/design/mcp
claude -p -- '/design consent'
```

Claude Code 2.1.181 or newer is required.

Run the consent command without an ambient `ANTHROPIC_API_KEY`. Claude Code must use the Claude subscription login for organization connectors.

## Examples

Create one identified project and establish the review loop:

```json
{
  "prompt": "Use Claude Design to create exactly one project named <project name> with design-system ID <ID>. Read only <paths> for context. Before writing, summarize the cloud mutation. Return the stable project ID and URL, then read back the project files for review.",
  "skillSha256": "<64-character SHA-256 of the loaded projected skill>",
  "workingDirectory": "/path/to/project"
}
```

Apply one delta after visual review:

```json
{
  "prompt": "Reopen project <ID or URL>. The approved direction is <decision>. Apply only this delta: tighten information density and improve keyboard focus states. Read back the changed files or markers.",
  "skillSha256": "<64-character SHA-256 of the loaded projected skill>",
  "sessionId": "<session ID returned by the first call>",
  "workingDirectory": "/path/to/project"
}
```

Upload exact local files after the user approves the project, source directory and path list:

```json
{
  "prompt": "Reopen project <project ID>. Upload only the approved files with DesignSync, verify the remote file list, then apply the named design delta.",
  "skillSha256": "<64-character SHA-256 of the loaded projected skill>",
  "sessionId": "<session ID returned by the earlier call>",
  "workingDirectory": "/path/to/project",
  "approvedDesignSyncUpload": {
    "projectId": "<Claude Design project UUID>",
    "localDir": "/path/to/project/app/raw-traces",
    "files": [
      {
        "path": "raw-traces/raw/q9.jsonl",
        "localPath": "raw/q9.jsonl"
      },
      {
        "path": "raw-traces/amql/q9.jsonl",
        "localPath": "amql/q9.jsonl"
      }
    ]
  }
}
```

Pass `approvedDesignSyncUpload` only after the user approves that exact project, directory and path list. A general request to use Claude Design does not approve a local upload.

Recover source in a fresh session for an authorized local handoff:

```json
{
  "prompt": "Open project <ID or URL>. Current approval: <state>; decisions: <summary>; unresolved feedback: <items>. Return the exact complete content of <file> in the response. Do not attempt a local export.",
  "skillSha256": "<64-character SHA-256 of the loaded projected skill>",
  "workingDirectory": "/path/to/project"
}
```

## Troubleshooting

- `/design` is unavailable: update Claude Code to 2.1.181 or newer.
- Claude Design is disconnected: remove ambient API-key authentication and run `/design consent` using the Claude subscription login.
- Claude Design returns `needs_project_grant` while the project settings already show write access: confirm the Agent SDK runner uses `default` mode, removes `mcp__claude-design__*` from `allowedTools`, and handles the project handshake through `canUseTool`.
- `DesignSync.finalize_plan` is denied: get approval for the exact upload plan, pass it as `approvedDesignSyncUpload`, and confirm the Agent SDK runner handled the request through `canUseTool`. Do not use `--permission-prompt-tool`, `auto` or bypass mode for this approval.
- DesignSync approval mismatch: compare the requested project, resolved `localDir`, ordered remote paths, local mappings and empty delete list with `approvedDesignSyncUpload`. Ask for new approval if any value changes.
- Enterprise account: ask an administrator to enable Claude Design.
- Wrong design context: stop the mutation, omit `sessionId` to start fresh, and provide the complete handoff packet with the intended project ID or URL.
- Timeout or ambiguous mutation: use the audit path and session ID to inspect the project before retrying; request only the missing delta.
- `output exceeded the 5 MiB limit`: inspect the project with the returned session ID before issuing a narrower follow-up.

## Maintenance notes

Keep this capability separate from the read-only `claude_code_subagent`. Do not broaden that tool's permissions.

Run `bun amp/scripts/test-claude-design-subagent.ts` for deterministic boundary and failure-output coverage.

Verify syntax and registration locally. Then use a uniquely named disposable project for supervised live mutation tests.
