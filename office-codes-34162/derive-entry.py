"""Derive the OFFICE_CODES formal entry from the eight-table mother template.

Mother: .batch8-8474-20261129/load-batch8-8474-formal.py
        sha256 2395d8519283de83f0f1ea4d30bc853d27c54ef429669fcae9d03ecb563f1b18
        committed in a8d31a5742c9b154c233dc4b0b8d1a3193efd65a

Only the ART_DIR / CONTRACT / CONTRACT_SHA / ALLOWED / ORDER / ADJUDICATED block is
replaced. Everything from `class Refused(` onward is the mother's logic byte for byte --
including the instance marker, the role, the fixed host/port/dbname, the --preflight-only
path, the single-table single-transaction body and the 34162-row pre-commit check.

Deliberately NOT derived from addr-codes-30157/load-addr-codes-formal.py: that version
carries the f:/float.hex() -> repr() COPY conversion needed by ADDR_CODES' two double
precision columns. OFFICE_CODES has none, so importing that machinery would add dead code
and a second thing to verify.

Output is created with mode "xb": if the target already exists the process raises instead
of silently overwriting an entry that may already be in use.
"""
import hashlib
import pathlib
import sys

MOTHER = pathlib.Path("/opt/mydocker/xiangrugu/data/var/b-batch/batch8-8474/"
                      "load-batch8-8474-formal.py")
MOTHER_SHA256 = "2395d8519283de83f0f1ea4d30bc853d27c54ef429669fcae9d03ecb563f1b18"
MOTHER_COMMIT = "a8d31a5742c9b154c233dc4b0b8d1a3193efd65a"

BATCH = "office-codes-34162"
OUT = pathlib.Path("/opt/mydocker/xiangrugu/data/var/b-batch") / BATCH / \
    "load-office-codes-formal.py"
DIR = "/data/var/b-batch/" + BATCH
CONTRACT_NAME = "contract-office-codes.json"
CONTRACT_SHA = "c98a0b6dc8c9603a021af8a64f3c13b2f0f8dfa257ce7952cbc53007f2d14a22"
TABLE = "OFFICE_CODES"
TARGET_SCHEMA = "cbdb"
TARGET_TABLE = "cbdb__office_u5f_codes"
ROWS = 34162
PAYLOAD_SHA = "28ac7137915e681899ee0b4e6215e9e614e1b949951932be61d7cabe011b29ec"
ADJUDICATED = "b3b3b8a26932a3804b77ae2f5ff01bab45228cdb505a6b6da26835ddb0d2c415"

raw = MOTHER.read_bytes()
got = hashlib.sha256(raw).hexdigest()
if got != MOTHER_SHA256:
    sys.exit("MOTHER_DIGEST_MISMATCH: %s != %s" % (got, MOTHER_SHA256))
src = raw.decode()

block = (
    'ART_DIR = pathlib.Path("%s")\n'
    'CONTRACT = ART_DIR / "%s"\n'
    'CONTRACT_SHA = "%s"\n'
    "\n"
    'ALLOWED = {"%s":["%s","%s",%d,"%s"]}\n'
    'ORDER = ["%s"]\n'
    'ADJUDICATED = {"%s":"%s"}'
    % (DIR, CONTRACT_NAME, CONTRACT_SHA, TABLE, TARGET_SCHEMA, TARGET_TABLE, ROWS,
       PAYLOAD_SHA, TABLE, TABLE, ADJUDICATED))

entry = (src.split("ART_DIR = ", 1)[0] + block + "\n\n\n"
         + src[src.index("class Refused("):]).encode("utf-8")

with OUT.open("xb") as f:
    f.write(entry)

digest = hashlib.sha256(entry).hexdigest()
print("TEMPLATE_COMMIT=%s" % MOTHER_COMMIT)
print("TEMPLATE_SHA256=%s" % MOTHER_SHA256)
print("TEMPLATE_BYTES=%d" % len(raw))
print("DERIVED_PATH=%s" % OUT)
print("DERIVED_SHA256=%s" % digest)
print("DERIVED_BYTES=%d" % len(entry))