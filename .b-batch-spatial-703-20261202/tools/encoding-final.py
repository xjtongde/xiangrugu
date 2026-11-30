r"""Settle the encoding with a test that cannot be satisfied by a wrong code page.

Earlier attempts failed for two reasons worth stating, because the failures are the
argument for the method used here.

Scoring by how many characters fall in the CJK block does not discriminate: the same bytes
decode to different Han characters under gbk and big5, and both look Chinese.

Scoring by round trip does not discriminate either: any byte string that is representable
in a code page round trips through it, so gb18030, big5, cp1252 and latin-1 all pass for
most inputs. Round tripping proves a page can express the bytes, not that it produced them.

What does discriminate is validity as a whole-stream encoding. UTF-8 is the only one of the
candidates with strict structural rules: continuation bytes must follow a lead byte in
specific ranges, overlong forms are illegal, and truncated sequences are illegal. A big5
or gbk stream of Han characters almost never satisfies those rules over a long run, so if a
file is valid UTF-8 its encoding is UTF-8, regardless of what its name or a header byte
suggests.

For the rest, the decision is made on the whole file rather than a sample, and any file
that does not reach a decisive answer is reported UNCERTAIN with the competing readings
attached, because a wrong guess stored as a fact is worse than an open question.
"""
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, "/work/repo")
from datamgmt.truth import dbf as dbfmod

ROOT = "/mnt/wd61workmetadata/usedata"
OUT = "/work/out"

ADMIN = set("縣县郡州府道省城鎮镇市村莊庄寨堡關关隘驛驿軍军路")
COMMON = set("東西南北中上下左右大小新舊旧山水河江湖海島岭峰"
             "安平宁寧康泰和顺順义義礼禮乐樂兴興国國军民軍"
             "广廣苏蘇浙闽閩赣贛皖湘鄂川滇黔桂粤粵鲁魯豫冀晋晉陕陝甘青新藏"
             "蒙满滿朝辽遼吉黑台臺港澳京津沪滬渝")


def resolve(chain):
    segs = chain.split("!")
    base = os.path.join(ROOT, segs[0])
    if len(segs) == 1:
        return open(base, "rb").read()

    def lookup(z, relpath):
        names = z.namelist()
        low = relpath.lower().replace("\\", "/")
        for n in names:
            if n == relpath:
                return n
        for n in names:
            if n.replace("\\", "/").lower() == low:
                return n
        for n in names:
            if n.replace("\\", "/").lower().endswith("/" + low):
                return n
        return None

    def walk(z, relpath):
        hit = lookup(z, relpath)
        if hit is not None:
            return z.read(hit)
        parts = relpath.split("/")
        for i in range(len(parts), 0, -1):
            pref = "/".join(parts[:i])
            hit = lookup(z, pref)
            if hit is None:
                continue
            blob = z.read(hit)
            rest = "/".join(parts[i:])
            try:
                inner = zipfile.ZipFile(io.BytesIO(blob))
            except Exception:
                if rest:
                    continue
                return blob
            return walk(inner, rest) if rest else blob
        raise KeyError(relpath)

    return walk(zipfile.ZipFile(io.BytesIO(open(base, "rb").read())), "/".join(segs[1:]))


def sibling(chain, suffix):
    head, _, last = chain.rpartition("/")
    return resolve((head + "/" if head else "") + last.rsplit(".", 1)[0] + suffix)


def join_stream(raws):
    """One buffer of all non-ASCII field bytes separated by spaces.

    Validating a single short field is too weak: a two-byte Chinese name has few chances
    to break a code page's structure. Running the whole file's text as one stream gives
    the rules room to fail where they should.
    """
    return b" ".join(raws)


def utf8_strict_ok(buf):
    """True only if buf is structurally valid utf-8 with at least one non-ASCII char."""
    try:
        s = buf.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return any(ord(ch) > 0x7F for ch in s)


def score(decoded_texts):
    """Aggregate how Chinese a decoding looks over the whole file.

    has_common counts strings containing at least one character that is frequent in
    Chinese place names. A code page that produced the bytes yields Chinese throughout;
    a wrong one yields a scattering of Han characters mixed with symbols from unrelated
    ranges, so far fewer strings contain a place-name character at all.
    """
    n = len(decoded_texts)
    if n == 0:
        return {"texts": 0, "admin": 0, "admin_rate": 0.0, "common_rate": 0.0,
                "has_common_rate": 0.0, "clean_rate": 0.0}
    admin = 0
    common_num = 0
    common_den = 0
    has_common = 0
    clean = 0
    for t in decoded_texts:
        t = t.strip()
        if not t:
            continue
        if t[-1] in ADMIN:
            admin += 1
        han = [ch for ch in t if "\u4e00" <= ch <= "\u9fff"]
        non_han = [ch for ch in t if ord(ch) > 0x7F and not ("\u4e00" <= ch <= "\u9fff")]
        common_num += sum(1 for ch in han if ch in COMMON)
        common_den += len(han)
        if any(ch in COMMON for ch in han):
            has_common += 1
        if not non_han:
            clean += 1
    return {"texts": n, "admin": admin,
            "admin_rate": round(admin / float(n), 4),
            "common_rate": round(common_num / float(common_den), 4)
            if common_den else 0.0,
            "has_common_rate": round(has_common / float(n), 4),
            "clean_rate": round(clean / float(n), 4)}


