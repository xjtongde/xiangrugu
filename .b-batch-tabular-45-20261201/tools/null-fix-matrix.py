r"""Find a COPY NULL marker that keeps both of the properties the batch needs.

Two properties have to hold at once, and the previous setting achieved neither cleanly:

  1. An empty field must load as the empty string, not NULL. The batch relies on this:
     blank spreadsheet cells are records with empty values, not missing data, and
     20,467 fields in the current payloads are empty.
  2. A field whose text is exactly N must stay the string 'N'. Source data really
     contains single-letter N values.

The obvious marker E'\N' fails (2) because in an escape-string literal \N is not a
recognised escape and collapses to bare N, so COPY takes every 'N' field for NULL.

This walks candidate markers against a matrix of values and reports which marker
satisfies both, so the choice is measured rather than assumed.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BS = chr(92)

CASES = ["N", "n", "Nx", "xN", "", " ", BS + "N", "NULL", "."]


def esc(s):
    return s.replace(BS, BS * 2)


def probe(marker_sql, optname):
    t = "public.fx"
    subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-c", "DROP TABLE IF EXISTS " + t],
                   capture_output=True)
    # one row per case plus an explicit NULL row, with the row's own label so nothing
    # can be attributed to the wrong case
    subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-c", "CREATE TABLE " + t + " (tag text, v text)"],
                   capture_output=True)
    rows = []
    for i, raw in enumerate(CASES):
        rows.append("c%d\t%s" % (i, esc(raw)))
    rows.append("nul\t" + BS + "N")
    payload = ("\n".join(rows) + "\n").encode()

    cp = "\\copy " + t + " FROM stdin WITH (FORMAT text, DELIMITER E'\\t'" + marker_sql + ")\n"
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1"],
                       input=cp.encode() + payload, capture_output=True)

    out = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres", "-d", "xiangrugu",
         "-At", "-F", "|", "-c",
         "SELECT tag||'|'||CASE WHEN v IS NULL THEN '<NULL>' ELSE quote_literal(v) END "
         "FROM " + t + " ORDER BY length(tag), tag"],
        capture_output=True, text=True)
    res = {}
    for line in out.stdout.strip().splitlines():
        if "|" in line:
            k, v = line.split("|", 1)
            res[k] = v

    ok_N = res.get("c0") == "'N'"
    ok_empty = res.get("c4") == "''"
    ok_bsN = res.get("c6") == "E'\\\\N'"
    ok_null = res.get("nul") == "<NULL>"
    return r.returncode, (r.stderr or b"").decode().strip()[:80], res, ok_N, ok_empty, ok_bsN, ok_null


CANDIDATES = [
    (", NULL E'\\N'", "NULL E'\\N'  (current)"),
    (", NULL '\\N'", "NULL '\\N'    (no E prefix)"),
    (", NULL '\\N', ESCAPE ''", "NULL '\\N', ESCAPE ''"),
    (", NULL ''", "NULL ''        (empty = NULL)"),
    ("", "no NULL option"),
]

print("Columns: N kept as 'N' | empty kept as '' | literal \\N intact | real NULL as NULL\n")
for marker, name in CANDIDATES:
    rc, err, res, ok_n, ok_e, ok_bs, ok_null = probe(marker, name)
    verdict = "VIABLE" if (ok_n and ok_e and ok_bs and ok_null and rc == 0) else "rejected"
    print("%-26s rc=%d  N=%-5s empty=%-5s bsN=%-5s null=%-5s  %s"
          % (name, rc, ok_n, ok_e, ok_bs, ok_null, verdict))
    if err:
        print("      stderr: " + err)
    if verdict == "VIABLE":
        print("      detail: " + ", ".join("%s=%s" % (k, v) for k, v in sorted(res.items())))
    print()
