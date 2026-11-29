"""Post-load readback for ADDR_CODES: rows/cols/pk, per-double bit-level diff, full digest."""
import base64, hashlib, json, os, pathlib, struct, sys
sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt import cbdb_social_addr_loader as L
from xiangrugu_datamgmt.unordered_values import (UnorderedSchema, UnorderedColumn,
    UnorderedLimits, header_bytes, trailer_bytes, encode_unordered_row)

URI = sys.argv[1]
D = pathlib.Path("/data/var/b-batch/addr-codes-30157")
pw = pathlib.Path("/secrets/xrg_loader_password").read_text().strip()
e = json.loads((D/"contract-addr-codes.json").read_text())["tables"]["ADDR_CODES"]
cols = e["columns"]; names = [c["target_column"] for c in cols]
dcols = [i for i, c in enumerate(cols) if c["pg_type"] == "double precision"]
rel = '"cbdb"."cbdb__addr_u5f_codes"'
s = L.PsqlSession(["psql", "-X", "-q", "-tA", "--csv", "-v", "ON_ERROR_STOP=1",
                   "-h", "pg32b", "-p", "5433", "-U", "xrg_loader", "-d", "xiangrugu"],
                  env=dict(os.environ, PGPASSWORD=pw))
order = ", ".join('"%s"' % c for c in e["primary_key"]["columns_in_order"])

n = int(s.query_csv("SELECT count(*) FROM %s" % rel).strip())
ncols = int(s.query_csv("SELECT count(*) FROM information_schema.columns WHERE "
                        "table_schema='cbdb' AND table_name='cbdb__addr_u5f_codes'").strip())
pk = [x for x in s.query_csv(
    "SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid=i.indrelid "
    "AND a.attnum=ANY(i.indkey) WHERE i.indisprimary AND i.indrelid=%s ORDER BY "
    "array_position(i.indkey, a.attnum)" % "'cbdb.cbdb__addr_u5f_codes'::regclass").split("\n") if x]

# full digest: build rows with doubles taken as raw float8send bits
jexpr = "json_build_array(%s)" % ", ".join('"%s"' % c for c in names)
jb = "".join(x.strip() for x in s.query_csv(
    "SELECT encode(convert_to(j::text,'UTF8'),'base64') FROM (SELECT json_agg(%s ORDER BY %s) AS j FROM %s) t"
    % (jexpr, order, rel)).split("\n") if x.strip())
if jb.startswith('"') and jb.endswith('"'): jb = jb[1:-1]
jrows = json.loads(base64.b64decode(jb).decode())

dvals = {}
for i in dcols:
    q = ("SELECT coalesce(encode(float8send(\"%s\"),'hex'),'-') FROM %s ORDER BY %s"
         % (names[i], rel, order))
    per = [ln for ln in s.query_csv(q).split("\n") if ln != ""]
    assert len(per) == n, (len(per), n)
    dvals[i] = [None if x == "-" else struct.unpack(">d", bytes.fromhex(x))[0] for x in per]

rows = []
for r in range(n):
    row = []
    for i in range(len(names)):
        row.append(dvals[i][r] if i in dvals else jrows[r][i])
    rows.append(tuple(row))

sch = UnorderedSchema(source_object_id=e["source_object_id"], columns=tuple(
    UnorderedColumn(source_ordinal=i, column_key=c["column_identity"], pg_type=c["pg_type"],
                    allow_null_value=c["nullable"]) for i, c in enumerate(cols)))
lim = UnorderedLimits(); h = hashlib.sha256(); h.update(header_bytes(sch))
for f in sorted(encode_unordered_row(sch, tuple(x), limits=lim) for x in rows): h.update(f)
h.update(trailer_bytes(len(rows)))
dig = h.hexdigest()

# per-double bit-level diff against the ARCHIVED payload (f: hex is the exact reference)
raw = (D/"ADDR_CODES.payload.tsv").read_bytes().decode().split("\n")
exp_rows = []
for ln in raw:
    if not ln: continue
    c = ln.split("\t")
    exp_rows.append(c)
diffs = 0; first = None
for r in range(n):
    for i in dcols:
        cell = exp_rows[r][i]
        want = None if cell == "\\N" else float.fromhex(cell[2:])
        got = dvals[i][r]
        if (want is None) != (got is None):
            diffs += 1
            if first is None: first = {"row_index": r, "pk": exp_rows[r][0],
                                       "column": names[i], "expect": repr(want), "actual": repr(got)}
        elif want is not None and struct.pack(">d", want) != struct.pack(">d", got):
            diffs += 1
            if first is None:
                first = {"row_index": r, "pk": exp_rows[r][0], "column": names[i],
                         "expect": want.hex(), "actual": got.hex()}

EXP = "dfa619a7c3ca6cb04763abfe0867a538dba6474cd88244bdfcbcffddc9d8027b"
print("ROWS=%d" % n)
print("COLS=%d" % ncols)
print("PK=%s" % ",".join(pk))
print("DOUBLE_COLUMNS=%s" % ",".join(names[i] for i in dcols))
print("DOUBLE_CELLS=%d" % (n * len(dcols)))
print("DOUBLE_BIT_DIFFS=%d" % diffs)
print("FIRST_DIFF=%s" % json.dumps(first, ensure_ascii=False))
print("DIGEST_DB=%s" % dig)
print("DIGEST_EXPECTED=%s" % EXP)
print("DIGEST_MATCH=%s" % (dig == EXP))
ok = (n == 30157 and ncols == 16 and pk == e["primary_key"]["columns_in_order"]
      and diffs == 0 and dig == EXP)
print("VERDICT=%s" % ("PASS" if ok else "FAIL"))
s.close()
sys.exit(0 if ok else 1)
