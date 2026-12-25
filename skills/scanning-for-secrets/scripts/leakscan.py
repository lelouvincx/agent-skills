#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyarrow>=17"]
# ///
"""Find credentials in files and BigQuery values. Never prints or stores a value.

  leakscan.py self-test                         plant fake secrets, fail if one is missed
  leakscan.py files PATH... --out DIR           scan files, folders and archives
  leakscan.py bq --project P --out DIR          list tables and the most the scan can read
  leakscan.py bq --project P --out DIR --read-values --max-gb N --max-total-gb N
                                                read table values and count matches
  leakscan.py check --out DIR [--report FILE]   check DIR/findings.json and end the run

Output in DIR (mode 700):
  hits.jsonl      where, rule, count, and a hash prefix for long random values
  coverage.jsonl  per file or table: ok, empty, partial, unread, deferred or error, and why
  spend.jsonl     bytes set aside per BigQuery query; the total limit counts all of it
  run.json        written by check: complete or incomplete, and every reason

Rules are RE2-compatible with exactly one capturing group: the secret itself.
Add your own with --rules FILE: {"rule_name": {"re": "...(...)...", "token": true}}
"""
import argparse, base64, binascii, bz2, collections, concurrent.futures, datetime, fnmatch, gzip, hashlib
import html, io, json, lzma, os, re, secrets, string, subprocess, sys, tarfile, tempfile
import urllib.parse, zipfile

# token=True: long and random, so a hash prefix cannot be reversed by guessing.
# token=False: may be a short human password, so no hash is ever stored.
NAME = (r"(?:secret|passw(?:or)?d|passcode|pwd|token|api[_-]?key|private[_-]?key"
        r"|access[_-]?key|credential|encryption[_-]?key|signing[_-]?key)[A-Za-z0-9_.-]{0,60}")
Q = r"""\\*["']?"""  # optional quote, escaped any number of times
RULES = {
    "private_key": (r"(-----BEGIN [A-Z0-9 ]*PRIVATE KEY)", False),
    "private_key_base64": (r"(LS0tLS1CRUdJTi[A-Za-z0-9+/]{16,})", False),
    "gcp_service_account": (r"private_key_id" + Q + r"\s*[:=]+>?\s*" + Q + r"([0-9a-f]{40})", True),
    "aws_key_id": (r"\b((?:AKIA|ASIA)[0-9A-Z]{16})\b", True),
    "google_api_key": (r"\b(AIza[0-9A-Za-z_-]{35})", True),
    "google_oauth": (r"\b(ya29\.[0-9A-Za-z_-]{20,}|1//0[0-9A-Za-z_-]{20,}|GOCSPX-[0-9A-Za-z_-]{20,})", True),
    "github_token": (r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})", True),
    "gitlab_token": (r"\b(glpat-[A-Za-z0-9_-]{20,})", True),
    "slack_token": (r"\b(xox[abeoprs]-[A-Za-z0-9-]{20,})", True),
    "webhook_url": (r"(?i)(https?://(?:hooks\.slack\.com/(?:services|workflows|triggers)|discord(?:app)?\.com/api/webhooks|hooks\.zapier\.com)/[A-Za-z0-9/_-]{16,})", True),
    "linear_key": (r"\b(lin_[a-z]{2,8}_[A-Za-z0-9]{30,})", True),
    "stripe_key": (r"\b((?:sk|rk)_live_[0-9A-Za-z]{16,})", True),
    "sendgrid_key": (r"\b(SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,})", True),
    "ai_provider_key": (r"\b(sk-(?:proj-|ant-|svcacct-)?[A-Za-z0-9_-]{32,})", True),
    "npm_or_hf_token": (r"\b(npm_[A-Za-z0-9]{36}|hf_[A-Za-z0-9]{30,})", True),
    "databricks_or_dbt_token": (r"\b(dapi[0-9a-f]{32}|dbt[cs]_[A-Za-z0-9_-]{30,})", True),
    "notion_token": (r"\b(ntn_[A-Za-z0-9]{40,}|secret_[A-Za-z0-9]{43})\b", True),
    "circleci_token": (r"\b(CCI(?:PAT|PRJ)_[A-Za-z0-9_]{20,})", True),
    "jwt": (r"\b(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{16,})", True),
    "signed_url": (r"(?i)[?&](?:x-amz-signature|x-goog-signature|signature|sig)=([A-Za-z0-9%+/=_-]{20,})", True),
    "url_password": (r"(?i)\b[a-z][a-z0-9+.-]{1,20}://[^/\s:@\"'\\]{1,80}:([^/\s@\"'\\]{3,128})@", False),
    "url_secret_param": (r"(?i)[?&](?:access_token|refresh_token|id_token|_?token|api_?key|client_secret|secret|password|passwd|pwd)=([^&\s\"'#\\<>]{6,})", False),
    "auth_header": (r"(?i)\bauthori[sz]ation" + Q + r"\s*[:=]+>?\s*\[?\s*(?:-\s*)?" + Q + r"(?:basic|bearer|token)\s+([A-Za-z0-9._~+/=-]{8,})", False),
    "cookie": (r"(?i)\b(?:set-)?cookie" + Q + r"\s*[:=]+>?\s*\[?\s*(?:-\s*)?" + Q + r"[A-Za-z0-9_.-]{1,64}=([^;\s\"'\\]{16,})", False),
    "set_cookie_item": (r"(?i)\b[A-Za-z0-9_.-]{1,64}=([^;\s\"'\\]{16,});\s*(?:path|domain|expires|max-age|secure|httponly|samesite)\b", False),
    "password_hash": (r"(\$2[abxy]\$[0-9]{2}\$[./A-Za-z0-9]{53}|\$argon2[a-z]{1,2}\$[^\s\"'\\]{20,})", True),
    "secret_field": (r"(?i)" + NAME + Q + r"\s*(?:=>|:=|=|:)\s*" + Q + r"([^\s\"'\\,;(){}\[\]<>]{6,})", False),
    "password_in_text": (r"(?i)\b(?:password|passcode|mật khẩu|mat khau)\s*(?:is|was|là|la)\s*:?\s*" + Q + r"([^\s\"'\\,;]{4,})", False),
}
# Lowercase text a rule cannot match without. Skips most rules on most text; a rule not listed always runs.
NEEDS = {
    "private_key": ["private key"], "private_key_base64": ["ls0tls1crudjti"], "gcp_service_account": ["private_key_id"],
    "aws_key_id": ["akia", "asia"], "google_api_key": ["aiza"], "google_oauth": ["ya29.", "1//0", "gocspx-"],
    "github_token": ["ghp_", "gho_", "ghu_", "ghs_", "ghr_", "github_pat_"], "gitlab_token": ["glpat-"], "slack_token": ["xox"],
    "webhook_url": ["hooks.", "webhooks"], "linear_key": ["lin_"], "stripe_key": ["k_live_"], "sendgrid_key": ["sg."],
    "ai_provider_key": ["sk-"], "npm_or_hf_token": ["npm_", "hf_"], "databricks_or_dbt_token": ["dapi", "dbtc_", "dbts_"],
    "notion_token": ["ntn_", "secret_"], "circleci_token": ["ccipat_", "cciprj_"], "jwt": ["eyj"], "signed_url": ["sig"],
    "url_password": ["://"], "url_secret_param": ["token=", "key=", "secret=", "passw", "pwd="], "auth_header": ["authori"], "cookie": ["cookie"],
    "set_cookie_item": ["path", "domain", "expires", "max-age", "secure", "httponly", "samesite"], "password_hash": ["$2", "$argon2"],
    "secret_field": ["secret", "passw", "passcode", "pwd", "token", "key", "credential"], "password_in_text": ["passw", "passcode", "kh"],
}
PLACEHOLDER = re.compile(r"(?i)^(?:x{4,}|\*{3,}|\.{3,}|null|none|nil|true|false|undefined|redacted|filtered|\[?masked.*|"
                         r"change_?me|example.*|your[_-].*|dummy.*|fake.*|test\w{0,6}|password\d{0,4}|abc\w{0,6}|<.*|\$\{?.*|%[({]?.*|op://.*)$")
