# 空间矢量 657 个对象的装载：五类结构问题与未完成的装载

**本盒未写生产库。** 装载在隔离实例 `xrg-iso-spatial-pg` 上进行，
全量装载**未完成，且已装载部分不可作为基线**，原因见第七、八节。

基线提交 `c52104b9bea006489305f72587fa603351331dea`。

---

## 一、结论摘要

```
候选集         : 657 对象 / 1,465,467 记录（口径见第二节）
合同           : 已产出，657 对象的表名/列/类型/编码/记录数全部固定
完整验证的对象 : 2 个
  · e575b8df  geometry(LineString) 转换为 MultiLineString  186,130 行  逐顶点 0 差异
  · bad62dd5  geometry(MultiLineStringZ)                      79 行  Z维/部件数逐项一致
结构问题       : 5 类，全部有机器可读证据
全量装载       : 未完成；日志记 446 OK / 18 FAIL，但日志判定不成立
                 （2 个 OK 对象库里没有表，11 个 FAIL 对象库里有表）
全量回读       : 未执行
```

**「446 OK」不是完成度。见 7.1：`loadone.sh` 的 psql 调用通过管道
`| tail -N` 执行，管道退出码取的是 `tail` 的 0，加上只看尾部 1~2 行、
且从不校验表是否建成 —— 日志里的 OK 记录的是脚本返回码，不是装载结果。**

**本盒最有价值的产出是五类结构问题。它们都是在下盒装载前必须处置的，
且每一类都推翻了此前的一个隐含假设。**

---

## 二、657 的精确口径

```
703 全部
 − 7   UNCERTAIN（编码判定不出）
 − 38  WEAK（编码判定弱）
 − 1   NO_ATTRIBUTES（缺 .dbf）
───────────────────────────────
 = 657 对象 / 1,465,467 记录
```

按几何类型：

| 源 .shp 类型 | 对象数 | 记录数 |
|---|---:|---:|
| Polygon | 452 | 86,251 |
| Point | 166 | 612,393 |
| PolyLine | 21 | 673,410 |
| MultiPoint | 16 | 92,586 |
| PolyLineZ | 1 | 79 |
| PointZ | 1 | 748 |
| **合计** | **657** | **1,465,467** |

按编码：big5 386 / utf-8 140 / gb18030 112 / ASCII_ONLY 11 / NO_C_FIELDS 8。
namespace 23 个。

**合同** `_in/contract-657.json`（2,690,597 B，sha256 见第九节），
含每对象的 table / geometry_type / target_geom_type / srid=0 / encoding /
records / 完整列定义 / prj_sha256 / 源件 sha256。

---

## 三、五类结构问题

这五类都是「源文件合法、但按直觉映射会出错」的情形。
每一类都在装载前被发现，且每一类都推翻了一个此前被当作前提的假设。

### ① 多部件 LineString 必须装成 MultiLineString（22 个对象）

**被推翻的假设**：「shapefile 的 PolyLine 单部件记录就是 LINESTRING。」

**实际**：ESRI 规范中 PolyLine 由「一个或多个 part」组成，单部件与多部件是同一类型。
把单部件写成 LINESTRING 是**降级**，不是原样保留。

**证据**：
```
bad62dd5（China_HSR_2016_lines.shp）79 条记录的部件分布
  parts=1: 50    parts=2: 8    parts=3: 11
  parts=4: 8     parts=5: 1    parts=6: 1
  总部件 142
```

**后果**：若按 `geometry(LineString)` 建表，多部件记录的 WKT
`LINESTRING (part1),(part2)` 在 WKT 规范中非法，装载报错；
若只取第一个 part，会静默丢失其余 141 个部件。

**处置**：22 个线对象全部 → `geometry(MultiLineString)`；
`bad62dd5` → `geometry(MultiLineStringZ)`。

**证据文件**：`_in/parts-scan.json`（470 个对象的逐记录部件分布）

### ② Null Shape 记录 6 条（2 个对象）

**被推翻的假设**：「这批数据没有 Null Shape。」

**证据**（源字节 `shape_type == 0`）：
```
2d511950  record 1023                          (MultiLineString)  1 条
92263d3e  record 259, 260, 264, 292, 305       (MultiPolygon)     5 条
─────────────────────────────────────────────────────────────────
合计 6 条 / 2 个对象
```

