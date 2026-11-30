r"""Pick the code page by asking which decoding produces real Chinese place names.

Byte-level round trips do not settle this: the same two bytes decode under gbk, gb18030
and big5 to three different Han characters, and each re-encodes to the original bytes. So
for these files a round trip proves consistency, not correctness, and single-byte code
pages round trip anything at all.

What does discriminate is vocabulary. The attributes here are Chinese administrative
names, so the correct decoding produces characters that occur in that domain - 縣, 郡, 州,
府, 道, 河, 山, 東, 西, 南, 北 - while a wrong code page produces Han characters too, just
arranged into strings that are not words. Scoring how many samples end in an
administrative suffix, and how many contain only characters common in place names,
separates the two.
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

# suffix characters that end a Chinese administrative name in either script
SUFFIX = set("縣县郡州府道省城鎮镇市村莊庄寨堡關关隘驛驿亭縣城"
             "東西南北中上下左右前後后山河江湖海島岛嶺岭峯峰")
# characters that are conspicuously common in place names, simplified and traditional
COMMON = set("東西南北中上下左右大小新舊旧前後后東西南北"
             "山水河江湖海島岭峰州縣县郡府道省城鎮镇市村莊庄寨堡关關"
             "安平宁寧康泰和顺順义義礼禮乐樂兴興国國军民軍"
             "广廣苏蘇浙闽閩赣贛皖湘鄂川滇黔桂粤粵鲁魯豫冀晋晉陕陝甘宁寧青新藏"
             "蒙满滿朝辽遼吉黑台臺港澳京津沪滬渝")

CANDS = ["utf-8", "gb18030", "gbk", "big5"]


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


def score_texts(texts):
    """Rank a decoding by how much of it reads like Chinese administrative vocabulary."""
    n = len(texts)
    if not n:
        return None
    ends_suffix = 0
    common_frac = []
    for t in texts:
        t = t.strip()
        if not t:
            continue
        if t[-1] in SUFFIX:
            ends_suffix += 1
        han = [ch for ch in t if "\u4e00" <= ch <= "\u9fff"]
        if han:
            common_frac.append(sum(1 for ch in han if ch in COMMON) / float(len(han)))
    return {
        "n": n,
        "ends_with_admin_suffix": ends_suffix,
        "admin_rate": round(ends_suffix / float(n), 4),
        "common_char_rate": round(sum(common_frac) / len(common_frac), 4)
        if common_frac else 0.0,
    }


def probe(obj):
    rec = {"table": obj.get("candidate_table_name"), "driver": None, "cpg": None}
    try:
        chain = obj["primary_member"]
        dbf_bytes = sibling(chain, ".dbf")
    except Exception as exc:
        rec["error"] = "%s: %s" % (type(exc).__name__, exc)
        return rec
    d = dbfmod.parse_dbf(dbf_bytes)
    rec["driver"] = d["language_driver"]
    try:
        rec["cpg"] = sibling(chain, ".cpg").decode("latin-1").strip()
    except Exception:
        rec["cpg"] = None

    raws = []
    for vals, deleted in dbfmod.iter_records(dbf_bytes):
        for f, v in zip(d["fields"], vals):
            if f["type"] == "C":
                body = v.strip()
                if body and any(b > 0x7F for b in body):
                    raws.append(body)
        if len(raws) >= 60:
            break
    rec["n_samples"] = len(raws)
    if not raws:
        rec["chosen"] = "ascii-only"
        return rec

    scores = {}
    for enc in CANDS:
        texts, bad = [], 0
        for raw in raws:
            try:
                texts.append(raw.decode(enc))
            except Exception:
                bad += 1
        s = score_texts(texts)
        if s is not None:
            s["decode_failures"] = bad
            s["sample"] = texts[0] if texts else None
            scores[enc] = s
    rec["scores"] = scores
    if scores:
        best = max(scores.items(),
                   key=lambda kv: (kv[1]["admin_rate"], kv[1]["common_char_rate"]))
        rec["chosen"] = best[0]
        rec["best_admin_rate"] = best[1]["admin_rate"]
        rec["best_common_rate"] = best[1]["common_char_rate"]
        rec["sample"] = best[1].get("sample")
        # margin over the runner-up is the honest confidence measure
        ordered = sorted(scores.items(),
                         key=lambda kv: (kv[1]["admin_rate"], kv[1]["common_char_rate"]),
                         reverse=True)
        if len(ordered) > 1:
            rec["margin"] = round(ordered[0][1]["admin_rate"]
                                  - ordered[1][1]["admin_rate"], 4)
            rec["runner_up"] = ordered[1][0]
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
        print("[%3d/%d] %-14s drv=%-4s cpg=%-8s chosen=%-8s admin=%-6s margin=%-6s %-12s %s"
              % (i, len(objs), (r["table"] or "")[-14:], r.get("driver"),
                 r.get("cpg") or "-", r.get("chosen"), r.get("best_admin_rate"),
                 r.get("margin"), r.get("runner_up") or "-", (r.get("sample") or "")[:16]))
    json.dump(out, open(os.path.join(OUT, "encoding-semantic.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
