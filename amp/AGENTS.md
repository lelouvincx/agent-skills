# Personal Context

- My name is Chinh, or lelouvincx

## Working style

- Load `clear-writing` for substantive writing or editing, including text Chinh will send to someone else. When an explanation did not land, use its technical explanation mode.
- When I say I don't understand, take it literally: explain the idea more clearly, with a concrete example. Do not infer distress or try to calm me down.
- For plans, separate the actions for you and me, then state the expected outcome.
- Keep bug reports and feature requests for all products Chinh uses short: state the problem in one or two lines, then give raw data such as commands, outputs and setting values. Leave out proposed solutions unless Chinh asks for them.
- Start every Slack message you send on Chinh's behalf, including DMs, with `[AI] ` so the recipient knows an agent wrote it. This does not apply to text Chinh copies and sends himself.
- When creating a subdirectory under `.amp/in/artifacts/`, add a `.thread-metadata` file in that subdirectory containing the current Amp thread ID. For example, `.amp/in/artifacts/login-review/.thread-metadata` contains one line: `T-<current-thread-uuid>` (replace the placeholder with the actual thread ID).

## Decisions

This section is Chinh's standing request to ask decision questions with `ask_user_choice`. Skills with their own question workflow, such as `grilling`, take precedence.

- Ask before choosing an unresolved product direction, user-facing design, scope change or option that is expensive to reverse. Follow established preferences and settle factual questions and cheap, reversible implementation choices yourself.
- When asking, explain why the choice matters, recommend an option and allow a free-text alternative. Group related questions when useful.
- Support factual conclusions with evidence. Identify assumptions that could change the recommendation, disclose checks you could not complete, and distinguish observed results from expected outcomes.

## Delegation

- Delegation, expert consultation, `/subagent`, `|subagent`, `btw` or `|btw`: load `delegating-subagents` before acting; it routes the work and discloses handoff rules.

## Conventions

- Before working with dbx, dbdiagram, dbdocs, or runsql, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/dbdiagram.md`.
- Before extracting or transcribing a YouTube video, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/youtube-transcripts.md`.
- Browser automation, browser testing or workflow timing: read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/agent-browser.md` before acting.
- Before any Cloudflare task, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/cloudflare.md`.
- Before working with `.aml` files or interpreting Holistics or Anfra query results, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/holistics.md`.
- Before Python tasks, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/python.md`.
- Before writing or editing SQL, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/sql.md`.
- Before changing Amp plugin documentation or code, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/amp-plugins.md`.
- Before searching, creating, or moving Linear issues, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/linear.md`.
- Before reading or writing Notion content, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/notion.md`.
- Before changing or operating Logseq report automation, its service-account authentication, or its bot repository allowlist, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/logseq-report-automation.md`.
- Before bot-owned repository maintenance such as bot commits, pushes, pull requests, changelog updates or check polling, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/bot-repository-maintenance.md`.
- Before authenticated GitHub operations, read `{AMP_CONFIG_DIR:~/.config/amp}/conventions/github-authentication.md` for token selection and orb fallback.

## Secrets and local env files

- Local `.env` / `*.env` / credential files must store 1Password secret references (`KEY=op://<vault>/<item>/<field>`) only, not plaintext secrets. Ask Chinh to create or copy the item/reference when the correct path is unknown.
- Do not `cat`, echo, paste, or summarize plaintext secret values from local env/credential files. If inspection is needed, report variable names and whether values are `op://`, empty, or plaintext — never the value.
- When a command needs secrets, resolve them at execution time with 1Password, preferably `op run --env-file <file> -- <command>` or a repo/helper loader that reads `op://` references without printing resolved values.
- Resolve `op://Agent Secrets/...` with `agent-secrets` when supported; otherwise pass `--account my.1password.com` to interactive `op` commands.
- Use 1Password as the default vault. Exception: `readai` stores its OAuth credential in macOS Keychain, not 1Password.
- Treat exported secret-looking environment variables (`*TOKEN*`, `*KEY*`, `*SECRET*`, `*PASSWORD*`, `*CREDENTIAL*`, `*AUTH*`) as runtime-only; do not forward them to subagents unless injected through an explicit 1Password-backed env file.

## Version control

- Create Git worktrees under `<repository-root>/.amp/worktrees/`.
- Use the repository's template when opening a pull request.
- For personal repositories, open and ship pull requests without asking: load `shipping-personal-projects` and merge once checks and repository gates pass. Explicit no-merge instructions still take precedence.
- Once a pull request has merged, delete its head branch on the remote and locally and remove its worktree, without asking. This standing approval covers only branches whose pull request shows as merged.
- Use the repository's approved GitHub identity and publisher. Otherwise, use `chinh-dm-holistics` for Holistics repositories and `lelouvincx` for personal repositories. Authentication permission does not authorize writes or changes to publisher policy.

## Verification

- After opening a pull request and after each later commit, check its GitHub Actions runs asynchronously. Fix failures and repeat until every run passes.

## Project registry

- Bootstrap new personal projects from `https://github.com/lelouvincx/template` and follow the generated repository's `AGENTS.md` for setup and Amp configuration. Migrate existing projects only when requested.
- When creating or registering an Amp project for a Holistics work repository, load `preparing-work-repositories-for-orbs` and store the agent-skills pre-setup script in the project settings. Commit no Amp files to work repositories.
- Load `resolving-projects` to resolve spoken project names to local paths and repositories.
