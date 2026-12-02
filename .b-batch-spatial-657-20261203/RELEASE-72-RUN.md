# 72 表整批验证与放行包 —— 执行记录

基线提交 `45e91849ce29b2189d1fee666611f41089433085`（本文件另起一次提交）。

## 一、结论

72 个对象全部生成工件、全部装载、全部回读通过。

```
对象          72
合同记录      11,970
装载行数      11,970   （逐表 count(*) 合计）
空几何        0        （断言，非观察；基线来自源字节）
属性差异      0
几何差异      0
逐值核对      72/72 通过
```

装载过程**中途推翻了最初的实现**：首轮 72 对象装完后发现 16 张表的文本字段含 U+FFFD，
即装载器把无法解码的源字节静默替换成了替换字符。修好后重新生成、重新装载、重新回读。
最终状态是修复后的状态，不是首轮状态。

## 二、第一步：预期空几何数基线

Lead 在生成工件之前要求先交出这个数，理由是「如果拿不出基线，回读时遇到 NULL 几何就无法
判断该 NULL 还是不该 NULL」。这个要求是对的：没有基线，`NULLGEOM=0` 只是一个观察值；
有了基线，它才是一条可证伪的断言。

**基线：72 个对象的源字节空几何合计 = 0。**

算法是逐记录走 `.shp`，读 body 前 4 字节的 shape type，统计 `shape_type == 0`（Null Shape）：

```
1  → 56 个   Point
8  →  9 个   MultiPoint
3  →  6 个   PolyLine
13 →  1 个   PolyLineZ
────────────────────
     72
```

**没有一个对象声明为 Null Shape 类型，也没有一条记录是 shape_type=0。**
因此装载后任何一张表出现 `sg_geom IS NULL` 都是缺陷，不是预期值。

证据：`_in/release-72-empty-baseline.json`，sha256 `836144a6…`。

### 部件直方图（回读的第二重基线）

```
parts=1      11,933 条
parts=2           8
parts=3          11
parts=4           8
parts=5           1
parts=6           1
parts=49          4
parts=248         4
──────────────────
         11,970 条
```

多部件对象只有 5 个：

```
8dffe524  rec=160  {1:158, 248:1,  49:1}
90da5369  rec=160  {1:158, 248:1,  49:1}
cd442878  rec=160  {1:158, 248:1,  49:1}
f12e736a  rec=160  {1:158, 248:1,  49:1}
bad62dd5  rec= 79  {1:50, 2:8, 3:11, 4:8, 5:1, 6:1}
```

## 三、248 部件：一个必须双向对账的异常值

`parts=248` 是一个可疑值：657 盒踩过的 `ST_Dump × ST_DumpPoints` path 交叉 bug，
表现就是单部件被算成几百个部件。光看直方图无法区分「一条记录真有 248 个部件」和
「一条记录被解析成了 248 个」。

对账方法：源侧直接读 body 里的 `NumParts` 字段（不经过任何切分逻辑），库侧读
`ST_NumGeometries`，再逐部件比 `ST_NPoints`。

```
对象        sg_row  源NumParts  库NumGeom  源NumPoints  库NPoints  逐部件
cd442878    148     248         248        2566         2566       一致
cd442878    149     49          49         900          900        一致
8dffe524    148     248         248        2566         2566       一致
8dffe524    149     49          49         900          900        一致
f12e736a    148     248         248        2566         2566       一致
f12e736a    149     49          49         900          900        一致
90da5369    148     248         248        2566         2566       一致
90da5369    149     49          49         900          900        一致
```

**248 是真的 248 个部件。**

四个对象是同一份 1820 年海岸线的四个版本，不是同一源件的四个副本：