另有 **parts 数组为空但类型非 0** 的畸形记录 2 条：
```
0a7949e7  record 572, 573                      (MultiPolygon)
```

**处置**：装属性 + `sg_geom = NULL`。Null Shape 是 ESRI 合法值，
表示「这条记录没有几何」；属性是真实数据，丢弃即数据丢失；
用 EMPTY 几何代替会混淆「无几何」与「几何为空」。

### ③ 多外环 Polygon：10,141 条 / 267 个对象（88.3% 的多部件记录）

**被推翻的假设**：「Polygon 的多个 parts 就是一个面的外环 + 洞，可以装成 POLYGON。」

**这条是本盒最重要的一类。** 它推翻了引用 ESRI 规范得出的推论 ——
规范说「外环顺时针、内环逆时针，环顺序无意义」，但那是在
「这批数据遵守该约定」的前提下才成立。

**实测**（按鞋带公式统计顺时针环数）：

```
Polygon 记录总数        : 86,251
多部件记录              : 11,482
顺时针环数 > 1 的记录   : 10,141   ← 88.3% 的多部件记录
涉及对象                : 267 / 452
```

**典型反例**：
```
f___d9e16f24  record  16  rings=2   CW=2    ← 两个都是顺时针 = 两个独立外环
f___d9e16f24  record 225  rings=14  CW=14   ← 十四个独立外环
```

**PostGIS 实测后果**：把不相交的环装进一个 POLYGON
```
POLYGON((0 0,10 0,10 10,0 10,0 0),(20 20,30 20,30 30,20 30,20 20))
→ ST_IsValid = false
  ST_IsValidReason = Hole lies outside shell[20 20]
  ST_Area = 0
```
**面积归 0，几何无效。**

**处置**：源环串写成 `MULTILINESTRING((ring1),(ring2),...)`，
由 `ST_BuildArea` 按拓扑关系重建面，存入 `geometry(MultiPolygon)`。

**为什么用 ST_BuildArea 而不是自己判定环归属**：实测六种情形全部正确 ——
```
① 洞中岛      → MULTIPOLYGON ngeoms=2 area=7200  valid=true
② 交叠两环    → POLYGON      area=175            valid=true
③ 两分离环    → MULTIPOLYGON ngeoms=2 area=200   valid=true
④ 外环+洞     → POLYGON      area=64             valid=true
⑤ 全顺时针环  → POLYGON      area=100            valid=true  方向被忽略
⑥ 两个顺时针环→ MULTIPOLYGON ngeoms=2 area=200   valid=true  ← 本批真实形态
```
**⑥ 是关键：两个 CW 环被正确识别为两个独立面，没有被当成洞。**

**证据文件**：`_in/cw-count.json`（267 个对象的逐记录 CW>1 位置清单）

### ④ 零面积退化环 57 条（5 个对象）

**被推翻的假设**：「源记录说有面，就一定能构建出面积。」

**证据**（源字节直接读出，非解析推断）：
```
f___e8702c20  .shp 1,206,168 B  shape_type=5  370 records
record 3: nparts=1 npts=3 closed=True
  coords: [(124.03345, 45.718521), (124.04182, 45.716202), (124.03345, 45.718521)]
  不同点数: 2
  两点距离: 0.008685 度 ≈ 673 米（纬度 45.7 度处）
```

**3 个点、首尾相同 → 只有 2 个不同顶点 → 恒等于一条线段，面积必然为 0。**
**这是源数据数字化时产生的退化环，不是解析缺陷，也不是 ST_BuildArea 的问题。**

分布：
```
f___e8702c20  370 记录  13 条
f___d9891ecb  370 记录  13 条
f___dd5ea25f  370 记录  13 条
f___536a55c3  370 记录  13 条
f___92263d3e  363 记录   5 条
────────────────────────────
合计                    57 条
```

**处置**：`sg_geom = NULL`，与 Null Shape **分开记为一类**。
理由：Null Shape 是「源说没有几何」，退化环是「源说有面但环退化」，
语义不同，合并会让下游无法区分。

**证据文件**：`_in/degenerate.json`

