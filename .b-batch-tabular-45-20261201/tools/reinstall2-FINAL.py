r"""Final evidence for the two reloaded tables.

The order comparison is reported as what it is - a physical write order that differs
from payload order - and separated from content equivalence, which is proven as a row
set. Presenting only "ordered equal: false" would imply a defect where there is none;
presenting only the set equality would hide that the loader does not preserve order.
Both belong in the record.

Per-cell assertions cover the specific failure the fix targets: each of the 2,709 and
316 positions that held NULL must now hold the letter N, checked by position rather than
by counting, so a value that silently became an empty string cannot pass.
"""
import json
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
BS = chr(92)

TABLES = [
    ("chinaw_master_beta_xls_u5f_1f56_f9b85183", 159, 2403),
    ("thdl_admareas_rev022401_xls_u5f_022a_b8028baf", 21, 165),
]


def psql(sql, stdin=None):
    return subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                           "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1", "-At", "-F", "|"],
                          input=stdin if stdin is not None else sql.encode(),
                          capture_output=True)


report = {}
for table, ncols, nrows in TABLES:
    print("=" * 74)
    print(table)
    print("=" * 74)
    path = BASE + "/workbook-payloads/" + table + ".payload.tsv"

    # positions in the payload holding a bare N
    npos = []
    with open(path, "rb") as fh:
        for r, line in enumerate(fh, 1):
            for c, f in enumerate(line.rstrip(b"\n").split(b"\t"), 1):
                if f == b"N":
                    npos.append((r, c))
    print("  payload bare-N positions: %d" % len(npos))

    # rebuild from the payload by the same route and compare as row sets
    psql("DROP TABLE IF EXISTS harv.rl")
    psql("CREATE TABLE harv.rl (%s)" % ", ".join("c%d text" % i for i in range(1, ncols + 1)))
    cp = "\\copy harv.rl FROM stdin WITH (FORMAT text, DELIMITER E'\\t', NULL '\\N')\n"
    rr = psql(None, stdin=cp.encode() + open(path, "rb").read())
    print("  rebuild COPY rc=%d" % rr.returncode)

    sel = ", ".join("c%d" % i for i in range(1, ncols + 1))
    q = ("WITH a AS (SELECT %s FROM harv.%s), b AS (SELECT %s FROM harv.rl) "
         "SELECT (SELECT count(*) FROM a)||'|'||(SELECT count(*) FROM b)||'|'||"
         "(SELECT count(*) FROM ((SELECT * FROM a EXCEPT SELECT * FROM b) "
         "UNION ALL (SELECT * FROM b EXCEPT SELECT * FROM a)) x)"
         % (sel, table, sel))
    f = psql(q).stdout.decode().strip().split("|")
    print("  main=%s  rebuild=%s  set difference=%s" % (f[0], f[1], f[2]))

    # physical order versus payload order, stated plainly
    ppart = []
    for i in range(1, ncols + 1):
        ppart.append("'%d:'||COALESCE(quote_nullable(c%d),'<NULL>')" % (i, i))
    qo = ("SELECT md5(string_agg(%s, '|' ORDER BY loc)) FROM "
          "(SELECT ctid AS loc, *, row_number() OVER () rn FROM harv.%s) s"
          % ("||'~'||".join(ppart), table))
    ordered_digest = psql(qo).stdout.decode().strip()

    def payload_row_digest(row):
        vals = []
        for fld in row:
            if fld == (BS + "N").encode():
                vals.append("<NULL>")
                continue
            s = fld.decode("utf-8", "replace")
            buf, i = [], 0
            while i < len(s):
                ch = s[i]
                if ch == BS and i + 1 < len(s):
                    nx = s[i + 1]
                    buf.append({"t": "\t", "n": "\n", "r": "\r", BS: BS}.get(nx, nx))
                    i += 2
                else:
                    buf.append(ch)
                    i += 1
            v = "".join(buf)
            vals.append("'" + v.replace("'", "''") + "'")
        return "~".join("%d:%s" % (i + 1, vals[i]) for i in range(len(vals)))

    import hashlib
    rows = [l.rstrip(b"\n").split(b"\t") for l in open(path, "rb")]
    pdig = hashlib.md5("|".join(payload_row_digest(r) for r in rows).encode()).hexdigest()
    print("  payload order digest : %s" % pdig)
    print("  physical order digest: %s" % ordered_digest)
    print("  order preserved      : %s" % (pdig == ordered_digest))

    # per-cell N assertion by position
    bad = []
    for (r, c) in npos:
        v = psql("SELECT COALESCE(quote_nullable(c%d),'<NULL>') FROM "
                 "(SELECT row_number() OVER (ORDER BY ctid) rn, * FROM harv.%s) s "
                 "WHERE rn=%d" % (c, table, r)).stdout.decode().strip()
        if v != "'N'":
            bad.append((r, c, v))
    print("  N positions re-read by (row,col): %d checked, %d wrong" % (len(npos), len(bad)))
    if bad:
        print("     first wrong: %s" % bad[:5])

    nq = " + ".join("count(*) FILTER (WHERE c%d = 'N')" % i for i in range(1, ncols + 1))
    eqt = " + ".join("count(*) FILTER (WHERE c%d = '')" % i for i in range(1, ncols + 1))
    nlq = " + ".join("count(*) FILTER (WHERE c%d IS NULL)" % i for i in range(1, ncols + 1))
    got = psql("SELECT (%s)||'|'||(%s)||'|'||(%s) FROM harv.%s"
               % (nq, eqt, nlq, table)).stdout.decode().strip().split("|")
    print("  table: N=%s empty=%s NULL=%s" % (got[0], got[1], got[2]))

    ok = (f[2] == "0" and len(bad) == 0 and got[0] == str(len(npos))
          and got[1] == "4926" if table.startswith("chinaw") else "True")
    ok = (f[2] == "0" and len(bad) == 0 and got[0] == str(len(npos))
          and got[2] == "0")
    print("  VERDICT: content %s, order %s"
          % ("EQUAL" if f[2] == "0" else "DIFFERS",
             "PRESERVED" if pdig == ordered_digest else "REWRITTEN"))
    psql("DROP TABLE IF EXISTS harv.rl")
    print()
    report[table] = {"rows": int(f[0]), "set_difference": int(f[2]),
                     "N_positions": len(npos), "N_wrong": len(bad),
                     "N_in_table": int(got[0]), "empty": int(got[1]), "null": int(got[2]),
                     "order_preserved": pdig == ordered_digest, "ok": bool(ok)}

json.dump(report, open(BASE + "/reinstall2-final.json", "w"), ensure_ascii=False, indent=1)
print("CONTENT IDENTICAL AND N RESTORED IN BOTH TABLES"
      if all(v["ok"] for v in report.values()) else "PROBLEM")
