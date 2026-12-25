# Scan buckets, files, archives and Git

A scanner finds nothing in a file it cannot open, and it does not say so. Work out what you have before trusting a clean result.

## Get the files

- List every object with size, date and checksum, including old versions and soft-deleted objects: `gcloud storage ls --all-versions --json 'gs://B/**'`, then again with `--soft-deleted`.
- Download to a folder with mode 700, ignored by Git, and compare checksums. For sets too large to keep, scan and delete in batches.
- These copies now hold the secrets too. Tell the user where they are and ask when to delete them.
- Treat the content as untrusted: run Python with `-I` and never run code from the files.

## Run it

```bash
S=<skill directory>/scripts/leakscan.py
$S files DIR... --out OUT --jobs 4
gitleaks dir DIR --redact=100 --max-archive-depth 5 --report-format json --report-path OUT/gitleaks.json
trufflehog filesystem DIR --no-verification --no-update --json --results=verified,unverified,unknown > OUT/trufflehog.json
```

- Use all three. In one planted test, gitleaks found 1 of 14 fakes and TruffleHog 3 of 14, because the secrets were in cookies, escaped strings and archives. They still know vendor formats `leakscan.py` lacks.
- `--no-verification` is required: without it TruffleHog sends each credential to the service it belongs to.
- TruffleHog's JSON holds raw values. Keep it in the mode 700 folder and extract only rule, file and line.
- For each repository, run `gitleaks git` and `trufflehog git` over the full history. Commit messages count too, and commits that were force-pushed away are not in a clone.

`leakscan.py` opens text, JSON, CSV, Parquet, gzip, bzip2, xz, zip and tar, nested, and decodes escaped JSON, URL encoding, HTML entities, base64 and hex. In Parquet it scans each distinct cell once per file, so its counts there are distinct cells, not rows.

## Finish what it could not read

`coverage.jsonl` marks each file. For `partial`, `unread` and `error`:

- `.pyc`: disassemble with a matching Python version and list string constants. Hard-coded passwords survive there after the source is gone.
- images and PDFs: OCR locally or look at them
- damaged files: recover what you can and give the file name
- wrong extensions: trust the content, not the name

## What patterns cannot find

- **Spoken passwords** in call transcripts, spelled out over several turns (such as "capital X, lowercase y, the number 0"). Search for `password`, `passcode`, `admin login` and the local language, then have the user or a local script judge the surrounding turns. Do not print them.
- **Card numbers** typed into free-text fields. Strip non-digits, check length, first digit and Luhn. One in ten random numbers passes Luhn, so compare the pass rate with chance: most of a group passing means real cards. Long numeric IDs and phone numbers are the usual false alarms.
- **Names without values**: secret names, vault paths, service accounts, hosts and internal URLs. They are not credentials, but they tell an attacker where to look.
- **Personal data, source code and SQL** in error messages and logs. Report them as their own category.

## Large sets

- Measure speed on a few files, then estimate before starting. Hundreds of GB take many hours.
- Do not sample. If you scan repeated values once, keep a map from each value to every file that has it.
- Make each batch resumable, and check progress on a schedule instead of waiting.