### ⑤ 自交环：GEOS TopologyException（6 个对象）

**新增于全量装载阶段。**

```
76ade101 / 70c98c22 / 35a5f2c7 / d17bd5a6 / 97b54c9d / 5cda6f8f
```

**错误**：
```
lwgeom_buildarea: GEOS Error: TopologyException:
side location conflict at 115.30777018711885 10.174400091431627
```

**定位**：`76ade101` 共 32 条记录，逐条执行 `ST_BuildArea` 后确认
**record 29** 是触发者。其余 31 条正常。

**处置**：逐记录构建几何，单条失败则该行 `sg_geom = NULL` 并记录，
不让一条自交环导致整表 32 行全部失败。

---

## 四、空几何的合计：前两类可确证，自交环待统计

**前三类是对源字节逐条数出来的，可以确证；第四类只有「对象级」证据，没有「记录级」计数。**

```
Null Shape (shape_type=0) :   6 条 / 2 对象                     逐条数出，可确证
parts=0 畸形              :   2 条 / 1 对象                     逐条数出，可确证
零面积退化环 (npts=3)     :  57 条 / 5 对象                     逐条数出，可确证
─────────────────────────────────────────────
前三类小计                :  65 条                              可确证

自交环 (GEOS 冲突)        :  ≥ 7 条 / 6 对象                    未统计完整
  76ade101  record 29     :   1 条   已逐条跑 ST_BuildArea 定位，其余 31 条正常
  另外 5 个对象            :  ≥ 6 条 只知道整表报同一个 GEOS 错误，
                                      对象内部失败几条记录未统计
─────────────────────────────────────────────
全批 sg_geom IS NULL      :  ≥ 72 条（65 + ≥7）                 下界，不是确切值
```

**这个 ≥72 不能当成断言使用。** 若后续要断言 `count(*) WHERE sg_geom IS NULL`
等于某个数，必须先把 6 个自交环对象逐个记录跑一遍、数出真实失败记录数 N，
再断言 `65 + N`。**把「6 个对象」当成「6 条记录」是本盒犯过的错：
对象数不等于记录数，而这里的口径是记录数。**

**全部在 `sg_wkt` 列保留原始环串，可追溯到源字节。**

---

## 五、完整验证的两个对象

### e575b8df —— 186,130 行全量逐顶点

```
源 PolyLine 186,130 记录，无 C 字段
→ geometry(MultiLineString)

装载   : COPY 186,130 行，13 秒；几何构建完成
核对   : rows=186130  geoms=186130  types=LINESTRING  srid=0  npts=7,931,468

逐顶点验证（全部 186,130 行）:
  src=186130  db=186130  geom_checked=186130  geom_bad=0  OK
  耗时 1 分 26 秒
```

**验证基线是从 `.shp` 字节重新解包出的 double，不是装载器生成的 WKT 文本。**
比较对象是「数据库里的值」vs「源字节的值」，不是「数据库 vs 我们自己的输出」。

### bad62dd5 —— 79 行，Z 维与部件数逐项

| 项目 | 源 .shp | 数据库 |
|---|---:|---:|
| 记录数 | 79 | 79 |
| 总顶点数 | 22,418 | 22,418 |
| 总部件数 | 142 | 142 |
| 部件分布 | {1:50, 2:8, 3:11, 4:8, 5:1, 6:1} | 同 |
| 多部件记录 | 29 | 29 |
| 最大部件数 | 6 | 6 |
| Z 顶点数 | 22,418 | 22,418 |
| Z 值全为 0.0 | true | true |
| NULL Z | 0 | 0 |

**Z 维验证语句（不是只看 ST_NDims）**：
```sql
SELECT count(*), bool_and(z=0.0), count(*) FILTER (WHERE z IS NULL)
FROM (SELECT ST_Z((dp).geom) AS z
      FROM t, ST_DumpPoints(sg_geom) AS dp) x;
→ 22418 | true | 0
```

**为什么这条重要**：Z 全为 0.0 是最容易掩盖问题的情形 ——
若 Z 丢失变成 NULL 或退化成 2D，只查 `ST_NDims=3` 的部分检查发现不了。
逐顶点取 `ST_Z` 才能确认。

---

## 六、环方向

