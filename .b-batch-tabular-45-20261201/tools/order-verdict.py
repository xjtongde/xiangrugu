r"""Decide whether the order difference matters, and prove content equivalence directly.

Two facts are already established: the table holds exactly the payload's rows (multiset
equal, 2403 distinct of 2403 on both sides) and the physical sequence diverges at
position 177. What is still worth nailing down is the cause, because "COPY reordered
rows" and "the table was rewritten" imply different things for the other 21 tables.

The decisive test here is a full-text row-set comparison done entirely inside the
database: load the payload into a scratch table by the same route and compare the two as
sets. If they are equal row sets, the load is correct and only the write order is
incidental - PostgreSQL never promised COPY preserves order for an unordered SELECT.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
T = "chinaw_master_beta_xls_u5f_1f56_f9b85183"
NC = 159


def psql(sql, stdin=None):
    return subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                           "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1", "-At", "-F", "|"],
                          input=stdin if stdin is not None else sql.encode(),
                          capture_output=True)


# rebuild the same payload into a fresh table by the same COPY route
psql("DROP TABLE IF EXISTS harv.reload_check")
cols = ", ".join("c%d text" % i for i in range(1, NC + 1))
psql("CREATE TABLE harv.reload_check (%s)" % cols)
cp = ("\\copy harv.reload_check FROM stdin WITH (FORMAT text, DELIMITER E'\\t', NULL '\\N')\n")
r = psql(None, stdin=cp.encode() + open(BASE + "/workbook-payloads/" + T + ".payload.tsv", "rb").read())
print("scratch COPY rc=%d stderr=%s" % (r.returncode, (r.stderr or b"").decode().strip()[:200]))

sel = "SELECT %s FROM %%s" % ", ".join("c%d" % i for i in range(1, NC + 1))
Q_MAIN = sel % "harv." + T
Q_CHK = sel % "harv.reload_check"

q = ("WITH a AS (%s), b AS (%s) "
     "SELECT (SELECT count(*) FROM a)||'|'||(SELECT count(*) FROM b)||'|'||"
     "(SELECT count(*) FROM ((SELECT * FROM a EXCEPT SELECT * FROM b) "
     " UNION ALL (SELECT * FROM b EXCEPT SELECT * FROM a)) x)" % (Q_MAIN, Q_CHK))
o = psql(q)
f = o.stdout.decode().strip().split("|")
print("\n  main rows=%s  scratch rows=%s  set-difference rows=%s" % (f[0], f[1], f[2]))

# physical order of the freshly loaded scratch table vs its own insertion
q2 = ("SELECT (SELECT count(*) FROM (SELECT c1 FROM (SELECT ctid loc, c1 FROM harv.reload_check) s "
      "ORDER BY s.loc) t)::text")
print("  scratch physical rows: %s" % psql(q2).stdout.decode().strip())

# is the ORIGINAL table's content still identical after the scratch load?
q3 = ("SELECT (SELECT count(*) FROM (SELECT * FROM harv.reload_check EXCEPT SELECT * FROM harv.%s) x)::text "
      "||'|'||(SELECT count(*) FROM (SELECT * FROM harv.%s EXCEPT SELECT * FROM harv.reload_check) y)::text"
      % (T, T))
print("  scratch-minus-main | main-minus-scratch : %s" % psql(q3).stdout.decode().strip())

psql("DROP TABLE harv.reload_check")
print("\n  scratch table dropped")
