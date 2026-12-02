#!/usr/bin/env python3
"""Load the whole whitelist into one fresh schema in a single transaction, then read it back.

Every object goes through the same statement sequence that the two proven representatives
used, so the batch cannot drift onto a second code path. The transaction is opened once and
committed once: a failure anywhere must leave no table behind, which is checked by the caller
rather than assumed.
"""
import json
import os
import subprocess
import sys

NT = "/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
SCHEMA = sys.argv[1] if len(sys.argv) > 1 else "r72b"
INJECT = os.environ.get("INJECT_FAIL_AT", "")   # suffix whose COPY is truncated to force a failure
LIMIT = int(os.environ.get("LIMIT", "0"))       # 0 = all objects

WL = json.load(open("/tmp/release-72-whitelist.json"))["objects"]
WL.sort(key=lambda o: o["table"])
if LIMIT:
    WL = WL[:LIMIT]


def sh(args, stdin=None):
    p = subprocess.run(args, input=stdin, capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def psql(sql, stop=True):
    args = ["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql", "-U", "postgres",
            "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-v",
            "ON_ERROR_STOP=%d" % (1 if stop else 0)]
    return sh(args, sql.encode())


# --- container-side staging of every payload, so \copy reads files rather than stdin ---
staged = []
for o in WL:
    suf = o["table"][-8:]
    w = os.path.join(NT, "work", "p72", suf)
    for name, dest in (("copy.tsv", "/tmp/b_%s.tsv" % suf),
                       ("ddl.sql", "/tmp/b_%s_ddl.sql" % suf),
                       ("post.sql", "/tmp/b_%s_post.sql" % suf)):
        rc, out, err = sh(["docker", "cp", os.path.join(w, name),
                           "xrg-iso-spatial-pg:%s" % dest])
        if rc != 0:
            print("STAGE_FAIL %s %s %s" % (suf, name, err[:200]))
            sys.exit(3)
    cols = open(os.path.join(w, "copy.sql")).read()
    cols = cols[cols.index("(") + 1:cols.index(")")]
    staged.append((o, suf, cols))

print("staged %d objects" % len(staged))

lines = ["SET search_path TO %s, public;" % SCHEMA, "BEGIN;"]
for o, suf, cols in staged:
    tbl = o["table"]
    lines.append("\\i /tmp/b_%s_ddl.sql" % suf)
    if suf == INJECT:
        # truncate the payload to its first row so the copy succeeds but the row count is wrong
        lines.append("COPY %s (%s) FROM PROGRAM 'head -1 /tmp/b_%s.tsv' WITH (FORMAT text, DELIMITER E'\\x1f')"
                     % (tbl, cols, suf))
    else:
        lines.append("\\copy %s (%s) FROM '/tmp/b_%s.tsv' WITH (FORMAT text, DELIMITER E'\\x1f')"
                     % (tbl, cols, suf))
    lines.append("\\i /tmp/b_%s_post.sql" % suf)
    lines.append("DO $$ BEGIN "
                 "IF (SELECT count(*) FROM %s) <> %d THEN "
                 "RAISE EXCEPTION 'ROWMISMATCH %s expected %d'; END IF; END $$;"
                 % (tbl, o["records"], suf, o["records"]))
lines.append("COMMIT;")
script = "\n".join(lines) + "\n"

open("/tmp/batch_%s.sql" % SCHEMA, "w").write(script)
print("script bytes %d, statements %d" % (len(script), len(lines)))

rc, out, err = psql(script)
print("psql rc=%d" % rc)
for l in (out + err).splitlines():
    if l.strip() and "NOTICE" not in l:
        print("  ", l[:200])
sys.exit(0 if rc == 0 else 4)