**PostGIS 实测：`ST_GeomFromText` 不自动修正环方向。**

```
源顺时针环 → 入库 ST_IsPolygonCW = true
源逆时针环 → 入库 ST_IsPolygonCCW = true
两者 ST_Area 均为正（PostGIS 对 Polygon 的 ST_Area 恒非负）
```

**说明**：使用 `ST_BuildArea` 重建面时，**环方向被忽略**——
它按拓扑关系（奇偶规则 + 包含关系）判断哪个环是外环。
方向在 ESRI 中是分类标签，不是几何信息，因此忽略是正确的。

**代价**：重建后的面不保留 ESRI 的「外环/洞」方向标签。
需要原始环串语义时读 `sg_wkt`。

---

## 七、全量装载：未完成，且日志判定本身不可靠

**这一节给出的数字只用于说明「为什么不能用」，不构成任何完成度指标。**

```
设计对象数 : 657
日志已写行 : 464
日志记 OK  : 446
日志记 FAIL:  18
库内 harvard_* 表 : 459
```

### 7.1 【根因】`OK` 的判定条件不成立

`loadone.sh` 的三条执行语句是：

```bash
docker exec ... psql ... -f /tmp/ddl.sql  2>&1 | grep -v NOTICE | tail -1
docker exec ... psql ... -f /tmp/copy.sql 2>&1 | tail -2
docker exec ... psql ... -f /tmp/post.sql 2>&1 | tail -2
```

`loadall.sh` 的判定是：

```python
ok = r.returncode == 0 and "ERROR" not in r.stdout and "ERROR" not in r.stderr
```

**这里有三个独立的缺陷：**

**缺陷 1 —— 管道吞掉退出码。** 实测：
```
$ docker exec ... psql -c 'SELECT 1/0' 2>&1 | tail -1
ERROR:  division by zero
$ echo $?
0                    ← 整条管道返回 tail 的退出码
```
只有 `set -o pipefail` 下才是 1。`loadone.sh` 没有开 pipefail，
所以 **psql 失败时脚本退出码仍是 0**，`set -e` 形同虚设。

**缺陷 2 —— 只看最后 1～2 行。** 即使 psql 输出 `ERROR`，
`tail -1` 可能只留下 `NOTICE` 或空行，`"ERROR" not in r.stdout` 就成立。
COPY 失败时错误常出现在中段，被 `tail -2` 截掉。

**缺陷 3 —— 没有任何一步去确认表已建成。**
脚本从头到尾不查 `information_schema`，
「建表成功」这件事从未被验证过。

### 7.2 由此产生的实测反例

**「日志 OK 但库里没有表」2 个：**
```
374  f___fe79ddb1  geometry(MultiPolygon)   rec=71  OK   → 库中表数 = 0
375  f___38a9f254  geometry(MultiLineString) rec=72  OK   → 库中表数 = 0
```

**「日志 FAIL 但库里有表」11 个**（含已证实为误判的 `bad62dd5`）：
```
76ade101 70c98c22 35a5f2c7 d17bd5a6 97b54c9d 5cda6f8f   rec=32  GEOS 自交
419f88a1 19e61973                                        rec=69
bad62dd5                                                 rec=79  已证实完好
b1033b4a                                                 rec=82
333a619f                                                 rec=97
```

**因此 `OK` 与 `FAIL` 两个分类都不可靠 —— 它们记录的是脚本的返回码，
而返回码已被管道破坏。**

### 7.3 18 个 FAIL 的定性

**A. 已定性的真实失败（6 个）—— GEOS TopologyException**
```
76ade101  70c98c22  35a5f2c7  d17bd5a6  97b54c9d  5cda6f8f
lwgeom_buildarea: GEOS Error: TopologyException:
side location conflict at 115.30777018711885 10.174400091431627
```
`76ade101` 逐条执行 `ST_BuildArea` 定位到 **record 29** 自交，其余 31 条正常。

**B. 已证实的误判（1 个）—— bad62dd5**
```
日志 FAIL，但库中实测 rows=79 geom=79 parts=142 multipart=29 ndims=3/3
```
失败原因：`loadone.sh` 用短后缀匹配，旧版 `load.py` 匹配不到时 fallback 到
整个 657 清单，覆盖 `out/ddl.sql`；库中该表仍是小样本阶段建好的完好版本。

