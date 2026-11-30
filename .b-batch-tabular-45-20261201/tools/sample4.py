r"""The four-value sample, loaded with the fixed COPY marker.

Loads literal N, empty string, a genuine NULL and a literal backslash-N through the
exact COPY options iso-load.py now uses, and reports each stored value three ways so
the four are shown to be pairwise distinguishable rather than merely "not obviously
wrong". A genuine NULL is represented the only way a payload can express one: an
unescaped \N field.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BS = chr(92)
TAB = chr(9)


def esc(s):
    return s.replace(BS, BS * 2).replace(TAB, BS + "t").replace(chr(10), BS + "n")


CASES = [
    ("1_literal_N", "N"),
    ("2_empty_string", ""),
    ("3_real_NULL", None),
    ("4_backslash_N", BS + "N"),
]

subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                "-d", "xiangrugu", "-c", "DROP TABLE IF EXISTS public.sample4"],
               capture_output=True)
subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                "-d", "xiangrugu", "-c", "CREATE TABLE public.sample4 (tag text, v text)"],
               capture_output=True)

lines = []
for tag, raw in CASES:
    field = (BS + "N") if raw is None else esc(raw)
    lines.append(tag + TAB + field)
payload = ("\n".join(lines) + "\n").encode()

print("--- payload (repr per row) ---")
for ln in payload.decode().splitlines():
    print("  %r" % ln)

cp = ("\\copy public.sample4 FROM stdin WITH (FORMAT text, DELIMITER E'\\t', NULL '\\N')\n")
r = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1"],
                   input=cp.encode() + payload, capture_output=True)
err = (r.stderr or b"").decode().strip()
print("\nCOPY rc=%d  stderr=%s" % (r.returncode, err if err else "(empty)"))

Q = ("SELECT tag, (v IS NULL)::text, coalesce(quote_nullable(v),'<NULL>'), "
     "coalesce(length(v),-1)::text, encode(convert_to(coalesce(v,'<NULL>'),'UTF8'),'hex') "
     "FROM public.sample4 ORDER BY tag")
o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-F", "|", "-c", Q],
                   capture_output=True, text=True)
print("\n--- readback ---")
print("  %-16s %-8s %-14s %-5s %s" % ("case", "is_null", "quote_nullable", "len", "hex"))
for line in o.stdout.strip().splitlines():
    f = (line.split("|") + ["", "", "", "", ""])[:5]
    print("  %-16s %-8s %-14s %-5s %s" % (f[0], f[1], f[2], f[3], f[4]))

D = ("SELECT count(*)::text||' rows, '||"
     "count(DISTINCT coalesce(quote_nullable(v),'<NULL>'))::text||' distinct' "
     "FROM public.sample4")
d = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-c", D], capture_output=True, text=True)
print("\n  " + d.stdout.strip())

CHK = ("SELECT tag FROM public.sample4 WHERE "
       "(tag='1_literal_N'    AND v='N')                              OR "
       "(tag='2_empty_string' AND v=''  AND v IS NOT NULL)            OR "
       "(tag='3_real_NULL'    AND v IS NULL)                          OR "
       "(tag='4_backslash_N'  AND v=E'\\\\N')")
c = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-c", CHK], capture_output=True, text=True)
passed = [x for x in c.stdout.strip().splitlines() if x]
print("\n--- each of the four asserted individually ---")
for tag, _ in CASES:
    print("  %-16s %s" % (tag, "ok" if tag in passed else "FAIL"))
print("\nVERDICT: %s" % ("ALL FOUR DISTINCT AND CORRECT" if len(passed) == 4 else "FAILURE"))
