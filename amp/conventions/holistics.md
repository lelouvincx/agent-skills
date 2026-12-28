# Holistics conventions

- Refer to the [Holistics documentation index](https://docs.holistics.io/llms.txt) for current product and reference documentation.
- Before reading, creating, or editing `.aml` files, load `develop-amql` and `search-docs`.
- Treat Holistics query results as capped at 1,000 rows. Do not assume a 1,000-row result is complete unless the query guarantees at most 1,000 rows.

## AMQL modeling

- Prefer mapping tables or views directly in AML and defining analytical calculations in AQL. Use SQL query models or SQL field definitions when AQL cannot express the logic cleanly.
- Use calculated dimensions for reusable attributes that people group or filter by.
- Define single-model aggregations as model measures.
- Define cross-model aggregations and calculations that build on other metrics as dataset metrics.
- Keep ad-hoc calculations in the chart’s AQL query.

## User attributes

- Use the Holistics API when reading or modifying user attributes.
- Fetch the current API specification with `curl https://docs.holistics.io/api/v2.yml` before choosing an endpoint or request shape.
- In order to interact with user attributes: authenticate with a Holistics API key.

## Anfra serve in an orb

- `anfra serve` rejects requests whose `Host` is not `127.0.0.1` or `localhost`, with HTTP 400 `invalid_request`. It has no setting to allow another host, so an Amp portal pointed at it fails.
- To show it through a portal, run `anfra serve --addr 127.0.0.1:<port>` as one supervised service, and a reverse proxy as the portal service. The proxy rewrites `Host`, `Origin` and `Referer` to `127.0.0.1:<port>` and forwards upgrades and event streams, which live reload uses. Keep `anfra serve` on loopback: it has no authentication.
- Open Data Apps at `/apps/<folder>/<name>`, without `.html`. The `.html` path renders "No Data App at …".
- A Data App page queries only the datasets in its `<meta name="anfra-datasets" content="…">`. When KPIs stay empty, check `anfra validate` and the log from `anfra status` for "Unknown dataset".

## Anfra bug reports and feature requests

- Report Anfra bugs and feature requests to the internal Anfra team by sending a message to the Slack channel [#product-anfra-feedback](https://holistics.slack.com/archives/C0CG5T19MDK) (channel ID `C0CG5T19MDK`).

## Code sync

- `holistics sync-code` synchronizes the entire repository in both directions.
- `.gitignore` does not limit its scope. Ignored local files can be uploaded, and cloud edits or deletions can be applied locally.
- Before starting, inspect local files—including ignored files—and move or back up unrelated files outside the synced repository. Diverged non-UTF-8 files, such as images and PDFs, fail automatic merge and remain local; reconcile each reported failure manually.
- Code sync skips files larger than 5 MiB.
- Leave the process running through transient timeout and connection errors so it can recover automatically. Treat a failed session refresh as terminal.
- When cloud and local changes conflict, stop code sync, resolve the conflict locally, then restart code sync.
- Find each sync session's `sync.log` and `state.json` under `~/.holistics/sync/<session-id>/`.
- After stopping sync, inspect `git status` and `git diff`, confirm the end of the session’s `sync.log` shows the expected final events and stop, and verify `state.json` reports `dirty_count: 0`, `conflicts: []`, and `last_error: null`.

## Publish

- Before publishing, commit and push the local changes, merge them into the repository's default `main` or `master` branch, then run [`submit publish`](https://docs.holistics.io/docs/development/local-agentic-development#publish-1).
- If publishing needs a Holistics API key and none is available, ask Chinh to provide it.