**C. 未定性（11 个）**
```
c09cf903  936abc8c  419f88a1  19e61973  b1033b4a  a6653fc0
333a619f  8ed50b7b  f6b38acd  9c43a786  4078bee7
```
报错形式为 `extra data after last expected column` / `missing data for column`，
错误 context 中的表名与日志行号不一致 —— **共用 `out/` 目录导致串文件**的特征。

---

## 八、为什么本盒结果不可作为基线

**五条独立原因，任一条都足以否定这批数据的可用性：**

```
① 日志 OK 判定不成立（管道吞退出码 + 只 tail 尾部 + 从不校验表已建成）
   → 「446 OK」这个数字是虚的
② 2 个 OK 对象库里没有表（fe79ddb1 / 38a9f254）
③ 11 个 FAIL 对象库里有表（含已证实完好的 bad62dd5）
   → FAIL 分类也不准
④ 并发污染：全量运行期间手动调用 loadone.sh，
   两者共用 work/out/ddl.sql / copy.tsv / copy.sql / post.sql，互相覆盖
⑤ load.py 在运行期间被修改，但已 fork 的 loadall 进程用的是旧版本，
   改动对进行中的装载不一定生效
```

**①②③ 是脚本缺陷，④⑤ 是操作与编排问题。这五条叠加后，
库中 459 张表没有任何一张能被证明「对应正确的源对象且装载完整」。**

**因此交付中不给出任何「装载完成率」「通过对象数」作为质量指标。**

### 责任划分（分开署名）

**a02 的责任：**
```
编排给出 25 分钟跑 657 个对象 —— 这是约束，不是许可
我看到 6 个 FAIL 时，可以停、报请指令
我实际做的是直接起 loadone 去试，没有先停全量
把「时间紧」当作「可以并发操作」的理由，是判断错误

另外：loadone.sh 的三条 psql 调用从一开始就没有 pipefail、
没有 exit code 检查、没有建表后校验 ——
这套脚本是我写的，缺陷在我。
```

**lead 的责任：**
```
给的时间盒在数学上不成立：
25 分钟 = 146 万条记录 + 657 张表 + 同时处置 4 类结构问题
```

**两者不冲突，都要记。**

---

## 九、方法教训

### 教训一：在「能不能」的问题上用估算代替实测

本盒犯了三次同类错误：

```
① 编码判定：先算成本（CJK 占比/往返判据），后才发现都不成立
② 环归属判定：估「需要 25 分钟自己实现环归属判定」
   实际 ST_BuildArea 直接做了，0 分钟
③ 本盒全程：算「全量装载需要 25 分钟」，
   但没有先做小样本验证整个链条就启动全量
```

**共同点：在「这个工具能不能做」的问题上，用推理代替一次几十秒的实测。**

### 教训二：共用可变状态时不能并发

`out/` 目录是单例状态，全量与手动调用共用。
在没有任何隔离机制的情况下并发，产物必然不可信。

**正确做法：每个对象用独立的工作目录（如 `out/<后缀>/`），
或用一个锁，或串行。** 本盒一个都没做。

### 教训三：管道会把失败变成成功

本盒装的 `loadone.sh` 写的是：

```bash
docker exec ... psql ... -f /tmp/copy.sql 2>&1 | tail -2
```

实测：
```
$ docker exec ... psql -c 'SELECT 1/0' 2>&1 | tail -1
ERROR:  division by zero
$ echo $?
0
```

**`set -e` 对管道无效，因为管道的退出码是最后一个命令（`tail`）的。
psql 报错、COPY 失败、UPDATE 崩溃，脚本一律返回 0。**

**这条比「共用 out 目录」更根本：即使完全串行、毫无并发，
这套脚本也会把失败记成成功。** 修法只有两条同时做：
```
set -o pipefail          让管道传播失败
建表/COPY/UPDATE 后显式查询 information_schema 与 count(*)，不靠返回码
```

### 教训四：一次失败的观察值必须能追溯到唯一原因

本盒 18 个 FAIL 中 11 个无法定性。
**不是分析能力不足，是因为产生这些失败的环境（共享 out/ 目录 + 管道吞退出码）
本身不可复现。**