```
cd442878  doi_10_7910/DVN/HIMIVE/V3_Data_Archive.zip!shapefiles/v2_1820_cst_lin_av.ZIP/chgis_v1_cst_lin.shp
90da5369  doi_10_7910/DVN/ZZKZ6U/CHGIS_V2.zip!shapefiles/v2_1820_cst_lin_av.ZIP/chgis_v1_cst_lin.shp
8dffe524  doi_10_7910/DVN/M7WEFY/v5_1820_coast_lin.zip!v5_1820_coast_lin.shp
f12e736a  doi_10_7910/DVN/PDGOZ0/V4_Data_Archive.zip!shapefiles/v4_1820_coast_lin.zip/v4_1820_coast_lin.shp
```

前两个的内层路径相同、外层 DOI 不同；后两个是 v4/v5 版本。部件分布一致是因为内容同源。

**第一次跑这个对账时我写的脚本报了 `match: False`，但同一份输出里两边的前 12 个值一模一样。**
原因是脚本把第 148 条和第 149 条的源值交叉绑定了。这和 657 盒 `ST_Dump` 坑的表现形式相同：
「值看起来对，判定说不对」。结论是脚本 bug，不是数据问题，重写后逐条独立比对通过。

## 四、装载

### 目标

新 schema `r72b`，与上一盒的 `r72` 分离。**不能用后缀区分**：72 个表名全部是 63 字符，
PostgreSQL 标识符上限 63，加后缀会被静默截断。用 schema 是唯一可靠做法。

`r72` 的两张代表表保留不动，装载前后都是 2 张，行数仍是 7 / 79。

### 单事务

一次 `BEGIN`，72 次 `\i ddl` + `\copy` + `\i post` + 行数校验，一次 `COMMIT`。
失败即整体回滚。

```
staged 72 objects
script bytes 40266, statements 291
psql rc=0
real 0m5.177s
```

### 中途失败反例

单事务的核心断言是「要么全成、要么全无」，而这个断言只能由反例证明：
成功路径跑通一千次也不能说明失败时会回滚。

```
=== 单事务：A 装 7 行成功，B 截断为 1 行（期望 5），行数校验抛异常 ===
A_rows_in_txn=7
B_rows_in_txn=1
psql:/tmp/f_885c243c_ddl.sql:1: NOTICE:  table "..." does not exist, skipping
psql:/tmp/f_c41678da_ddl.sql:1: NOTICE:  table "..." does not exist, skipping
ERROR:  ROWMISMATCH B: got 1 expected 5
CONTEXT:  PL/pgSQL function inline_code_block line 3 at RAISE
退出码 rc=3

=== 装载后 r72fail 表数 ===
  r72fail 内表数 = 0
  ✅ 单事务成立：A 在事务内已有 7 行，回滚后整张表不存在
```

注入方式：把 B 的 payload 截断成 1 行（B 源记录 5 条），行数校验必然触发。
关键点是 `A_rows_in_txn=7` —— 第一张表在事务内**确实写入了 7 行**，不是「还没轮到它」，
所以它后来的消失只能由回滚解释。

还有一次意外但同样有效的反例：首轮装载因为我写错了 `DELIMITER E''\x1f''` 的双引号而
在第一条 `\copy` 就语法错误退出，之后 `r72b` 表数为 0。那次是自然失败，不是设计的反例，
不作为证据，只记在这里。

## 五、回读

回读的基线是源字节，不是写出去的 payload。payload 是装载器相信的东西，存档是数据本身。

逐对象比对：
- 属性：DBF 每条记录每个字段（strict 解码、字段名小写化）对库内值
- 坐标：`.shp` 二进制 `<d` 解包出的 double 对 `ST_X/ST_Y/ST_Z`，从不经过 WKT
- 部件：源 NumParts/NumPoints 对 `ST_NumGeometries` / 逐部件 `ST_NPoints`
- 维度：源 shape type 推出的维数对 `ST_NDims`、`ST_Zmflag`

**最终 72/72 通过，属性差异 0，几何差异 0。**

## 六、被推翻的第一次实现：U+FFFD

这是本盒最重要的发现，结论是本盒推翻了自己。

### 现象

首轮回读 45/72 通过，27 个失败。其中 16 个报 big5 解码失败。

