# Scan BigQuery values

A column-name scan and a value scan find different things. Names miss credentials in free text, JSON and error messages. Values miss encrypted or hashed columns whose format has no rule. Do both, and use one to check the other.

## Run it

```bash
S=<skill directory>/scripts/leakscan.py
$S self-test --bq-project P                    # runs every rule on a literal row; reads no table
$S bq --project P --out DIR                    # lists tables and sizes; reads no values
$S bq --project P --out DIR --read-values --max-gb 200 --max-total-gb 2000
```

`bq` uses the active `gcloud` account. Repeat for each project. Show the user the sizes from the second command and agree both limits before the third. Start with one dataset (`--dataset`) that holds a known case.

The scan reads every text column, including nested fields, JSON and BYTES, in every region the project uses. Rerun the same command to retry tables that failed. A finished table is skipped only while the table and the rules are unchanged. The last row for a table in `coverage.jsonl` is the current one.

- `--max-gb` limits one table. A table over it is an `error`, not a clean result.
- `--max-total-gb` limits everything read into the same `--out`, across reruns. It counts each query at the most it could read, so it stops early, never late. Small tables go first; the rest are `deferred`. Use the same `--out` for the whole approval: a new folder starts a new total.

## Read the results

- `count` is the number of rows that match in a column. `distinct_first` counts different values, looking only at the first match in each cell, so treat it as a minimum. Many rows with one distinct value is usually one leak repeated by a pipeline.
- `sha12_sample` lets you find the same value elsewhere:

  ```sql
  select count(*) as n_rows
  from `p.d.t`
    , unnest(regexp_extract_all(col, r'ghp_[A-Za-z0-9]{36}')) as k
  where substr(to_hex(sha256(k)), 1, 12) = '<hash prefix>'
  ```

- A column ending in `~base64` or `~bytes` matched after decoding.
- `secret_field` fires on a telling column or key name with any value of 6 characters or more. Expect many hits. Check the column's meaning before calling it a credential: a hash, an encrypted value, an ID and a live token look alike by name.

## Encrypted columns

Ciphertext has no public pattern. Read the application's encryption code for the format (prefix, separator, encoding, length), write a rule, and test it against a column you know is encrypted:

```json
{"app_ciphertext": {"re": "\\b(v1:[A-Za-z0-9+/]{24,}={0,2}:[A-Za-z0-9+/]{16,}={0,2})", "token": true}}
```

Pass it with `--rules FILE`. Rules use RE2 syntax with one capturing group. Report who holds the key: ciphertext matters only as much as the key's exposure.

## What this does not cover

Name these in the report, or scan them by hand:

- tables that require a partition filter: `coverage.jsonl` lists them as `unread`
- SQL text in views, routines, scheduled queries and `INFORMATION_SCHEMA.JOBS`, which can hold pasted credentials
- URL encoding, HTML entities, hex, and base64 inside longer text: SQL decodes only a cell that is base64 as a whole. Export columns that hold web requests or logs and scan them as files
- compressed or binary values: export the column and scan it as files
- datasets your account cannot list, which do not appear anywhere in the output
- old data still reachable through time travel after a delete

## Mistakes to avoid

- `bq query` returns 100 rows unless you set `--max_rows`. A truncated list looks complete.
- `INFORMATION_SCHEMA` is per region. Scanning only `region-us` skips datasets elsewhere.
- Excluding `ci_`, `dev_`, `_bak` and snapshot datasets hides the largest copies.
- `INFORMATION_SCHEMA.COLUMNS` shows top-level columns only. For a name scan use `COLUMN_FIELD_PATHS`.
- `TO_JSON_STRING` writes a line break as `\n`. A `\b` right after it does not match, because `n` is a letter. The script handles this; hand-written queries must replace `\\[nrt]` with a space first.
- A warehouse copy can be days behind the live database, so it cannot show a recent rotation.