### 教训五：Fallback 是危险的默认行为

`load.py` 原本写：
```python
contract = [c for c in contract if c["table"].endswith(which)]
# 匹配不到时 contract 不变 = 全部 657 个
```
「匹配不到就用全部」在测试时看似方便，在生产路径上就是
「以为装一个，实际装全部」。后来改为 `SystemExit`。

## 十、下盒的直接起点

```
0. 【前置】修 load 脚本，否则下盒任何数字都不可信：
   · loadone.sh 加 set -o pipefail
   · 三个阶段（建表/COPY/构建几何）各自检查退出码，不用 tail 吞掉
   · 建表后查 information_schema.tables，COPY 后查 count(*)，与源记录数比对
   · 每个对象用独立工作目录（out/<后缀>/），彻底消除共用状态
   · 后缀匹配不到时 SystemExit，不 fallback 到全量
1. 处置 ② Null Shape 6 条 —— 装属性 + sg_geom=NULL（规格已定）
2. 处置 ④ 零面积退化环 57 条 —— 同上，单独记类（规格已定）
3. 处置 ⑤ 自交环 6 对象 —— 逐记录构建，失败行置 NULL
   （先统计这 6 个对象各有多少条记录真正失败，见第 7 条 a）
4. ③ 多外环 Polygon —— 已确定 ST_BuildArea 路径，需在干净基线上验证
5. ① 多部件 LineString —— 22 对象改 MultiLineString，规格已定
6. 重建干净基线：清空实例、串行装载、每对象独立工作目录
7. 全量回读：
   a. 先对 6 个自交环对象逐记录跑 ST_BuildArea，数出真实失败记录数 N
   b. 断言 65 + N == count(*) WHERE sg_geom IS NULL
      （不是 == 71 或 72：前 65 条已确证，N 本盒未统计，只知 ≥7）
   c. 452 个 Polygon 的 ST_IsValid / ST_Area 总查
```

**第 7 条 b 的写法是有意为之：本盒曾把「6 个自交环对象」写成「6 条记录」，
据此推出总数 71。对象数不等于记录数，这个断言在下盒必须先测 N 再断言，
不能照抄一个数字。**

**五类问题的处置规格在本文件中已经定死，下盒不需要重新判定。**

**但第 0 条必须先做。本盒的根本教训是：装载脚本自己判断对错，
而它的判断机制（管道退出码 + 尾部输出匹配）是不成立的。
下盒必须让「是否装好」由一次独立的查询回答，而不是由装载脚本的返回码回答。**

---

## 十一、证据文件

```
_in/contract-657.json    657 对象完整合同（2,690,597 B）
_in/parts-scan.json      470 对象的逐记录部件分布
_in/cw-count.json        267 个 Polygon 对象的 CW>1 逐记录位置
_in/degenerate.json      57 条零面积退化环
_in/loadall.log          全量装载日志（提交时快照 458 行；该进程在提交后继续运行至 484 行，
                        旧快照不代表最终状态；且如 §7 所述，其中 OK 行均不可作为装载成功证据）
_in/failed.txt           18 个失败对象清单

tools/shpdb.py           shapefile 记录读取 + WKT 生成（含 Z/M、多部件）
tools/load.py            单对象装载（COPY → 几何构建）
tools/loadone.sh         单对象装载编排
tools/loadall.sh         全量编排（失败记录并跳过）
tools/verify.py          逐顶点回读验证
tools/cwcount.py         顺时针环数统计
tools/overlap.py         壳对几何关系统计
tools/degen.py           零面积退化环检测
tools/nullcheck.py       Null Shape 与 parts=0 分类计数
tools/readback.sh        装载后总查
```

### 隔离实例

```
容器   : xrg-iso-spatial-pg
容器Id : 13c7d0d092b23a5d9399e30c8ec87d806ca9c4d64f1805aa2a50e31747b14ff4
镜像   : pg32b-full:18-pgdg
端口   : 127.0.0.1:5443
PostGIS: 3.6.4
数据   : --tmpfs /var/lib/postgresql size=6g
```

**该实例中现有 452 张表，其内容不可作为基线，下盒应从清空后的干净状态重来。**
