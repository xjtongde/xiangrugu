r"""What exactly changes about row order around the first divergence?

The multiset of rows matches exactly, so no value was lost or altered; only the
physical sequence differs, and only after row 176. That pattern - identical prefix,
then divergence - is consistent with PostgreSQL returning rows in a different order once
the table has grown past a page boundary following a rewrite, rather than with the
payload being read out of order.

Paging is checked because it decides whether the earlier all-22 load was ever verified
in physical order at all: if the very first load also reordered rows past a page
boundary, then "row_match" in the original result was computed against something other
than physical position, and that needs stating.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"

Q = """
SELECT c.relname,
       pg_relation_size(c.oid) AS bytes,
       c.relpages,
       c.reltuples::bigint,
       (SELECT count(*) FROM harv.%s) AS n
FROM pg_class c JOIN pg_namespace ns ON ns.oid=c.relnamespace
WHERE ns.nspname='harv' AND c.relname='%s'
"""

for t in ["chinaw_master_beta_xls_u5f_1f56_f9b85183",
          "thdl_admareas_rev022401_xls_u5f_022a_b8028baf"]:
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", Q % (t, t)],
                       capture_output=True, text=True)
    print("  %-48s %s" % (t[:48], o.stdout.strip()))

print()
print("--- rows 174..180 by ctid: is physical order intact but fetch order different? ---")
q2 = ("SELECT ctid, c1 FROM harv.chinaw_master_beta_xls_u5f_1f56_f9b85183 "
      "WHERE ctid BETWEEN '(0,173)'::tid AND '(0,180)'::tid ORDER BY ctid")
o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-F", "|", "-c", q2],
                   capture_output=True, text=True)
print(o.stdout.strip()[:800] if o.returncode == 0 else o.stderr.strip()[:300])

print()
print("--- same rows ordered by ctid vs unordered: count differs? ---")
q3 = ("SELECT (SELECT count(*) FROM (SELECT ctid FROM harv.chinaw_master_beta_xls_u5f_1f56_f9b85183) a)::text "
      "||' total'")
o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-c", q3], capture_output=True, text=True)
print(o.stdout.strip())

print()
print("--- where does the ctid page change? ---")
q4 = ("SELECT split_part(ctid::text,',',1) AS page, count(*) "
      "FROM harv.chinaw_master_beta_xls_u5f_1f56_f9b85183 GROUP BY 1 ORDER BY 1::int")
o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-F", "|", "-c", q4],
                   capture_output=True, text=True)
print(o.stdout.strip()[:600])
