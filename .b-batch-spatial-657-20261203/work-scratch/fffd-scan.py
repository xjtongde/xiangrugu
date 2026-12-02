#!/usr/bin/env python3
"""Scan every loaded table for the replacement character, which marks a lossy decode.

A table is not damaged because a decoder failed; it is damaged because the failure was turned
into a character that looks like data. Counting per table turns the question from "did any
decode fail" into "which tables cannot be trusted".
"""
import json
import subprocess

SC = "r72b"
WL = json.load(open("/tmp/release-72-whitelist.json"))["objects"]
WL.sort(key=lambda o: o["table"])


def psql(sql):
    p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-F", "\x1f",
                        "-v", "ON_ERROR_STOP=1"], input=sql.encode(), capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode()[:300])
    return p.stdout.decode()


def text_cols(q):
    out = psql("SELECT string_agg(attname, ',') FROM pg_attribute WHERE attrelid='%s'::regclass "
               "AND attnum>0 AND NOT attisdropped AND atttypid IN "
               "(SELECT oid FROM pg_type WHERE typname='text');" % q).strip()
    return [c for c in out.split(",") if c]


rows = []
for o in WL:
    suf = o["table"][-8:]
    q = "%s.\"%s\"" % (SC, o["table"])
    cols = text_cols(q)
    if not cols:
        rows.append({"suffix": suf, "table": o["table"], "rows": 0, "bad_rows": 0, "text_cols": 0})
        continue
    cond = " OR ".join('"%s" LIKE \'%%\' || chr(65533) || \'%%\'' % c for c in cols)
    out = psql("SELECT count(*)::text || '|' || count(*) FILTER (WHERE %s)::text FROM %s;"
               % (cond, q)).strip().split("|")
    rows.append({"suffix": suf, "table": o["table"], "rows": int(out[0]),
                 "bad_rows": int(out[1]), "text_cols": len(cols)})

bad = [r for r in rows if r["bad_rows"] > 0]
print("扫描 %d 张表，文本列已逐个检查" % len(rows))
print("含 U+FFFD 的表: %d 张   受影响记录合计: %d" % (len(bad), sum(r["bad_rows"] for r in bad)))
print()
if bad:
    print("%-10s %-8s %-10s %-6s" % ("对象", "总行数", "含FFFD行", "文本列"))
    for r in bad:
        print("%-10s %-8d %-10d %-6d" % (r["suffix"], r["rows"], r["bad_rows"], r["text_cols"]))
json.dump(rows, open("/tmp/fffd-scan.json", "w"), ensure_ascii=False, indent=1)
print("\n结论: %s" % ("存在有损装载，需重做" if bad else "72 张表均不含 U+FFFD"))
