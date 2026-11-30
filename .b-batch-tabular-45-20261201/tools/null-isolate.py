r"""Isolate why a single-letter N came back as NULL.

The combined probe showed literal_N stored as NULL while real_NULL stored 'N', which
looks like an off-by-one shift. Two explanations are possible and they have different
consequences: either COPY is reinterpreting the value, or the rows are being zipped
against the wrong labels. This loads each case in its own table with no NULL marker in
the payload at all, so nothing can shift, and prints the stored bytes.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BS = chr(92)
TAB = chr(9)


def esc(s):
    return s.replace(BS, BS * 2).replace(TAB, BS + "t").replace(chr(10), BS + "n")


def run(label, payload, nullopt):
    t = "public.one_" + label
    subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-c", "DROP TABLE IF EXISTS " + t],
                   capture_output=True)
    subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-c", "CREATE TABLE " + t + " (tag text, v text)"],
                   capture_output=True)
    cp = "\\copy " + t + " FROM stdin WITH (FORMAT text, DELIMITER E'\\t'" + nullopt + ")\n"
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-v", "ON_ERROR_STOP=1"],
                       input=cp.encode() + payload.encode(), capture_output=True)
    out = subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres", "-d", "xiangrugu",
         "-At", "-F", "|", "-c",
         "SELECT (v IS NULL)::text, coalesce(quote_nullable(v),'<NULL>'), "
         "coalesce(length(v),-1)::text, encode(convert_to(coalesce(v,'<NULL>'),'UTF8'),'hex') "
         "FROM " + t + " ORDER BY tag LIMIT 1"],
        capture_output=True, text=True)
    return r.returncode, (r.stderr or b"").decode().strip()[:150], out.stdout.strip()


print("Each case loaded alone, one row, so nothing can shift.\n")
print("%-34s %-6s %-9s %-12s %-4s %s" % ("case", "rc", "is_null", "value", "len", "hex"))
print("-" * 90)
for label, value, nullopt in [
    ("N_with_null_opt", "N", ", NULL E'\\N'"),
    ("N_without_null_opt", "N", ""),
    ("backslash_N_with_null_opt", BS + "N", ", NULL E'\\N'"),
    ("backslash_N_without_null_opt", BS + "N", ""),
    ("empty_with_null_opt", "", ", NULL E'\\N'"),
    ("empty_without_null_opt", "", ""),
]:
    payload = "row" + TAB + esc(value) + chr(10)
    rc, err, out = run(label, payload, nullopt)
    f = (out.split("|") + ["", "", "", ""])[:4]
    print("%-34s %-6d %-9s %-12s %-4s %s"
          % (label, rc, f[0], f[1], f[2], f[3]))
    if err:
        print("     stderr: " + err)

print("\nNote: table has ONE column but the payload has two fields - that is\n"
      "deliberate, see below.")
