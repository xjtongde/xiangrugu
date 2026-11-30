r"""Exact boundary of what COPY's NULL option matches.

The first probe showed a field containing the single character N becoming NULL under
NULL E'\N'. That is surprising: the marker is a two-character sequence. This walks a
matrix of literal field contents and reports, for each, whether COPY stored NULL or a
string, so the rule is measured rather than guessed.

Each case is loaded in its own table with one row, so row-to-row alignment cannot
explain the result.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BS = chr(92)
TAB = chr(9)


def esc(s):
    return s.replace(BS, BS * 2).replace(TAB, BS + "t")


CASES = [
    ("bare_N", "N"),
    ("bare_n", "n"),
    ("bare_N_then_x", "Nx"),
    ("x_then_N", "xN"),
    ("backslash_N", BS + "N"),
    ("backslash_n", BS + "n"),
    ("two_backslash_N", BS + BS + "N"),
    ("dot", "."),
    ("empty", ""),
    ("space", " "),
    ("NULL_word", "NULL"),
]


def one(label, rendered, nullopt):
    t = "public.m_" + label
    subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-c", "DROP TABLE IF EXISTS " + t],
                   capture_output=True)
    subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-c", "CREATE TABLE " + t + " (v text)"],
                   capture_output=True)
    cp = "\\copy " + t + " FROM stdin WITH (FORMAT text" + nullopt + ")\n"
    payload = rendered + chr(10)
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1"],
                       input=(cp.encode() + payload.encode()), capture_output=True)
    if r.returncode != 0:
        return "rc=%d %s" % (r.returncode, (r.stderr or b"").decode().strip()[:60])
    out = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres", "-d", "xiangrugu",
         "-At", "-F", "|", "-c",
         "SELECT CASE WHEN v IS NULL THEN 'NULL' ELSE 'str:'||quote_literal(v) END FROM " + t],
        capture_output=True, text=True)
    return out.stdout.strip()


print("Payload for each case is written literally below, then loaded into a one-column")
print("table. 'rendered' is what the builders' esc() produces for that raw value.\n")
for nullopt, optname in [(", NULL E'\\N'", "NULL E'\\N'"),
                         (", NULL ''", "NULL ''"),
                         ("", "(no NULL option)")]:
    print("=" * 78)
    print("COPY option: %s" % optname)
    print("=" * 78)
    print("  %-18s %-14s %-14s %s" % ("case", "raw", "bytes sent", "stored"))
    for label, raw in CASES:
        rendered = esc(raw)
        stored = one(label, rendered, nullopt)
        print("  %-18s %-14r %-14r %s" % (label, raw, rendered, stored))
    print()
