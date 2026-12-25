# Record findings and end the run

Write `findings.json` next to `hits.jsonl`, then run `leakscan.py check --out DIR --report REPORT.md`. It writes `run.json` with `complete` or `incomplete` and every reason.

```json
{
  "scanned_by": "scan-agent-1",
  "findings": [
    {"id": "f1", "verdict": "real", "type": "GitHub token", "count": 3,
     "hits": {"<key>": "<version>"},
     "severity": "high", "works": "unknown", "action": "Owner revokes it, then checks its audit log",
     "readers": "everyone with viewer access to the raw dataset",
     "comes_back": "yes, the daily sync reloads it from the source",
     "verifier_agent": {"id": "verify-1", "verdict": "real", "count": 3}},
    {"id": "f2", "verdict": "possible", "type": "OAuth token", "count": 5, "hits": {},
     "missing_fact": "whether the test used a live account", "who_can_answer": "owner of the connector", "verifier_agent": {}},
    {"id": "f3", "verdict": "dummy", "type": "cache keys", "count": 900, "hits": {}, "reason": "short hashes in cache key strings", "verifier_agent": {}}
  ],
  "closed_gaps": {"proj.ds.big_table": "scanned by hand, one month at a time"},
  "final_check": {"by": "critic-1", "missing": []}
}
```

- One finding is one credential or one group of alike hits, however many places hold it. Copy `key` and `version` from `hits.jsonl` with a short script. Each hit belongs to exactly one finding.
- `count` is the number of rows or matches at those locations.
- `closed_gaps` maps a source pattern, or an exact `why` from `coverage.jsonl`, to how the gap was closed. Leave a gap out if nobody closed it: an honest `incomplete` is a valid result.

## Verdicts

- **real**: it is, or was, a working credential. Only real findings get a severity.
- **possible**: one named fact is missing and a named person or team can supply it. If you cannot name both, keep investigating.
- **dummy**: not a credential, with the evidence in `reason`.

`works` is separate from the verdict. Write `yes` or `no` only on evidence that did not use the credential, otherwise `unknown`.

Severity comes from what the credential opens and who can read the copies:

- **critical**: production data of many customers, or admin control
- **high**: production systems, source code or one customer's data
- **medium**: limited or non-production access
- **low**: little access, or a key meant to be public that lacks restrictions

Lower it one step when there is evidence that the credential no longer works. `unknown` does not lower it.

A dismissal lasts only while both its data and its rule are unchanged. `check` reopens a finding when either changes, because the hit's `version` changes. Judge it again instead of copying the new version in. Tables that load daily therefore reopen on every run.

## Brief the verifier agent

Use a fresh agent that did not scan. It must reach its own answer, so it must not see the first agent's reasoning, verdict, count or severity, or a thread link that shows them. Give it only:

- the locations and the rule name, for real, possible **and dismissed** findings mixed together and unlabelled
- the hard rules in `SKILL.md`, the verdict definitions above, and the approved limits
- the task: "For each location, decide real, possible or dummy, count the rows or matches with your own query, look for copies outside this list, and say what evidence you used."

Dismissed findings matter as much as real ones: a wrong "nothing here" is the mistake nobody notices later.

Compare the answers yourself. When they differ, find out why from the data, then ask another fresh verifier agent if the finding changed. Never settle it by showing one agent the other's answer.

## Final coverage check

Give one more fresh agent the approved scope and `coverage.jsonl`, not the findings. Ask what is absent: regions, projects, datasets the account cannot list, views, SQL text in routines and scheduled queries, file types, Git history, compressed columns. Scan what it finds if the limits allow, and put the rest in `missing`.