MAX_DEPTH, CHUNK, MAX_MEMBER = 5, 8 << 20, 2 << 30
COMPILED = {}


def load_rules(path=None):
    if path:
        for name, r in json.load(open(path)).items():
            RULES[name] = (r["re"], bool(r.get("token")))
            NEEDS.pop(name, None)
    for name, (rx, _) in RULES.items():
        c = re.compile(rx)
        if c.groups != 1:
            sys.exit(f"rule {name}: needs exactly one capturing group, has {c.groups}")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or "'''" in rx:
            sys.exit(f"rule {name}: use a lower_snake_case name and no triple quotes")
        COMPILED[name] = c


def sha(value):
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:12]


def identity(place, rule, data):
    """key: where a hit is. version: changes when the data there or the rule changes, which reopens a verdict."""
    return {"key": sha(json.dumps([*place, rule])), "version": sha(json.dumps([RULES[rule][0], data]))}


def hint(rule, value, text, end):
    """A fact that helps triage without showing the value."""
    if PLACEHOLDER.match(value):
        return "placeholder-like"
    if rule == "jwt":
        try:
            body = value.split(".")[1]
            exp = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))).get("exp")
            return "expires " + datetime.datetime.fromtimestamp(exp, datetime.UTC).date().isoformat() if exp else "no expiry"
        except Exception:
            return "expiry unreadable"
    if rule in ("signed_url", "aws_key_id"):
        near = text[max(0, end - 3000): end + 3000]
        d = re.search(r"(?i)x-(?:amz|goog)-date=(\d{8})", near)
        e = re.search(r"[?&]Expires=(\d{10})", near)
        if d:
            return "signed link, signed " + d[1]
        if e:
            return "signed link, expires " + datetime.datetime.fromtimestamp(int(e[1]), datetime.UTC).date().isoformat()
    if len(value) >= 20 and len(set(value)) < 7:
        return "low variety"
    return ""


# ---------- files ----------
class Report:
    def __init__(self):
        self.hits, self.where, self.cov, self.digest = collections.Counter(), {}, [], ""

    def add(self, other):
        self.hits.update(other.hits)
        self.where.update(other.where)
        self.cov += other.cov

    def hit(self, source, layer, rule, value, text, end, line):
        token = RULES[rule][1]
        key = (source, layer, rule, len(value), sha(value) if token else None, hint(rule, value, text, end))
        self.hits[key] += 1
        self.where.setdefault(key, (line, self.digest))

    def cover(self, source, status, why="", size=0):
        self.cov.append({"source": source, "status": status, "why": why, "bytes": size})

    def save(self, out):
        os.makedirs(out, mode=0o700, exist_ok=True)
        os.chmod(out, 0o700)
        with open(os.path.join(out, "hits.jsonl"), "w") as f:
            for k, n in sorted(self.hits.items(), key=str):
                h = dict(zip(("source", "layer", "rule", "len", "sha12", "hint"), k))
                line, digest = self.where[k]
                f.write(json.dumps(identity((k[0], k[1], k[3], k[4], k[5]), k[2], digest) | h | {"count": n, "first_line": line}) + "\n")
        with open(os.path.join(out, "coverage.jsonl"), "w") as f:
            for c in self.cov:
                f.write(json.dumps(c) + "\n")
        print("coverage:", dict(collections.Counter(c["status"] for c in self.cov)), "bytes read:", sum(c["bytes"] for c in self.cov if c["status"] != "unread"))
        for c in [c for c in self.cov if c["status"] not in ("ok", "empty")][:20]:
            print(f"  {c['status']}: {c['source']} ({c['why']})")
        by = collections.defaultdict(lambda: [0, set(), set()])
        for k, n in self.hits.items():
            b = by[k[2]]
            b[0] += n; b[1].add(k[0]); b[2].add(k[4] or k[3])
        for rule, (n, files, distinct) in sorted(by.items()):
            print(f"  {rule}: {n} matches, {len(files)} sources, at least {len(distinct)} distinct")