查源字节：

```
对象 05959c2b 第 2 条记录 NAME_RUS:
  c1 e0 f8 2d e0 e3 ec e0
        ↑↑
        0xf8 在 big5 里不是合法首字节，后接 0x2d('-')
```

big5 / gb18030 / gbk / cp950 / big5hkscs 全部解不开 —— 是源数据本身含非法字节序列，
不是编码选错。16 个失败对象全部是 `enc_confidence=STRONG`，`DECISIVE` 的 36 个全部通过。

查库内值：

```
源字节  c1e0f82de0e3ece0
库内值  '醜 U+FFFD -飹憵'   hex = e9869c efbfbd 2de9a3b9e686b5
                                   ↑↑↑↑↑↑ U+FFFD
```

### 根因

`tools/load.py` 第 170-172 行：

```python
try:
    s = raw.decode(use_enc)
except Exception:
    s = raw.decode(use_enc, "replace")     # 静默替换成 U+FFFD
```

### 上一盒的声明是错的

上一盒 `VERIFY-72-PROOF.md` 写的：

> 解码严格模式：`txt = cell.decode(enc).strip()   # 非 replace`
> 遇到非法字节直接抛异常，不会静默替换成 U+FFFD。

**这句话对 `verify2.py`（验证器）成立，对 `load.py`（装载器）不成立。**

上一盒证明的是「我的检查是严格的」，不是「数据被严格装载了」。
而且上一盒只装了两个 DECISIVE 置信度的对象，恰好都不含非法字节，
所以这个缺陷被采样偶然完全掩盖。

### 全量扫描

对 72 张表逐个文本列查 `chr(65533)`：

```
含 U+FFFD 的表: 16 张   受影响记录合计: 2,971
05959c2b   374      279        8
212936df   312      312        14
235e5633   155      128        7
25d12fb7   59       47         8
3eb5ad68   155      128        7
3fa3a37b   266      217        8
467d9024   312      312        14
5a8f0ee1   266      217        8
6e9b5ca7   59       47         8
751426c9   374      279        8
8c373562   59       47         8
a46f981c   155      128        6
cb83a1eb   266      217        8
cb8506bb   206      206        13
e8792589   374      279        7
fa6bf3e1   155      128        7
```

证据：`_in/release-72-fffd-scan.json`，sha256 `d1d5f1d7…`。

### 修复

`tools/load.py` 的 decode 分支改为：strict 解码失败时不做 replace，而是把原始字节的
十六进制以 `\x:` 前缀写入该字段，并在对象目录的 `undecodable.json` 里登记
（记录号、字段名、编码、字节 hex、错误位置）。

```python
try:
    s = raw.decode(use_enc)
    fields.append(copy_val(s))
except UnicodeDecodeError as exc:
    fields.append(copy_val("\\x:" + raw.hex().upper()))
    undecodable.append({"record": ..., "field": ..., "bytes_hex": raw.hex().upper(), ...})
```

选这个而不是「不可解码就报错中止」的理由：茶香的原话是「解码失败报错，字段内分隔字节须保留」，
「报错」和「保留」并列。取「中止」是在满足报错的同时丢掉源里真实存在的字节。
取「替换成 U+FFFD」是有损的 —— 279 条记录的名字变成 `醜-飹憵`，人和程序都无法还原。

修复后实测：

```
源字节  C1E0F82DE0E3ECE0
库内值  \x:C1E0F82DE0E3ECE0      ← 100% 可还原
```

16 个对象重新生成，共登记 7,166 个不可解码字段；整批重新装载；再扫描：

```
含 U+FFFD 的表: 0 张   受影响记录合计: 0
```

`885c243c` / `bad62dd5` / `011afb6c` 的 payload sha256 在修复前后完全一致，
说明这次修改只动了那 16 个含非法字节的对象，没有扰动其他对象。

### 这一类怎么命名

