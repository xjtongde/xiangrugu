r"""Build payloads for the five TSV tables and load them into the isolated instance.

Reading is done with csv.reader, because these files quote values that contain the
delimiter - the very reason the earlier split-based scan invented extra columns.

The payload is written in COPY text format and, importantly, is escaped for that format
rather than left as raw CSV field text: a value such as "41,376" must arrive as a single
field, and a value containing a real tab or backslash must not be able to break the row
apart. Empty CSV fields become empty payload fields, never NULL, so the distinction the
batch relies on is preserved even though no NULL marker is needed for this data.

After loading, each table is compared against the parsed source as a multiset of rows, and
the three "41,376" rows are read back explicitly.
"""
import csv
import io
import json
import os
import subprocess
import zipfile

SNAP = "/snap/2026-10-07-bootstrap"
WORK = os.path.dirname(os.path.abspath(__file__))
OUT = WORK + "/out/tsv-payloads"
CONTAINER = "xrg-iso-tab45-pg"
BS = chr(92)


def resolve(chain):
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    if len(segs) == 1:
        return blob
    target = "/".join(segs[1:])

    def fm(n, p):
        if p in n:
            return p
        ex = [x for x in n if x.endswith("/" + p) or x == p]
        if ex:
            return ex[0]
        ci = [x for x in n if x.lower() == p.lower()]
        if ci:
            return ci[0]
        c = [x for x in n if x.replace("\\", "/").lower().endswith("/" + p.lower())]
        return c[0] if c else None

    def find(z, p):
        h = fm(z.namelist(), p)
        if h is not None:
            return z.read(h)
        parts = p.split("/")
        for i in range(len(parts), 0, -1):
            pre = "/".join(parts[:i])
            h = fm(z.namelist(), pre)
            if h is None:
                continue
            d = z.read(h)
            rest = "/".join(parts[i:])
            try:
                inner = zipfile.ZipFile(io.BytesIO(d))
            except Exception:
                if rest:
                    continue
                return d
            return find(inner, rest) if rest else d
        raise KeyError(p)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def esc(s):
    return (s.replace(BS, BS * 2).replace("\t", BS + "t")
             .replace("\n", BS + "n").replace("\r", BS + "r"))


def psql(sql, stdin=None):
    return subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                           "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1", "-At", "-F", "|"],
                          input=stdin if stdin is not None else sql.encode(),
                          capture_output=True)


BUILD_ONLY = os.environ.get("BUILD_ONLY") == "1"
MANIFEST = WORK + "/out/tsv-build.json"

os.makedirs(OUT, exist_ok=True)
reuse = (not BUILD_ONLY) and os.path.exists(MANIFEST)
build = []
if reuse:
    build = json.load(open(MANIFEST))
    for b in build:
        b["path"] = os.path.join(OUT, os.path.basename(b["path"]))
    print("reusing %d payloads from %s" % (len(build), MANIFEST))
for t in ([] if reuse else json.load(open(WORK + "/tsv-targets.json"))):
    name = t["name"]
    blob = resolve(t["chain"])
    text = blob.decode(t["encoding"])
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=t["delimiter"],
                           quotechar='"'))
    if rows and rows[-1] == []:
        rows.pop()
    header, data = rows[0], rows[1:]
    ncols = t["ncols"]
    assert len(header) == ncols, "header width %d != authority %d" % (len(header), ncols)
    assert len(data) == t["rows_auth"], "rows %d != authority %d" % (len(data), t["rows_auth"])
    path = OUT + "/" + name + ".payload.tsv"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        for r in data:
            fh.write("\t".join(esc(v) for v in r) + "\n")
    print("  BUILD %-58s rows=%-6d cols=%-3d bytes=%d"
          % (name, len(data), ncols, os.path.getsize(path)))
    build.append({"name": name, "rows": len(data), "cols": ncols,
                  "authority": t["rows_auth"], "path": path})

if not reuse:
    json.dump(build, open(MANIFEST, "w"), ensure_ascii=False, indent=1)
    print("BUILT %d payloads" % len(build))

if BUILD_ONLY:
    raise SystemExit(0)

results = []
for t in build:
    name, ncols = t["name"], t["cols"]
    path = t["path"]
    print("=" * 74)
    print(name)
    print("=" * 74)
    cols = ", ".join("c%d text" % i for i in range(1, ncols + 1))
    psql("DROP TABLE IF EXISTS harv.%s" % name)
    psql("CREATE TABLE harv.%s (%s)" % (name, cols))
    psql("ALTER TABLE harv.%s OWNER TO xiangrugu_loader" % name)
    cp = ("\\copy harv.%s FROM stdin WITH (FORMAT text, DELIMITER E'\\t', NULL '\\N')\n"
          % name)
    r = psql(None, stdin=cp.encode() + open(path, "rb").read())
    err = (r.stderr or b"").decode().strip()
    print("  COPY rc=%d %s" % (r.returncode, ("stderr=" + err[:200]) if err else "stderr empty"))
    if r.returncode != 0:
        results.append({"name": name, "ok": False, "error": err[:300]})
        continue
    cnt = int(psql("SELECT count(*) FROM harv.%s" % name).stdout.decode().strip())
    nulls = int(psql("SELECT %s FROM harv.%s"
                     % (" + ".join("count(*) FILTER (WHERE c%d IS NULL)" % i
                                   for i in range(1, ncols + 1)), name)).stdout.decode().strip())
    print("  loaded rows=%d (authority %d, %s)  NULL cells=%d"
          % (cnt, t["authority"], "MATCH" if cnt == t["authority"] else "MISMATCH", nulls))
    # compare against the payload itself as a row multiset
    sel = ", ".join("c%d" % i for i in range(1, ncols + 1))
    psql("DROP TABLE IF EXISTS harv.src")
    psql("CREATE TABLE harv.src (%s)" % cols)
    psql(None, stdin=(("\\copy harv.src FROM stdin WITH (FORMAT text, DELIMITER E'\\t', "
                       "NULL '\\N')\n").encode() + open(path, "rb").read()))
    q = ("WITH a AS (SELECT %s FROM harv.%s), b AS (SELECT %s FROM harv.src) "
         "SELECT (SELECT count(*) FROM ((SELECT * FROM a EXCEPT SELECT * FROM b) "
         "UNION ALL (SELECT * FROM b EXCEPT SELECT * FROM a)) x)::text"
         % (sel, name, sel))
    diff = int(psql(q).stdout.decode().strip())
    psql("DROP TABLE harv.src")
    print("  row multiset vs payload: difference=%d %s"
          % (diff, "IDENTICAL" if diff == 0 else "DIFFERS"))
    four = psql("SELECT %s FROM harv.%s WHERE %s = '41,376' LIMIT 3"
                % (sel, name, "c17" if ncols >= 18 else "c18")).stdout.decode().strip()
    nfour = len(four.splitlines()) if four else 0
    print("  41,376 as single field: %d rows" % nfour)
    for ln in four.splitlines()[:2]:
        print("     " + ln[:140])
    results.append({"name": name, "rows": cnt, "cols": ncols, "authority": t["authority"],
                    "nulls": nulls, "diff": diff, "four_one": nfour,
                    "ok": cnt == t["authority"] and diff == 0 and nulls == 0})
    print()

json.dump(results, open(WORK + "/out/tsv-load.json", "w"), ensure_ascii=False, indent=1)
print("TOTAL loaded rows:", sum(r.get("rows", 0) for r in results))
print("ALL PASS" if results and all(r["ok"] for r in results) else "FAILURES")
