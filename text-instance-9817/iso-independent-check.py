"""READ-ONLY independent check of the loaded table in the throw-away stand-in.
Verifies row/column count, column order, and NULL vs empty-string distinction.
Only text-typed columns are asked about the empty string: comparing a bigint column
to '' is a type error, not evidence."""
import os
import pathlib
import sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt import cbdb_social_addr_loader as L

host = sys.argv[1]
pw = pathlib.Path("/data-var-ti/.pw").read_text().strip()
s = L.PsqlSession(["psql", "-h", host, "-p", "5432", "-U", "xrg_loader", "-d", "xiangrugu"],
                  env=dict(os.environ, PGPASSWORD=pw))
rel = '"cbdb"."cbdb__text_u5f_instance_u5f_data"'
print("REGCLASS=%s" % s.query_csv(
    "SELECT coalesce(to_regclass('cbdb.cbdb__text_u5f_instance_u5f_data')::text,'ABSENT')").strip())
print("ROWS=%s" % s.query_csv("SELECT count(*) FROM %s" % rel).strip())
typed = [(r.split("\t")[0], r.split("\t")[1]) for r in s.query_csv(
    "SELECT column_name || E'\\t' || data_type FROM information_schema.columns "
    "WHERE table_schema='cbdb' AND table_name='cbdb__text_u5f_instance_u5f_data' "
    "ORDER BY ordinal_position").split("\n") if r]
cols = [c for c, _t in typed]
print("NCOLS=%d" % len(cols))
print("COL_ORDER=%s" % ",".join(cols))
print("TYPES=%s" % ",".join("%s:%s" % (c, t) for c, t in typed))
nulls = 0
for c, _t in typed:
    nulls += int(s.query_csv('SELECT count(*) FROM %s WHERE "%s" IS NULL' % (rel, c)).strip())
empt = 0
for c, t in typed:
    if t == "text":
        empt += int(s.query_csv("SELECT count(*) FROM %s WHERE \"%s\" = ''" % (rel, c)).strip())
print("TOTAL_NULLS=%d" % nulls)
print("TOTAL_EMPTY_STRINGS(text_cols_only)=%d" % empt)
print("TEXT_COLUMNS=%d" % len([1 for _c, t in typed if t == "text"]))
s.close()