```
① 工具沉默     验证器什么都没查，报 ALL_OK                     → 改工具
② 输入无效     篡改根本没发生，报 ALL_OK                       → 改输入
③ 声明错位     我声明的严格性属于 A，实际装数据的 B 不严格      → 改声明，并改 B
```

③ 比前两个都难发现，因为它不产生任何异常信号：库里有值，验证器能解码，两边都不报错。
只要两边用同一个 encoding 解码，U+FFFD 在两边长得一模一样。
这次能发现是因为验证器用 strict 所以源字节那边抛异常了 —— 如果验证器也用 replace，
这 16 个对象会全部「通过」。

### 修复后验证器也要改

修复后重跑回读，16 个对象仍然失败 —— 这次是验证器自己的问题：它用 strict 解码源字节，
而装载器已经把非法字节存成 `\x:` 标记。两边对同一个字节序列要有同一种表示，否则不是
在比数据，是在比两套约定。

`readback.py` 的 DBF 解码改成同样的规则（strict 失败则 `"\\x:" + cell.strip().hex().upper()`），
16 个对象全部通过。

## 七、其余两类失败：都是验证器 bug

首轮 27 个失败里除 16 个 U+FFFD 外，还有 7 个几何、4 个属性。

**属性（4 个）**：`ent_date` 源 `20020515` vs 库 `2002-05-15`。
DBF 存 `YYYYMMDD`，日期列读回是 `YYYY-MM-DD`。657 盒踩过同一个坑（bug ③ 日期按字符串比），
`verify2.py` 里修了，但 `readback.py` 是新写的，没有继承这个修复。

**几何（7 个）**：全部是 `npoints src=1 db=0`。`ST_PointN` 只对 LineString 有效，
对 MultiPoint 的成员点返回 NULL。这是 657 盒 bug ⑤（`ST_NumPoints` 对 Polygon 静默 NULL）和
本盒 `ST_PointN` 对 Point 的同一个坑**第三次复发**。改用 `ST_GeometryN(g, ord)`。

两处修好后 11 个对象全部通过。

## 八、退化环

72 个对象里没有 Polygon，所以「零面积环」这个判据不适用。对线取 `ST_Length`：

```
ST_GeometryType      总条数   ST_Length=0
ST_MultiLineString      761            0     ← 真正的退化判据
ST_MultiPoint         1,522        1,522
ST_Point              9,687        9,687
```

**线里零长度 0 条。** 点是 2D 对象，`ST_Length` 对它返回 0 是几何定义，不是退化。

这又是一个「在错误的类型上取几何量」的例子：`ST_Length` 对点返回 0（不是 NULL，所以
不会抛错，也不会被察觉），和 `ST_NumPoints` / `ST_PointN` 对非线静默返回 NULL 是同一族陷阱。
区别只在这一次返回的是 0 而不是 NULL，更容易被当成「有条数据是退化的」。

`ST_IsValid=false` 合计 0 条。

## 九、合同

`_in/release-72-contract.json`
- sha256 `5057b0dabf58e2f2f65cfd1f8853f38d374ec5468befbf0241b3e7b866000586`
- 245,221 字节
- 从 `contract-657.json` 按引用切出，字段差异 0

72 对象工件摘要 `_in/release-72-artifacts.json`，sha256 `f91da7a9…`，逐对象含
`payload_sha256` / `payload_bytes` / `payload_rows` / `contract_records` / `encoding` /
`geom_type` / `expected_null_geom` / `shape_type`。

## 十、生产只读冲突检查

连接：`docker exec -i pg32b psql -U postgres -d xiangrugu`，只读查询。

```
current_database = xiangrugu   current_user = postgres   session_user = postgres
```

### 第一次检查做错了，已重做

第一次用的 SQL 把 schema 硬编码成了 `public`：

```sql
SELECT count(*) ... FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind IN ('r','v','m','p','f');
```

结果是 `relations_total=4 tables=2 views=2`。**这不是 pg32b 的规模，这只是 public 一个
schema 的规模。** 72 个对象名一个都不在 public，所以那次「冲突数 0」什么也没有证明 ——
它只证明了 public 里没有这 72 个名字，而本来就不会有。

