r"""Build the {"objects": {...}} contract the release entry expects, without inventing names.

The 27-table contract already carries column names verified against the authority's
target_name, so it is the source for them here rather than being recomputed. Recomputing
would create a second opinion about the same fact, and the two would drift.

Two things this adds beyond a reshape. Payload digests are computed from the files that
will actually be loaded, so the entry's per-file sha gate checks the real artefact. And a
notes block records the header anomaly and the literal-N count for the affected table,
because a reader of the contract would otherwise have no way to know the latitude column
holds longitudes, or that 3025 fields contain a bare N chosen deliberately.
"""
import hashlib
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = BASE + "/_in"
ART = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out/release-art"

src = json.load(open(IN + "/release-contract-27.json"))

objects = {}
missing = []
for t in src["tables"]:
    name = t["table"]
    pf = os.path.join(ART, name + ".payload.tsv")
    if not os.path.exists(pf):
        missing.append(name)
        continue
    blob = open(pf, "rb").read()
    nlines = blob.count(b"\n")
    widths = set(len(line.split(b"\t")) for line in blob.split(b"\n") if line)

    cols = t["columns"]
    if cols is None or len(cols) != t["ncols"]:
        raise SystemExit("column names missing or wrong length for %s" % name)

    objects[name] = {
        "payload_sha256": hashlib.sha256(blob).hexdigest(),
        "payload_bytes": len(blob),
        "payload_lines": nlines,
        "rows": t["rows"],
        "ncols": t["ncols"],
        "columns": cols,
        "carrier": t["carrier"],
        "source_chain": t["source_chain"],
        "source_sheet": t.get("source_sheet"),
        "payload_path": pf,
    }

if missing:
    raise SystemExit("missing payloads: %s" % missing)

if len(objects) != 27:
    raise SystemExit("expected 27 objects, got %d" % len(objects))

# structural cross-check before the digests go into a contract
bad = []
for name, o in objects.items():
    if o["payload_lines"] != o["rows"]:
        bad.append((name, "lines %d != rows %d" % (o["payload_lines"], o["rows"])))
    if len(o["columns"]) != o["ncols"]:
        bad.append((name, "columns %d != ncols %d" % (len(o["columns"]), o["ncols"])))
if bad:
    raise SystemExit("structural mismatch: %s" % bad)

notes = {
    "chinaw_master_beta_xls_u5f_1f56_f9b85183": {
        "header_anomaly": (
            "w71 (header 'Lat.  of capital cities') holds values 75.86-140.41, which fall "
            "in the longitude range for China; w72 (header 'Long. of capital cities') holds "
            "18.38-52.06, the latitude range. Header and values are transposed in the source. "
            "The already-loaded csv carrier chinaw_master_beta_csv_u5f_60ca_35f67948 has the "
            "same transposition, so this predates the batch. Loaded as found: not swapped, "
            "not renamed. See the batch release doc, pending item 1."),
        "n_literal_N_fields": 3025,
        "literal_N_note": (
            "3025 fields whose text is exactly 'N'. They are loaded as the string 'N', not "
            "as NULL. The COPY default NULL marker is the two-character \\N, so a bare N is "
            "data. See pending item 2."),
        "zhang_columns": ["w177", "w179", "w181", "w183", "w185", "w197", "w199"],
        "metre_columns": ["w178", "w180", "w182", "w184", "w186", "w198", "w200"],
        "float_rendering": (
            "Non-integer floats are rendered with repr, the shortest text that parses back "
            "to the identical float. An earlier build used %.15g and lost precision on 4256 "
            "cells; those cells now round trip exactly."),
    }
}

contract = {
    "batch": "tabular-45-20261201",
    "release_tables": len(objects),
    "total_rows": sum(o["rows"] for o in objects.values()),
    "objects": objects,
    "notes": notes,
}
blob = json.dumps(contract, ensure_ascii=False, sort_keys=True,
                  separators=(",", ":")).encode()
digest = hashlib.sha256(blob).hexdigest()
contract["contract_sha256"] = digest

out = IN + "/contract-tabular-27.json"
open(out, "w").write(json.dumps(contract, ensure_ascii=False, indent=1))

print("objects        : %d" % len(objects))
print("total rows     : %d" % contract["total_rows"])
print("contract sha256: %s" % digest)
print()
print("structural checks: lines==rows and len(columns)==ncols for all 27: OK")
print()
print("largest payloads:")
for name, o in sorted(objects.items(), key=lambda x: -x[1]["payload_bytes"])[:5]:
    print("  %-52s %10d bytes  %6d rows  %3d cols"
          % (name[:52], o["payload_bytes"], o["rows"], o["ncols"]))