def printable(b):
    if b[:2] == b"\x1f\x8b":
        try:
            b = gzip.GzipFile(fileobj=io.BytesIO(b)).read(64 << 20)
        except Exception:
            return None
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return s if s and sum(c.isprintable() or c in "\r\n\t" for c in s) >= 0.95 * len(s) else None


ESC = re.compile(r"\\(?:u([0-9a-fA-F]{4})|(.))", re.S)
ESC_MAP = {"n": "\n", "r": "\r", "t": "\t", "b": " ", "f": " "}
B64 = re.compile(r"[A-Za-z0-9+/_-]{20,}={0,2}")
HEX = re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-fA-F]{2}){12,}(?![0-9A-Za-z])")


def unescape(text):
    return ESC.sub(lambda m: chr(int(m[1], 16)) if m[1] else ESC_MAP.get(m[2], m[2]), text)


def layers(text, name="", depth=0, done=None):
    """Yield the text, then each decoded form. A decoded form holds only the lines that changed, each with
    the line above it, because a header such as "Cookie:" often sits there and a rule needs both."""
    done = set() if done is None else done
    yield name, text
    if depth >= MAX_DEPTH:
        return
    lines = text.split("\n")
    for label, mark, decode in (("~unescaped", "\\", unescape), ("~url", "%", urllib.parse.unquote), ("~html", "&", html.unescape)):
        new = []
        above = ""
        for l in lines:
            d = decode(l) if mark in l else l
            if d != l and (h := hash((above, d))) not in done:
                done.add(h)
                new += [above, d]
            above = d
        if new:
            yield from layers("\n".join(new), name + label, depth + 1, done)
    found = []
    for m in B64.finditer(text):
        s = m[0].rstrip("=")
        try:
            d = printable(base64.b64decode(s.replace("-", "+").replace("_", "/") + "=" * (-len(s) % 4)))
        except (binascii.Error, ValueError):
            continue
        if d:
            found.append(d)
    if found:
        yield from layers("\n".join(found), name + "~base64", depth + 1, done)
    found = [d for m in HEX.finditer(text) if (d := printable(binascii.unhexlify(m[0])))]
    if found:
        yield from layers("\n".join(found), name + "~hex", depth + 1, done)


FIELD_WORD = ("secret", "passw", "passcode", "pwd", "token", "api", "private", "access", "credential", "encryption", "signing")


def find(rule, rx, text, low):
    """finditer, but for secret_field try only where one of its first words starts, which is much faster."""
    if rule != "secret_field" or len(low) != len(text) or rule not in NEEDS:
        yield from rx.finditer(text)
        return
    at = []
    for w in FIELD_WORD:
        i = low.find(w)
        while i >= 0:
            at.append(i)
            i = low.find(w, i + 1)
    end = 0
    for i in sorted(at):
        if i >= end and (m := rx.match(text, i)):
            end = m.end()
            yield m


def scan_text(text, source, rep, line=1):
    seen = set()
    for layer, t in layers(text):
        low = t.lower()
        for rule, rx in COMPILED.items():
            if rule in NEEDS and not any(n in low for n in NEEDS[rule]):
                continue
            pos, at = 0, line
            for m in find(rule, rx, t, low):
                if not layer:
                    at += t.count("\n", pos, m.start())
                    pos = m.start()
                k = (rule, m[1])
                if layer and k in seen:
                    continue  # the same value again, only decoded further
                seen.add(k)
                rep.hit(source, layer, rule, m[1], t, m.end(), at)


def scan_stream(f, source, rep):
    """Text in line-aligned chunks, so a value is never cut in half."""
    line = size = 0
    while lines := f.readlines(CHUNK):
        b = b"".join(lines)
        size += len(b)
        scan_text(b.decode("utf-8", "replace"), source, rep, line + 1)
        line += len(lines)
    rep.cover(source, "ok" if size else "empty", "", size)


def cell_text(v):
    return printable(v) or base64.b64encode(v).decode() if isinstance(v, bytes) else str(v)