### 重做的检查（全库、所有 schema、所有 relkind）

```sql
WITH w(t) AS (VALUES ('<72 个表名，逐个>'))
SELECT n.nspname||'.'||c.relname||' ('||c.relkind::text||')'
FROM w JOIN pg_class c ON c.relname=w.t
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname NOT IN ('pg_catalog','information_schema');
```

```
精确同名冲突数: 0
72 个末 8 位后缀模糊匹配冲突数: 0
```

### pg32b 现状（两种口径都记，差异来源已查清）

```
schema   relkind=r   全部 relkind(r/v/m/p/f)
cbdb        78            154
chgis        3              6
harv       156            160
public       2              8
────────────────────────────────────
纯 base table 239        397 relations（另 views 67）
```

两种口径的差异来源：`relkind='r'` 只数普通表；不限定 relkind 时把索引、TOAST 等
其他 `pg_class` 成员也算进来。`pg_class` 里除表之外还有索引（relkind `i`/`I`）、
TOAST（`t`）、序列（`S`）、复合类型（`c`）等，它们与表同属一个 schema，
所以「全部 relkind」的数字总是明显大于「纯表」。

**上一条消息里我把 `397/243/67` 和另一处的 `239` 当成同一个量在比，判断成「241 张表消失」，
这是错的：它们是两个口径，pg32b 没有任何表消失。** 这里按两种口径分别记录，不混用。

## 十之一、交付状态

```
合同 sha256   5057b0dabf58e2f2f65cfd1f8853f38d374ec5468befbf0241b3e7b866000586
首提交        5102fb1b7e519617fd54ddd568cffac55292a543
分支          dsh/p01-real-prep-20261113
推送          45e9184..5102fb1  （fast-forward，已推）
ls-remote     5102fb1b7e519617fd54ddd568cffac55292a543  refs/heads/dsh/p01-real-prep-20261113
left-right    0  0
```

## 十一、正式命令

完整可执行，按顺序。前置：32 主机、`xiangrugu:runtime-spatial-mapinfo-20261120-a` 镜像、
`xrg-iso-spatial-pg` 实例 Up、源 `/mnt/wd61workmetadata/usedata` 只读挂载。

```bash
NT=/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203
IMG=xiangrugu:runtime-spatial-mapinfo-20261120-a

# 0. 基线：源字节空几何数（对 72 个对象的 .shp 逐记录读 shape_type）
python3 /tmp/emptybaseline.py            # WL=/tmp/release-72-whitelist.json

# 1. 生成工件（每个对象一次，走 tools/load.py，与已通过的 2 个同一代码路径）
docker run --rm -i --network none --memory 4g \
  -e XG_REPO=/work/repo -e XG_CONTRACT=/work/contract-657.json \
  -e XG_OUT="/work/p72/$S" -e PYTHONPATH=/work/tools:/work/repo \
  -v /mnt/wd61workmetadata/usedata:/mnt/wd61workmetadata/usedata:ro \
  -v "$NT/work":/work "$IMG" \
  python3 /work/tools/load.py "$S"

# 2. 工件摘要（逐对象 sha256 + 行数对账）
python3 /tmp/artifact-digest.py

# 3. 新 schema（不能用后缀：72 个表名全是 63 字符，会被静默截断）
docker exec -i xrg-iso-spatial-pg psql -U postgres -d xiangrugu -X -t -A -v ON_ERROR_STOP=1 \
  -c "DROP SCHEMA IF EXISTS r72b CASCADE; CREATE SCHEMA r72b;"

# 4. 整批单事务装载（72 张表，一次 BEGIN / 一次 COMMIT）
python3 /tmp/loadbatch.py r72b

# 5. 核实表真的存在（不看 CREATE 的返回码）
docker exec -i xrg-iso-spatial-pg psql -U postgres -d xiangrugu -X -t -A -v ON_ERROR_STOP=1 \
  -c "SELECT 'tables='||count(*) FROM information_schema.tables WHERE table_schema='r72b'"

# 6. 全量回读（属性 / 坐标 / 部件 / 维度，基线是源字节）
python3 /tmp/readback.py r72b

# 7. U+FFFD 扫描（有损装载判据）
python3 /tmp/fffd-scan.py

# 8. 中途失败反例（单事务断言只能由反例证明）
python3 /tmp/rollback-py.py
```

