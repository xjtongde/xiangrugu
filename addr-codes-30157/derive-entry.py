import hashlib
from pathlib import Path

base = Path("/opt/mydocker/xiangrugu/data/var/b-batch")
raw = (base / "batch8-8474/load-batch8-8474-formal.py").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "2395d8519283de83f0f1ea4d30bc853d27c54ef429669fcae9d03ecb563f1b18"
src = raw.decode()
block = '''ART_DIR = pathlib.Path("/data/var/b-batch/addr-codes-30157")
CONTRACT = ART_DIR / "contract-addr-codes.json"
CONTRACT_SHA = "7e493bac4aab8d71e98c8680496c3174a0c4ec31fe9cb7655f61101293d650d9"

ALLOWED = {"ADDR_CODES":["cbdb","cbdb__addr_u5f_codes",30157,"e2861888937f14522ab9813ca583eea6df8beb7b35b57b4e43850cb8c2a02f85"]}
ORDER = ["ADDR_CODES"]
ADJUDICATED = {"ADDR_CODES":"dfa619a7c3ca6cb04763abfe0867a538dba6474cd88244bdfcbcffddc9d8027b"}'''
entry = (src.split("ART_DIR = ", 1)[0] + block + "\n\n\n" + src[src.index("class Refused("):]).encode()
with (base / "addr-codes-30157/load-addr-codes-formal.py").open("xb") as f:
    f.write(entry)
print("DERIVED_SHA256=%s" % hashlib.sha256(entry).hexdigest())
print("DERIVED_BYTES=%d" % len(entry))