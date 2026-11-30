r"""Freeze the release contract, taking table names and column names from the authority.

Two keyspaces exist and they are not interchangeable: object-mapping.json names objects by
candidate_table_name derived from the source layout, while the batch used its own table
names built from source and content digests. Joining on name finds nothing, so the join is
done on the source chain, which both sides record.

Column names come from fields[].target_name. If any table cannot be matched, that is
reported as a failure rather than filled with invented names - a wrong column name is
worse than a missing one, because it looks authoritative.
"""
import hashlib
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = BASE + "/_in"

mapping = json.load(open(IN + "/object-mapping.json"))
by_chain = {}
for o in mapping["proposed_objects"]:
    chain = o.get("source_file_or_chain")
    names = [f.get("target_name") for f in (o.get("fields") or [])]
    if chain:
        by_chain.setdefault(chain, names if names and all(names) else None)

final = json.load(open(BASE + "/final-31.json"))["final"]
tsv_load = None  # not needed: chains come from tsv-targets.json below

# the five TSVs are absent from final-31; take their chains from the scan targets
tsv_targets = json.load(open(BASE + "/tools/tsv-targets.json"))

entries = []
for x in final:
    entries.append({"table": x["name"], "chain": x["chain"], "carrier": x["carrier"],
                    "rows": x["rows"], "ncols": x["cols"]})
for t in tsv_targets:
    if not any(e["table"] == t["name"] for e in entries):
        entries.append({"table": t["name"], "chain": t["chain"], "carrier": "tsv",
                        "rows": t["rows_auth"], "ncols": t["ncols"]})

tables = []
unmatched = []
for e in entries:
    cols = by_chain.get(e["chain"])
    if cols is None:
        unmatched.append(e["table"])
    tables.append({
        "table": e["table"], "source_chain": e["chain"], "carrier": e["carrier"],
        "rows": e["rows"], "ncols": e["ncols"],
        "columns": cols,
        "column_count_from_authority": len(cols) if cols else 0,
    })

len_ok = [t for t in tables if t["columns"] and len(t["columns"]) == t["ncols"]]
contract = {
    "batch": "tabular-45-20261201",
    "release_tables": len(tables),
    "total_rows": sum(t["rows"] for t in tables),
    "production_baseline": {
        "harv_tables": 129, "harv_rows": 383019, "chgis_rows": 3507,
        "cbdb_tables": 78, "public_tables": 2, "harv_oid_range": "490097..492960",
    },
    "tables": tables,
}
digest = hashlib.sha256(json.dumps(contract, ensure_ascii=False, sort_keys=True,
                                   separators=(",", ":")).encode()).hexdigest()
contract["contract_sha256"] = digest
json.dump(contract, open(IN + "/release-contract.json", "w"), ensure_ascii=False, indent=1)

print("release tables : %d" % len(tables))
print("total rows     : %d" % contract["total_rows"])
print("contract sha256: %s" % digest)
print()
print("tables with authority column names whose count matches ncols: %d of %d"
      % (len(len_ok), len(tables)))
print("tables with NO authority columns: %d" % len(unmatched))
for u in unmatched:
    print("   " + u)
by = {}
for t in tables:
    by[t["carrier"]] = by.get(t["carrier"], 0) + 1
print("by carrier: %s" % by)
