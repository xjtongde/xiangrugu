import sys
sys.path.insert(0, "/app/datamgmt/src")
import os, pathlib, base64, json
from xiangrugu_datamgmt import cbdb_social_addr_loader as L
host = sys.argv[1]
pw = pathlib.Path("/data-var-bb/.pw").read_text().strip()
s = L.PsqlSession(["psql", "-h", host, "-p", "5432", "-U", "xrg_loader", "-d", "xiangrugu"],
                  env=dict(os.environ, PGPASSWORD=pw))
tbl = "cbdb__office_u5f_type_u5f_tree"
cols = [r for r in s.query_csv(
    "SELECT column_name FROM information_schema.columns WHERE table_schema='cbdb' "
    "AND table_name='%s' ORDER BY ordinal_position" % tbl).split("\n") if r]
expr = "json_build_array(%s)" % ", ".join('"%s"' % c for c in cols)
# ONE json document for the whole table, base64'd inside PG: no commas, no quotes, no
# per-row framing, so psql --csv has nothing to quote and soft-wrap repair is enough.
sql = ("SELECT encode(convert_to((retval), 'UTF8'), 'base64') FROM ("
       "SELECT json_agg(%s)::text AS retval FROM \"cbdb\".\"%s\") t" % (expr, tbl))
out = s.query_csv(sql)
print("head=%r tail=%r nlines=%d total=%d" % (out[:20], out[-20:], len(out.split("\n")), len(out)))
stream = "".join(x.strip() for x in out.split("\n"))
dec = base64.b64decode(stream).decode("utf-8")
arr = json.loads(dec)
print("DECODED_ROWS=%d" % len(arr))
print("FIRST=%r" % (arr[0],))
s.close()