脚本本体已提交在 `work-scratch/`，`/tmp` 路径只是运行时的落点。

## 十二、退出码

```
步骤                          退出码
0 基线                         0
1 生成 70 份工件               0（70/70）
1' 重新生成 16 份（修复后）    0（16/16）
2 工件摘要                     0
3 建 schema                    0
4 整批单事务装载               0
5 表存在核实                   0
6 全量回读                     0（72/72）
7 U+FFFD 扫描                  0（0 张）
8 中途失败反例                 3（预期失败，注入的那次）
```

## 十三、原始输出落点

```
_in/release-72-empty-baseline.json    836144a6…   空几何基线
_in/release-72-artifacts.json         f91da7a9…   72 工件 sha256 + 行数
_in/release-72-fffd-scan.json         d1d5f1d7…   U+FFFD 扫描（修复后，0 张）
_in/release-72-contract.json          5057b0da…   合同
_in/verify72/                                      上一盒 2 对象的核对输出
work-scratch/readback.py                           回读器（属性/坐标/部件/维度）
work-scratch/loadbatch.py                          整批单事务装载器
work-scratch/rollback-py.py                        中途失败反例
work-scratch/fffd-scan.py                          U+FFFD 扫描
work-scratch/parts248v3.py                         248 部件双向对账
work-scratch/artifact-digest.py                    工件摘要
```

## 十四、本盒的教训

**① 验证器严格 ≠ 装载器严格。**
上一盒我说「不会静默替换成 U+FFFD」，说的是我的检查器，不是装数据的那个程序。
两者是不同的东西，混为一谈就会把「我查得严」当成「数据是好的」。

**② 采样可以完全掩盖系统性缺陷。**
上一盒只装 2 个对象，恰好都是 DECISIVE 置信度、都不含非法字节。
缺陷 100% 存在，2/2 通过。要发现它只能跑全量。

**③ 同一个坑会以不同面貌第三次出现。**
`ST_NumPoints` 对 Polygon 返回 NULL、`ST_PointN` 对 Point 返回 NULL、
`ST_PointN` 对 MultiPoint 成员返回 NULL —— 今天之内第三次。
PITFALLS 记下来没用，得让代码在错误的类型上直接报错，而不是返回一个看起来正常的值。

**④ 把「这个数看起来可疑」变成一次对账。**
248 个部件看起来像 bug，但看起来像不等于就是。双向对账（源字段 vs 库函数、
逐部件而不是总数）才给出结论。反过来，如果它真是 bug，对账也会直接暴露。

**⑤ 结果自相矛盾时，先怀疑自己。**
248 对账脚本报 `match: False`，但同一份输出里两边前 12 个值一模一样。
这不可能是数据问题 —— 如果一个值真的不同，前 12 个不可能全同。是我的脚本绑错了记录。

**⑥ 生产冲突检查的 SQL 把 schema 写死成了 `public`。**
72 个对象名全在别的 schema，那次「冲突数 0」只证明了 public 里没有这些名字 ——
而 public 里本来就不会有。**一个检查如果从构造上就不可能发现冲突，它给出的 0 不是好消息，
是坏消息。** 判断一个检查有没有效，先问「如果真冲突了，这个检查会不会响」。

**⑦ `/tmp` 不能放证据。**
本盒两次丢失 `/tmp` 下的 JSON（宿主机每次 bash 调用之间会清）。证据必须落在
宿主机持久目录或仓库，容器 tmpfs 更不能放 —— 上一盒的 475 张表就是这么没的。