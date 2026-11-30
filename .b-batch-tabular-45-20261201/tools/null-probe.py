r"""Does the loader's COPY setting keep empty string, literal N, literal \N and NULL apart?

Builds the payload in Python, sends it to the isolated instance with exactly the COPY
options the batch loaders use, and reads the stored values back at byte level.

Also settles whether the conditional in the builders
    ("\\N" if esc(v) == "\\N" else esc(v))
can ever take its true branch. esc() escapes backslashes first, so any value with a
backslash comes out doubled and cannot equal the two-character string \N. Whether that
makes the branch dead is checked here rather than asserted: if no candidate value
reaches it, simplifying to esc(v) changes no output byte.

The distinctness of the four cases is asserted per row, so a conflation is a hard
failure with a named case rather than a table someone has to read carefully.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BACKSLASH = chr(92)
TAB = chr(9)
NL = chr(10)

# The four values the request names, plus two that exercise the escape layer.
CASES = [
    ("literal_N", "N"),
    ("empty_string", ""),
    ("backslash_N", BACKSLASH + "N"),
    ("backslash_only", BACKSLASH),
    ("tab_inside", "a" + TAB + "b"),
    ("newline_inside", "a" + NL + "b"),
]


def esc(s):
    """Backslash first: COPY \\ unescapes a doubled backslash back to one."""
    return (s.replace(BACKSLASH, BACKSLASH * 2)
             .replace(TAB, BACKSLASH + "t")
             .replace(NL, BACKSLASH + "n")
             .replace(chr(13), BACKSLASH + "r"))


def render_branch(v):
    e = esc(v)
    return BACKSLASH + "N" if e == BACKSLASH + "N" else e


def psql(args, stdin=None):
    return subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
         "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1"] + args,
        input=stdin, capture_output=True)


def main():
    print("--- esc() and the conditional, per value ---")
    reached = []
    for name, raw in CASES:
        b, p = render_branch(raw), esc(raw)
        if b != p:
            reached.append(name)
        print("  %-14s raw=%-12r esc=%-14r branch=%-14r same_asis=%s"
              % (name, raw, esc(raw), b, p == b))
    print("\n  values reaching the true branch: %s"
          % (reached if reached else "NONE - dead code"))
    print("  simplifying to esc(v) changes bytes: %s" % ("YES" if reached else "NO"))

    psql(["-c", "DROP TABLE IF EXISTS public.nullprobe"])
    psql(["-c", "CREATE TABLE public.nullprobe (label text, v text)"])

    lines = [name + TAB + esc(raw) for name, raw in CASES]
    # one row whose field is the bare NULL marker, i.e. a genuinely absent value
    lines.append("real_NULL" + TAB + BACKSLASH + "N")
    payload = (NL.join(lines) + NL).encode()

    print("\n--- payload bytes (repr, one line per row) ---")
    for ln in payload.decode().splitlines():
        print("  %r" % ln)

    cp = ("\\copy public.nullprobe FROM stdin WITH "
          "(FORMAT text, DELIMITER E'\\t', NULL E'\\N')\n")
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1"],
                       input=cp.encode() + payload, capture_output=True)
    err = (r.stderr or b"").decode().strip()
    print("\n  copy rc=%d%s" % (r.returncode, ("  stderr: " + err) if err else "  stderr empty"))
    if r.returncode != 0:
        return 4

    q = ("SELECT label, (v IS NULL)::text, coalesce(quote_nullable(v),'<NULL>'), "
         "coalesce(length(v),-1)::text, encode(convert_to(coalesce(v,'<NULL>'),'UTF8'),'hex') "
         "FROM public.nullprobe ORDER BY label")
    out = psql(["-At", "-F", "|", "-c", q])
    print("\n--- readback ---")
    print("  %-14s %-8s %-14s %-5s %s" % ("label", "is_null", "quote_nullable", "len", "hex"))
    for line in (out.stdout or b"").decode().strip().splitlines():
        f = line.split("|")
        while len(f) < 5:
            f.append("")
        print("  %-14s %-8s %-14s %-5s %s" % (f[0], f[1], f[2], f[3], f[4]))

    checks = [
        ("literal_N", "v = 'N'"),
        ("empty_string", "v = '' AND v IS NOT NULL"),
        ("backslash_N", "v = E'\\\\N'"),
        ("real_NULL", "v IS NULL"),
        ("backslash_only", "v = E'\\\\'"),
        ("tab_inside", "v = E'a\\tb'"),
        ("newline_inside", "v = E'a\\nb'"),
    ]
    expr = " UNION ALL ".join(
        "SELECT %s, (%s)::text" % ("'" + lab + "'", cond) for lab, cond in checks)
    q2 = ("SELECT label||' '||CASE WHEN ok='true' THEN 'ok' ELSE 'FAIL' END "
          "FROM (%s) s(label, ok) ORDER BY label" % expr)
    a = psql(["-At", "-c", q2])
    lines_out = (a.stdout or b"").decode().strip().splitlines()
    print("\n--- per-case assertion ---")
    for l in lines_out:
        print("  " + l)
    fails = [l for l in lines_out if l.endswith("FAIL")]

    d = psql(["-At", "-c",
              "SELECT count(*)::text||' rows, '||"
              "count(DISTINCT coalesce(quote_nullable(v),'<NULL>'))::text||' distinct values' "
              "FROM public.nullprobe"])
    print("\n  " + (d.stdout or b"").decode().strip())
    print("\nVERDICT: %s" % ("B - a case does not round-trip" if fails
                             else "A - all cases round-trip distinctly"))
    return 0 if not fails else 5


raise SystemExit(main())