def probe(obj):
    rec = {"table": obj.get("candidate_table_name"),
           "namespace": obj.get("dataset_namespace"),
           "driver": None, "cpg": None}
    try:
        chain = obj["primary_member"]
        rec["member"] = chain
        dbf_bytes = sibling(chain, ".dbf")
    except Exception as exc:
        rec["error"] = "%s: %s" % (type(exc).__name__, exc)
        rec["chosen"] = "NO_ATTRIBUTES"
        return rec
    d = dbfmod.parse_dbf(dbf_bytes)
    rec["driver"] = d["language_driver"]
    try:
        rec["cpg"] = sibling(chain, ".cpg").decode("latin-1").strip()
    except Exception:
        rec["cpg"] = None

    raws = []
    n_c_fields = 0
    for f in d["fields"]:
        if f["type"] == "C":
            n_c_fields += 1
    rec["n_c_fields"] = n_c_fields
    MAX_SCAN = 200000
    for vals, deleted in dbfmod.iter_records(dbf_bytes):
        for f, v in zip(d["fields"], vals):
            if f["type"] == "C":
                body = v.strip()
                if body and any(b > 0x7F for b in body):
                    raws.append(body)
        if len(raws) >= MAX_SCAN:
            break
    rec["n_nonascii_fields"] = len(raws)

    if n_c_fields == 0:
        rec["chosen"] = "NO_C_FIELDS"
        rec["reason"] = "dbf declares 0 character fields"
        return rec
    if not raws:
        rec["chosen"] = "ASCII_ONLY"
        rec["reason"] = "character fields hold no non-ASCII bytes"
        return rec

    buf = join_stream(raws)

    # decisive test first
    if utf8_strict_ok(buf):
        try:
            s = buf.decode("utf-8")
        except Exception:
            s = ""
        rec["chosen"] = "utf-8"
        rec["reason"] = "entire concatenated field stream is structurally valid utf-8 (%d bytes)" % len(buf)
        rec["sample"] = s[:60]
        rec["confidence"] = "DECISIVE"
        return rec

    readings = {}
    for enc in ("gb18030", "big5"):
        texts = []
        fails = 0
        for raw in raws:
            try:
                texts.append(raw.decode(enc))
            except Exception:
                fails += 1
        s = score(texts)
        s["decode_failures_over_fields"] = fails
        s["sample"] = texts[0] if texts else None
        s["top"] = [t for t in texts if t.strip()][:3]
        readings[enc] = s

    best = max(readings.items(),
               key=lambda kv: (kv[1]["clean_rate"], kv[1]["has_common_rate"],
                               kv[1]["admin_rate"]))
    other = [k for k in readings if k != best[0]][0]
    rec["readings"] = readings
    rec["chosen"] = best[0]
    rec["sample"] = best[1].get("sample")
    rec["samples_top3"] = [t for t in (best[1].get("top") or [])][:3]
    gap_clean = best[1]["clean_rate"] - readings[other]["clean_rate"]
    gap_common = best[1]["has_common_rate"] - readings[other]["has_common_rate"]
    rec["gap_clean_rate"] = round(gap_clean, 4)
    rec["gap_has_common_rate"] = round(gap_common, 4)
    # clean_rate is the decisive measure: the fraction of strings that decode to pure Han
    # with no characters from unrelated ranges. A fitted code page is near 1.0; a wrong one
    # leaves symbols and rare blocks mixed in, which no amount of vocabulary scoring fixes.
    if gap_clean >= 0.10:
        rec["confidence"] = "STRONG"
        rec["reason"] = ("clean-rate %.3f vs %.3f over %d fields"
                         % (best[1]["clean_rate"], readings[other]["clean_rate"],
                            best[1]["texts"]))
    elif gap_clean > 0:
        rec["confidence"] = "WEAK"
        rec["reason"] = ("clean-rate %.3f vs %.3f over %d fields"
                         % (best[1]["clean_rate"], readings[other]["clean_rate"],
                            best[1]["texts"]))
    else:
        rec["confidence"] = "UNCERTAIN"
        rec["reason"] = ("clean-rate %.3f vs %.3f; neither page fits cleanly"
                         % (best[1]["clean_rate"], readings[other]["clean_rate"]))
    return rec


def main():
    mapping = json.load(open("/work/object-mapping.json"))
    objs = [o for o in mapping["proposed_objects"]
            if o["carrier"] in ("shapefile", "shapefile_partial_no_dbf")]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if limit:
        objs = objs[:limit]
    out = []
    for i, o in enumerate(objs, 1):
        r = probe(o)
        out.append(r)
        print("[%3d/%d] %-14s drv=%-4s cpg=%-7s %-12s %-9s %s"
              % (i, len(objs), (r["table"] or "")[-14:], r.get("driver"),
                 r.get("cpg") or "-", r["chosen"], r.get("confidence", ""),
                 (r.get("sample") or "")[:22]))
    json.dump(out, open(os.path.join(OUT, "encoding-final.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
