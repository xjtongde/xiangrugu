r"""How far does each round-trip failure move the value?

4256 cells render to text that does not parse back to the source float. The question that
decides whether that matters is magnitude: a difference at the last bit is float noise,
while a difference large enough to change a stored decimal is the value being altered.

%.15g was chosen to respect Excel's 15-digit display precision. That is a display
convention, not a property of the underlying value, so it necessarily rounds 17-digit
floats. Measuring the relative error shows whether the rounding stays inside the noise the
source float already carries or replaces the value with a different number.
"""
import json
import math
import os
import subprocess

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/_in"
D = json.load(open(BASE + "/numfmt-scan.json"))
off = [o for o in D["offenders"] if o[3] == "ROUNDTRIP"]
print("round-trip offenders captured: %d (scan stored up to 500)" % len(off))

buckets = {"exact": 0, "rel<=1e-15": 0, "rel<=1e-12": 0, "rel<=1e-9": 0, "rel>1e-9": 0}
worst = []
for name, r, c, kind, raw, text in off:
    try:
        back = float(text)
    except Exception:
        continue
    if back == raw:
        buckets["exact"] += 1
        continue
    rel = abs(back - raw) / abs(raw) if raw else abs(back - raw)
    if rel <= 1e-15:
        buckets["rel<=1e-15"] += 1
    elif rel <= 1e-12:
        buckets["rel<=1e-12"] += 1
    elif rel <= 1e-9:
        buckets["rel<=1e-9"] += 1
    else:
        buckets["rel>1e-9"] += 1
    worst.append((rel, name, r, c, raw, text))

print("\nrelative error distribution (first 500 offenders):")
for k, v in buckets.items():
    print("  %-12s %d" % (k, v))

worst.sort(reverse=True)
print("\nlargest relative errors:")
for rel, name, r, c, raw, text in worst[:8]:
    print("  %-42s r%-4d c%-4d raw=%-22r text=%-20r rel=%.2e"
          % (name[:42], r, c, raw, text, rel))

print("\n--- the same check with repr (shortest exact round-trip) ---")
print("Python's repr produces the shortest text that parses back to the same float.")
print("For the values above:")
for rel, name, r, c, raw, text in worst[:5]:
    print("  raw=%-22r  %%.15g=%-20r  repr=%-22r  repr_roundtrip=%s"
          % (raw, text, repr(raw), float(repr(raw)) == raw))
