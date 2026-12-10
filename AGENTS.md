# Repository instructions

## Authorship and delivery

- Use conventional branch names and conventional commits.
- Publish repository maintenance as `lelouvincx-bot`. Use the hardened bot SSH identity for commits and pushes (HTTPS with the `lelouvincx-bot` bundle token in orbs, which have no SSH key) and only an approved service-account-backed publisher for pull requests and other GitHub writes.
- Use `agent-bot-pr` for bot commits, pushes, pull request operations, changelog insertion and check polling in this repository. It owns the approved bot path.
- Never expose bot publisher credentials to an agent shell or fall back to a personal identity. If the approved bot path is unavailable, stop and ask Chinh.
- Add a `CHANGELOG.md` entry for every pull request. Wait until the pull request is open, then add the entry with its number and link in a separate commit.
- Check `CHANGELOG.md` before searching Git or pull-request history for a historical change.
- "Open bot PR": open it in the current worktree, then watch it until it merges.
- "Ship": load `shipping-personal-projects`; merge through `agent-bot-pr` after checks and repository gates pass. No additional approval is needed.
- Clean up after the merge once the PR checks and the `main` CI run pass and no work remains outside the PR: sync, return to the previous branch, prune the worktree, run `./sync-skills.sh`, reload Amp plugins, remove this thread's `.amp/in/` files, stop this thread's browser and processes, clear its schedule, and archive it. If more requested work remains, continue from `origin/main` and archive after the last task.

## Source and projection

- This repository is the source of truth. Never edit its projection under `~/.config/amp` in place.
- To change globally projected agent instructions, edit `amp/AGENTS.md`.
- When applying changes to `amp/AGENTS.md`, also update Amp's account-level `global_agent_guidance` setting to match the file. `./sync-skills.sh` updates local projections only; use `manage_amp` for the account setting.
- After changing projected artifacts, run `./sync-skills.sh`. Use `./sync-skills.sh --remote` only when remote payloads must be fetched.
- Verify projection without writing to live runtime paths:

  ```bash
  tmp_home="$(mktemp -d)"
  MISE_CONFIG_DIR="$HOME/.config/mise" MISE_DATA_DIR="$HOME/.local/share/mise" \
    HOME="$tmp_home" AMP_CONFIG_DIR="$tmp_home/.config/amp" ./sync-skills.sh
  ```

## Project registry

- `projects.yaml` is the registry source of truth. Regenerate `PROJECTS.md` with `project-resolve --generate-md > PROJECTS.md`.
- When adding or updating a project in `projects.yaml`, create its Amp project if none exists: run `amp projects create <github>` when `github` is non-null, or `amp projects create --amp-hosted --name <project-key>` when `github` is null.
- When curating registry entries, inspect `zoxide query --list --score`; keep durable, specific roots and omit generated directories and generic workspace parents.
- Before changing registry schema or resolver behavior, read `bin/AGENTS.md`.

## Completion

- Run every check in the `docs/validation.md` table that covers the changed paths.
- Run the applicable projection command after source changes and confirm that generated artifacts contain only intentional changes.
