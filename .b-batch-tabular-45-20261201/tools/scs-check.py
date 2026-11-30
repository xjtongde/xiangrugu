r"""Confirm the NULL marker behaves as the fix assumes, on this server's settings.

NULL '\N' only works if the server parses a plain '\N' as the two literal characters
backslash and N. Under standard_conforming_strings=off a backslash inside a normal
string literal is an escape character, so '\N' would collapse to bare N again and the
fix would silently reproduce the very bug it is meant to repair. This records the
setting and the actual stored byte length of both spellings, on every server the batch
could touch, rather than trusting the default.
"""
import subprocess

TARGETS = [("xrg-iso-tab45-pg", "isolated"), ("pg32b", "production read-only")]

Q = ("SELECT current_setting('standard_conforming_strings'), "
     "length('\\N'), encode(convert_to('\\N','UTF8'),'hex'), "
     "length(E'\\N'), encode(convert_to(E'\\N','UTF8'),'hex')")

print("%-22s %-10s %-6s %-12s %-8s %s"
      % ("server", "kind", "scs", "plain '\\N'", "E'\\N'", "plain bytes / escaped bytes"))
for container, kind in TARGETS:
    r = subprocess.run(["docker", "exec", "-i", container, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", Q],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("%-22s %-10s ERROR %s" % (container, kind, r.stderr.strip()[:80]))
        continue
    f = r.stdout.strip().split("|")
    print("%-22s %-10s %-6s %-12s %-8s %s / %s"
          % (container, kind, f[0], f[1] + " chars", f[3] + " chars", f[2], f[4]))

print()
print("A plain '\\N' must be 2 characters (hex 5c4e) for the fix to work;")
print("E'\\N' being 1 character (hex 4e) is what makes the current marker wrong.")