def scan_parquet(f, source, rep):
    import pyarrow as pa, pyarrow.parquet as pq
    encode = json.JSONEncoder(ensure_ascii=False, default=cell_text).encode
    p = pq.ParquetFile(f)
    scan_text(json.dumps({k.decode("utf-8", "replace"): v.decode("utf-8", "replace") for k, v in (p.metadata.metadata or {}).items()}), source + "#metadata", rep)
    n, seen = 0, set()  # exports repeat the same cells, so scan each distinct cell once per file
    for batch in p.iter_batches(batch_size=20000):
        # default=str would print bytes as a Python literal, so decode them first
        for name, col in zip(batch.schema.names, batch.columns):
            if not re.search("string|binary", str(col.type)):
                continue  # numbers, dates and booleans cannot match a rule
            if not pa.types.is_nested(col.type):
                col = col.unique()
            cells = {encode({name: v}) for v in col.to_pylist() if v is not None} - seen
            seen |= cells
            scan_text("\n".join(cells), source + "#" + name, rep, n + 1)
            if len(seen) > 1_000_000:
                seen.clear()
        n += batch.num_rows
    rep.cover(source, "ok", f"{n} rows", f.seek(0, 2))


def scan_file(f, source, rep, depth=0):
    head = f.read(512)
    f.seek(0)
    if depth > MAX_DEPTH:
        return rep.cover(source, "unread", "archive nested too deep")
    try:
        if head[:4] == b"PAR1":
            return scan_parquet(f, source, rep)
        for magic, opener in ((b"\x1f\x8b", gzip.open), (b"BZh", bz2.open), (b"\xfd7zXZ", lzma.open)):
            if head.startswith(magic):
                with tempfile.SpooledTemporaryFile(64 << 20) as tmp, opener(f) as z:
                    while b := z.read(1 << 20):
                        tmp.write(b)
                        if tmp.tell() > MAX_MEMBER:
                            return rep.cover(source, "unread", "unpacks to more than 2 GB")
                    tmp.seek(0)
                    return scan_file(tmp, source + "!", rep, depth + 1)
        if head[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(f) as z:
                for i in z.infolist():
                    if i.is_dir():
                        continue
                    if i.flag_bits & 1 or i.file_size > MAX_MEMBER:
                        rep.cover(f"{source}!{i.filename}", "unread", "encrypted or over 2 GB")
                        continue
                    with z.open(i) as m, tempfile.SpooledTemporaryFile(64 << 20) as tmp:
                        while b := m.read(1 << 20):
                            tmp.write(b)
                        tmp.seek(0)
                        scan_file(tmp, f"{source}!{i.filename}", rep, depth + 1)
            return
        if head[257:262] == b"ustar":
            with tarfile.open(fileobj=f) as t:
                for i in t:
                    if i.isfile():
                        scan_file(t.extractfile(i), f"{source}!{i.name}", rep, depth + 1)
            return
        if b"\0" in head:
            data = f.read()
            enc = "utf-16" if head[:2] in (b"\xff\xfe", b"\xfe\xff") else None
            if enc:
                scan_text(data.decode(enc, "replace"), source, rep)
                return rep.cover(source, "ok", "utf-16", len(data))
            runs = b"\n".join(re.findall(rb"[\x20-\x7e]{6,}", data)).decode()
            scan_text(runs, source + "#strings", rep)
            return rep.cover(source, "partial", "binary: only readable strings scanned, review by hand", len(data))
        scan_stream(f, source, rep)
    except Exception as e:
        rep.cover(source, "error", type(e).__name__)


def scan_path(p, rules):
    if not COMPILED:
        load_rules(rules)
    rep = Report()
    if os.path.islink(p) or not os.path.isfile(p):
        rep.cover(p, "unread", "link or special file")
    else:
        try:
            with open(p, "rb") as f:
                rep.digest = hashlib.file_digest(f, "sha256").hexdigest()
                f.seek(0)
                scan_file(f, p, rep)
        except OSError as e:
            rep.cover(p, "error", type(e).__name__)
    return rep


def cmd_files(a):
    rep, paths = Report(), []
    for root in a.paths:
        todo = [root] if os.path.isfile(root) else []
        for d, dirs, names in os.walk(root):
            if ".git" in dirs:
                dirs.remove(".git")
                rep.cover(os.path.join(d, ".git"), "unread", "Git history: run gitleaks git and trufflehog git")
            todo += [os.path.join(d, n) for n in names]
        if not todo:
            rep.cover(root, "unread", "nothing found at this path")
        paths += sorted(todo)
    with concurrent.futures.ProcessPoolExecutor(a.jobs) as ex:
        for part in ex.map(scan_path, paths, [a.rules] * len(paths), chunksize=4):
            rep.add(part)
    rep.save(a.out)


# ---------- BigQuery ----------
def bq(a, sql, location, *flags):
    r = subprocess.run(["bq", "--quiet", f"--project_id={a.project}", f"--location={location}", "query", "--use_legacy_sql=false",
                        "--format=json", "--max_rows=1000000", *flags], input=sql, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(re.sub(r"\s+", " ", r.stdout + r.stderr)[:300])
    return json.loads(r.stdout or "[]") or []


def ident(name):
    return "`" + name.replace("`", "") + "`"


def table_sql(source, cols):
    """One row per column. Each value becomes {"column": value}, so a rule also sees the column name."""
    parts = []
    for name, dtype in cols:
        c = "src." + ident(name)
        lit = json.dumps(name)
        parts.append(f"struct({lit} as col, to_json_string(struct({c} as {ident(name)})) as v)")
        if re.fullmatch(r"STRING(\(\d+\))?", dtype):
            parts.append(f"struct({json.dumps(name + '~base64')} as col, safe_convert_bytes_to_string(safe.from_base64({c})) as v)")
        elif re.fullmatch(r"BYTES(\(\d+\))?", dtype):
            parts.append(f"struct({json.dumps(name + '~bytes')} as col, safe_convert_bytes_to_string({c}) as v)")
    out = ["c.col"]
    for rule, (rx, token) in RULES.items():
        lit = "r'''" + rx + "'''"
        out.append(f"countif(regexp_contains(c.v, {lit})) as {rule}__n")
        if token:
            h = f"substr(to_hex(sha256(regexp_extract(c.v, {lit}))), 1, 12)"
            out.append(f"approx_count_distinct({h}) as {rule}__d")
            out.append(f"array_agg(distinct {h} ignore nulls limit 5) as {rule}__h")
    # JSON writes a newline as \n, whose n would hide a token that starts right after it
    return ("select\n  " + "\n  , ".join(out) + f"\nfrom {source} as src\n"
            "  , unnest([\n      " + "\n      , ".join(parts) + "\n    ]) as raw\n"
            "  , unnest([struct(raw.col as col, regexp_replace(raw.v, r'\\\\[nrt]', ' ') as v)]) as c\n"
            "where raw.v is not null\ngroup by c.col")


def rows_of(out, name):
    path = os.path.join(out, name)
    return [json.loads(l) for l in open(path)] if os.path.exists(path) else []


def last_rows(out):
    """The latest coverage row per source, and the hits of its latest finished scan."""
    last, scan = {}, {}
    for r in rows_of(out, "coverage.jsonl"):
        last[r["source"]] = r
        if r["status"] == "ok":
            scan[r["source"]] = r.get("scan")
    return last, [h for h in rows_of(out, "hits.jsonl") if "scan" not in h or h["scan"] == scan.get(h["source"])]


def cmd_bq(a):
    if a.read_values and not (a.max_gb and a.max_total_gb):
        sys.exit("--read-values needs --max-gb (one table) and --max-total-gb (everything in --out). Run without --read-values first to see sizes.")
    os.makedirs(a.out, mode=0o700, exist_ok=True)
    os.chmod(a.out, 0o700)
    cov_path, hit_path = os.path.join(a.out, "coverage.jsonl"), os.path.join(a.out, "hits.jsonl")
    spend_path = os.path.join(a.out, "spend.jsonl")
    last, rules = last_rows(a.out)[0], sha(json.dumps(RULES, sort_keys=True))
    r = subprocess.run(["bq", "--quiet", "ls", f"--project_id={a.project}", "--format=json", "--max_results=100000", "--datasets"], capture_output=True, text=True)
    if r.returncode:
        sys.exit("cannot list datasets: " + re.sub(r"\s+", " ", r.stdout + r.stderr)[:300])
    ds = {d["datasetReference"]["datasetId"]: d["location"] for d in json.loads(r.stdout or "[]")}
    if a.dataset:
        missing = set(a.dataset) - set(ds)
        if missing:
            sys.exit("no such dataset: " + ", ".join(sorted(missing)))
        ds = {k: v for k, v in ds.items() if k in a.dataset}
    tables, skipped = [], []
    for loc in sorted(set(ds.values())):
        region = f"`{a.project}`.`region-{loc.lower()}`.INFORMATION_SCHEMA"
        rows = bq(a, f"""with sizes as (
  select table_schema, table_name, max(total_logical_bytes) as size
    , cast(max(storage_last_modified_time) as string) as modified
  from {region}.TABLE_STORAGE
  where not deleted
  group by 1, 2
), filters as (
  select distinct table_schema, table_name
  from {region}.TABLE_OPTIONS
  where option_name = 'require_partition_filter' and option_value = 'true'
), text_cols as (
  select table_schema, table_name, array_agg(struct(column_name, data_type) order by ordinal_position) as cols
  from {region}.COLUMNS
  where regexp_contains(data_type, r'STRING|BYTES|JSON')
  group by 1, 2
)
select t.table_schema
  , t.table_name
  , t.table_type
  , coalesce(s.size, -1) as size
  , s.modified
  , f.table_name is not null as needs_filter
  , c.cols
from {region}.TABLES as t
left join sizes as s on s.table_schema = t.table_schema and s.table_name = t.table_name
left join filters as f on f.table_schema = t.table_schema and f.table_name = t.table_name
left join text_cols as c on c.table_schema = t.table_schema and c.table_name = t.table_name""", loc)
        seen = {t["table_schema"] for t in rows}
        skipped += [(f"{a.project}.{d}", "unread", "no tables visible: empty dataset or no access") for d, l in ds.items() if l == loc and d not in seen]
        for t in rows:
            if t["table_schema"] not in ds or (a.table and t["table_name"] not in a.table):
                continue
            src = f"{a.project}.{t['table_schema']}.{t['table_name']}"
            cols = [(c["column_name"], c["data_type"]) for c in t["cols"] or []]
            if t["table_type"] in ("VIEW", "MATERIALIZED VIEW"):
                skipped.append((src, "unread", t["table_type"].lower() + ": scan its base tables; its SQL text is not scanned"))
            elif not cols:
                skipped.append((src, "ok", "no text columns"))
            elif t["needs_filter"] in (True, "true"):
                skipped.append((src, "unread", "requires a partition filter: scan by hand, one partition range at a time"))
            else:
                tables.append((src, loc, int(t["size"]), cols, t.get("modified")))
    print(f"{len(ds)} datasets in {sorted(set(ds.values()))}; {len(tables)} tables to read; {sum(s == 'unread' for _, s, _ in skipped)} cannot be read this way")
    print(f"upper bound: {sum(max(0, t[2]) for t in tables) / 1e9:,.1f} GB (all columns; text columns alone are less); size unknown for {sum(t[2] < 0 for t in tables)}")
    for t in sorted(tables, key=lambda t: -t[2])[:15]:
        print(f"  {max(0, t[2]) / 1e9:10,.1f} GB  {t[0]}")
    if not a.read_values:
        print("Nothing was read from any table. Add --read-values --max-gb N --max-total-gb N to scan.")
        return

    # Set bytes aside before each query and cap the query at that amount, so the total cannot be passed
    # even when queries run side by side, a run is killed, or the command is run again.
    left = a.max_total_gb * 1e9 - sum(r["bytes"] for r in rows_of(a.out, "spend.jsonl"))
    run_id, todo, late, fresh = secrets.token_hex(6), [], [], 0
    for t in sorted(tables, key=lambda t: (t[2] < 0, t[2])):
        old = last.get(t[0], {})
        if old.get("status") == "ok" and old.get("rules") == rules and t[4] and old.get("modified") == t[4]:
            fresh += 1
            continue
        cap = a.max_gb * 1e9 if t[2] < 0 else min(a.max_gb * 1e9, t[2] * 1.01 + 10485760)
        if cap > left:
            late.append(t)
        else:
            left -= cap
            todo.append((t, int(cap)))

    def one(job):
        t, cap = job
        with open(spend_path, "a") as f:
            f.write(json.dumps({"source": t[0], "bytes": cap}) + "\n")
        try:
            return t, bq(a, table_sql(ident(t[0]), t[3]), t[1], f"--maximum_bytes_billed={cap}"), None
        except Exception as e:
            return t, [], str(e)[:300]

    status = collections.Counter({"ok, unchanged since last scan": fresh})
    with open(cov_path, "a") as cov, open(hit_path, "a") as hits:
        def note(src, st, why, size=0, modified=None):
            cov.write(json.dumps({"source": src, "status": st, "why": why, "bytes": max(0, size), "rules": rules, "modified": modified, "scan": run_id}) + "\n")
            cov.flush()
            status[st] += 1
        for src, st, why in skipped:
            note(src, st, why)
        for t in late:
            note(t[0], "deferred", "total limit reached", t[2], t[4])
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
            for (src, _, size, cols, modified), rows, err in ex.map(one, todo):
                for row in rows:
                    for rule, (_, token) in RULES.items():
                        if int(row[rule + "__n"]):
                            hits.write(json.dumps(identity((src, row["col"]), rule, modified or run_id) | {
                                "source": src, "column": row["col"], "rule": rule, "count": int(row[rule + "__n"]),
                                "distinct_first": int(row[rule + "__d"]) if token else None,
                                "sha12_sample": row[rule + "__h"] if token else None, "scan": run_id}) + "\n")
                hits.flush()
                note(src, "error" if err else "ok", err or f"{len(cols)} text columns", size, modified)
    print("coverage:", dict(status), "- a table counts only when its status is ok")
    print(f"left of the total limit: {left / 1e9:,.1f} GB")


# ---------- end of run ----------
NEED = {
    "real": ("severity", "works", "readers", "comes_back", "action"),
    "possible": ("missing_fact", "who_can_answer"),
    "dummy": ("reason",),
}


def cmd_check(a):
    path = os.path.join(a.out, "findings.json")
    try:
        doc = json.load(open(path))
    except (OSError, ValueError) as e:
        sys.exit(f"cannot read {path}: {type(e).__name__}. See reference/findings.md for the format.")
    last, hits = last_rows(a.out)
    now, claimed, why = {h["key"]: h for h in hits}, {}, []
    scanned_by = doc.get("scanned_by")
    if not scanned_by:
        why.append("scanned_by is empty")
    if not last:
        why.append("coverage.jsonl is missing or empty")
    for f in doc.get("findings", []):
        fid, verdict = f.get("id") or "finding without id", f.get("verdict")
        if verdict not in NEED:
            why.append(f"{fid}: verdict must be real, possible or dummy")
            continue
        why += [f"{fid}: {verdict} needs {k}" for k in (*NEED[verdict], "type", "count", "hits") if f.get(k) in (None, "", {})]
        if verdict == "real" and f.get("severity") not in ("critical", "high", "medium", "low"):
            why.append(f"{fid}: severity must be critical, high, medium or low")
        if verdict == "real" and f.get("works") not in ("yes", "no", "unknown"):
            why.append(f"{fid}: works must be yes, no or unknown")
        if verdict != "real" and "severity" in f:
            why.append(f"{fid}: only a real finding has a severity")
        v = f.get("verifier_agent") or {}
        if not v.get("id") or v["id"] == scanned_by:
            why.append(f"{fid}: no separate verifier agent has checked it")
        elif (v.get("verdict"), v.get("count")) != (verdict, f.get("count")):
            why.append(f"{fid}: the verifier agent got {v.get('verdict')}, count {v.get('count')}; settle the difference")
        for key, version in (f.get("hits") or {}).items():
            if key in claimed:
                why.append(f"{fid}: hit {key} is also in {claimed[key]}")
            claimed[key] = fid
            if key not in now:
                why.append(f"{fid}: hit {key} is no longer found")
            elif now[key]["version"] != version:
                why.append(f"{fid}: reopened, the data or the rule changed at {now[key]['source']}")
    why += [f"no verdict for {h['rule']} at {h['source']} {h.get('column') or h.get('layer') or ''}".rstrip() for k, h in now.items() if k not in claimed]
    closed = doc.get("closed_gaps") or {}
    why += [f"{r['status']}: {r['source']} ({r['why']})" for r in last.values() if r["status"] not in ("ok", "empty")
            and not any(how and (fnmatch.fnmatch(r["source"], pat) or pat == r["why"]) for pat, how in closed.items())]
    final = doc.get("final_check") or {}
    if not final.get("by") or final["by"] == scanned_by:
        why.append("no separate agent has done the final coverage check")
    why += [f"final coverage check: {m}" for m in final.get("missing", [])]
    for p in [path, *(a.report or [])]:
        rep = Report()
        scan_text(open(p, encoding="utf-8").read(), p, rep)
        why += [f"{p}, line {rep.where[k][0]}: looks like a secret ({k[2]}); remove or reword it" for k in rep.hits if k[5] != "placeholder-like"]
    result = {"status": "incomplete" if why else "complete", "reasons": why}
    with open(os.path.join(a.out, "run.json"), "w") as f:
        json.dump(result, f, indent=1)
    print(result["status"], f"({len(why)} reasons)" if why else "")
    print("\n".join("  " + w for w in why[:40]))
    if len(why) > 40:
        print(f"  ... all of them are in {a.out}/run.json")
    sys.exit(bool(why))


# ---------- self-test ----------
def fakes():
    r = lambda n, al=string.ascii_letters + string.digits: "".join(secrets.choice(al) for _ in range(n))
    up, hx = string.ascii_uppercase + string.digits, "0123456789abcdef"
    enc = lambda s: base64.b64encode(s.encode()).decode()
    pem = "-----BEGIN PRIVATE KEY-----\n" + r(64) + "\n-----END PRIVATE KEY-----"
    sa = json.dumps({"type": "service_account", "private_key_id": r(40, hx), "private_key": pem})
    jwt = "eyJhbGciOiJIUzI1NiJ9." + base64.urlsafe_b64encode(json.dumps({"sub": r(8), "exp": 1700000000}).encode()).decode().rstrip("=") + "." + r(43)
    gh = lambda: "ghp_" + r(36)
    return {  # name: (rule that must fire, text)
        "pem": ("private_key", pem), "pem_base64": ("private_key_base64", enc(pem)),
        "service_account": ("gcp_service_account", sa),
        "service_account_in_string": ("gcp_service_account", json.dumps({"cred_json": json.dumps({"inner": sa})})),
        "aws": ("aws_key_id", "key AKIA" + r(16, up)), "google": ("google_api_key", "window.K='AIza" + r(35) + "'"),
        "google_oauth": ("google_oauth", "GOCSPX-" + r(28)), "github_env_dump": ("github_token", "PATH=/bin\nGITHUB_TOKEN=" + gh() + "\nTERM=x"),
        "github_after_newline": ("github_token", "commit body\n" + gh()), "github_base64": ("github_token", enc("use " + gh())),
        "github_in_json_string": ("github_token", json.dumps(json.dumps({"m": "a\n" + gh()}))),
        "gitlab": ("gitlab_token", "glpat-" + r(20)), "slack": ("slack_token", "xoxb-" + r(12, string.digits) + "-" + r(24)),
        "webhook": ("webhook_url", "https://hooks.slack.com/services/T" + r(8, up) + "/B" + r(8, up) + "/" + r(24)),
        "linear": ("linear_key", "lin_api_" + r(40)), "stripe": ("stripe_key", "sk_live_" + r(24)), "sendgrid": ("sendgrid_key", "SG." + r(22) + "." + r(43)),
        "ai": ("ai_provider_key", "sk-proj-" + r(48)), "npm": ("npm_or_hf_token", "npm_" + r(36)), "databricks": ("databricks_or_dbt_token", "dapi" + r(32, hx)),
        "notion": ("notion_token", "ntn_" + r(46)), "circleci": ("circleci_token", "CCIPAT_" + r(22) + "_" + r(40, hx)),
        "jwt": ("jwt", "embed?_token=" + jwt), "signed_url": ("signed_url", "https://b.s3.amazonaws.com/x?X-Amz-Date=20260101T000000Z&X-Amz-Signature=" + r(64, hx)),
        "url_password": ("url_password", "postgres://app:" + r(12) + "@db.example.com:5432/x"), "url_param": ("url_secret_param", "https://x.example.com/a?b=1&api_key=" + r(32)),
        "auth_header_yaml": ("auth_header", "Authorization:\n      - Bearer " + r(30)), "basic_auth": ("auth_header", "Authorization: Basic " + enc("user:" + r(12))),
        "cookie_yaml": ("cookie", "Set-Cookie:\n      - session=" + r(40) + "; path=/"), "second_cookie": ("set_cookie_item", "Set-Cookie:\n      - lang=en; path=/\n      - sid=" + r(32) + "; Path=/; HttpOnly"), "bcrypt": ("password_hash", "$2a$10$" + r(53)),
        "camel_field": ("secret_field", "{ secretKey: '" + r(8) + "' }"), "ruby_hash": ("secret_field", '{"api_key"=>"' + r(32) + '"}'),
        "short_password_field": ("secret_field", '{"db_password": "' + r(8) + '"}'),
        "encoded_header_value": ("auth_header", "Authorization:\n      - Bearer%20" + r(30)), "encoded_cookie": ("cookie", "Cookie:\n      - sid%3D" + r(30)),
        "english": ("password_in_text", "ok so the password is " + r(9)), "vietnamese": ("password_in_text", "mật khẩu là " + r(9)),
    }


CLEAN = ["task-force-planning-meeting-notes-for-everyone", "3f2a9c1d-1111-4222-8333-444455556666", "sha256:" + "ab" * 32, "op://Vault/Item/field", "monkey: banana-split", "2026-12-05T07:48:24Z"]


def cmd_self_test(a):
    F, bad = fakes(), []
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "in"), os.path.join(d, "out")
        os.makedirs(src)
        expect = {}
        def put(name, data, rule):
            open(os.path.join(src, name), "wb").write(data)
            expect[name] = rule
        for n, (rule, text) in F.items():
            put(n + ".txt", text.encode(), rule)
        gh = F["github_after_newline"][1]
        put("a.csv.gz", gzip.compress(("id,note\n1,\"" + gh + "\"\n").encode()), "github_token")
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            t = io.BytesIO()
            with tarfile.open(fileobj=t, mode="w:gz") as tz:
                i = tarfile.TarInfo("x/.env"); i.size = len(gh.encode()); tz.addfile(i, io.BytesIO(gh.encode()))
            z.writestr("inner.tgz", t.getvalue())
        put("nested.zip", b.getvalue(), "github_token")
        put("c.pyc", b"\0\1\2\0" + gh.split()[-1].encode() + b"\0\0", "github_token")
        put("hex.log", b"blob " + binascii.hexlify(b"client_secret=" + F["npm"][1].encode()), "npm_or_hf_token")
        put("url.log", ("next=" + urllib.parse.quote("https://x/?access_token=" + F["ai"][1], safe="")).encode(), "url_secret_param")
        put("gz_b64.json", json.dumps({"p": base64.b64encode(gzip.compress(gh.encode())).decode()}).encode(), "github_token")
        import pyarrow as pa, pyarrow.parquet as pq
        p = io.BytesIO()
        pq.write_table(pa.table({"raw": pa.array([gh.encode(), None]), "s": pa.array([{"api_token": F["linear"][1]}] * 2)}), p)
        put("t.parquet", p.getvalue(), "linear_key")
        open(os.path.join(src, "clean.txt"), "w").write("\n".join(CLEAN))
        with open(os.devnull, "w") as null:
            old, sys.stdout = sys.stdout, null
            try:
                cmd_files(argparse.Namespace(paths=[src], out=out, jobs=2, rules=a.rules))
            finally:
                sys.stdout = old
        got = collections.defaultdict(set)
        raw = open(os.path.join(out, "hits.jsonl")).read()
        for l in raw.splitlines():
            h = json.loads(l)
            got[os.path.relpath(h["source"], src).split("!")[0].split("#")[0]].add(h["rule"])
        bad += [f"files: missed {r} in {n}" for n, r in expect.items() if r not in got[n]]
        bad += [f"files: false alarm {r} in clean.txt" for r in got["clean.txt"]]
        if "github_token" not in got["t.parquet"]:
            bad.append("files: missed github_token in a Parquet BYTES column")
        if any(w in raw for _, t in F.values() for w in re.findall(r"[A-Za-z0-9]{16,}", t)):
            bad.append("files: a planted value appears in hits.jsonl")
    n = len(expect) + 1
    if a.bq_project:
        ns = argparse.Namespace(project=a.bq_project)
        lit = lambda s: json.dumps(s, ensure_ascii=False)
        cols, want = [], {}
        for name, (rule, text) in F.items():
            if name in ("encoded_header_value", "encoded_cookie"):
                continue  # SQL does not decode URL encoding inside text; reference/bigquery.md says so
            if name in ("github_base64",):
                want[name + "~base64"] = rule
            else:
                want[name] = rule
            cols.append((name, "STRING", lit(text)))
        cols += [("password", "STRING", lit("hunter2hunter2")), ("raw", "BYTES", f"cast({lit(gh)} as bytes)"), ("nested", "STRUCT<token STRING>", f"struct({lit(F['linear'][1])} as api_token)"), ("clean", "STRING", lit("\n".join(CLEAN)))]
        want |= {"password": "secret_field", "raw~bytes": "github_token", "nested": "linear_key"}
        src = "(select " + ", ".join(f"{v} as {ident(c)}" for c, _, v in cols) + ")"
        rows = {r["col"]: r for r in bq(ns, table_sql(src, [(c, t) for c, t, _ in cols]), a.location, "--maximum_bytes_billed=10485760")}
        bad += [f"bq: missed {r} in {c}" for c, r in want.items() if c not in rows or not int(rows[c][r + "__n"])]
        bad += [f"bq: false alarm {r} in clean" for r in RULES if int(rows["clean"][r + "__n"])]
        n += len(want)
    print("\n".join(bad) or f"PASS: all {n} planted secrets found" + ("" if a.bq_project else "; BigQuery not tested, add --bq-project P"))
    sys.exit(bool(bad))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    f = s.add_parser("files"); f.add_argument("paths", nargs="+"); f.add_argument("--out", required=True); f.add_argument("--jobs", type=int, default=2)
    b = s.add_parser("bq"); b.add_argument("--project", required=True); b.add_argument("--out", required=True)
    b.add_argument("--dataset", action="append"); b.add_argument("--table", action="append")
    b.add_argument("--read-values", action="store_true"); b.add_argument("--max-gb", type=float, help="most one table may read"); b.add_argument("--max-total-gb", type=float, help="most all runs into --out may read together"); b.add_argument("--jobs", type=int, default=4)
    t = s.add_parser("self-test"); t.add_argument("--bq-project", help="also run the BigQuery rules on a literal row; reads no table"); t.add_argument("--location", default="US")
    c = s.add_parser("check"); c.add_argument("--out", required=True); c.add_argument("--report", action="append", help="also check this report for leaked values")
    for x in (f, b, t, c):
        x.add_argument("--rules")
    a = p.parse_args()
    os.umask(0o077)
    load_rules(a.rules)
    {"files": cmd_files, "bq": cmd_bq, "check": cmd_check, "self-test": cmd_self_test}[a.cmd](a)


if __name__ == "__main__":
    main()
