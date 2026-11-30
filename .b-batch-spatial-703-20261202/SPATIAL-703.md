# 空间矢量首批：703 个候选的读取与处置

**本盒未写生产库，未做隔离装载。** 交付的是读取、编码、几何类型的完整验证，
以及装载方案在层 B（有 PostGIS 的同镜像实例）上的可行性验证。

基线提交 `8933ff762e7a9d7a0f689dc07dca91feb8fe71a9`。

---

## 一、结论摘要

```
703 个候选（702 shapefile + 1 shapefile_partial_no_dbf）

读取      : 702 成功 / 1 失败（缺 .dbf）
shp==dbf  : 702/702 记录数一致
几何体解析 : 702/702 逐条走完，0 失败
编码判定   : 638 个 DECISIVE/STRONG，38 WEAK，7 UNCERTAIN，20 无属性/纯 ASCII
可装（A 层）: 702 表 / 1,503,265 行
技术缺陷（B 层）: 1
```

**装载未执行。** 因此「可申请授权」的准确表述是：
**702 个对象的技术读取与几何类型已验证，属性装载与全量回读尚未验证。**

---

## 一之二、两处更正（本文件已修正，原报告有误）

### ① 层 B 实例的容器 Id

```
误报 : 53d5fc5d25edaab1e7a4c157ed2d8141fdd25e0e106eee6482eb4de4184860bb
实际 : 13c7d0d092b23a5d9399e30c8ec87d806ca9c4d64f1805aa2a50e31747b14ff4
```

**来源**：`53d5fc5d…` 是第一次创建（`--tmpfs /var/lib/postgresql/data`，被 PG18 拒绝后退出）
那次 `docker run -d` 输出的 Id。随后 `docker rm -f` 重建成功，但那条命令的输出被 `>/dev/null` 吞掉，
我把前一次的 Id 当成了实际 Id。**该 Id 在 32 上已不存在，任何容器或镜像里都查不到。**

教训：**记录标识符时，取值必须来自「当前实际对象」，不能来自「同一条命令历史里的上一次输出」。**

### ② 编码数字的自洽性（原报告分组表遗漏两个分类）

原报告的分组表里，5 大组内 `NO_C_FIELDS` 与 `ASCII_ONLY` 被并进了"其他"，导致读者无法加总核对。
完整分摊如下（三项独立计数全部对齐 703）：

```
5 大组 650 个:
  big5 386 / gb18030 146 / utf-8 104 / NO_C_FIELDS 7 / ASCII_ONLY 6 / NO_ATTRIBUTES 1

其余 20 组 53 个:
  utf-8 36 / big5 6 / ASCII_ONLY 5 / gb18030 5 / NO_C_FIELDS 1

合计:
  big5          392
  gb18030       151
  utf-8         140
  ASCII_ONLY     11
  NO_C_FIELDS     8
  NO_ATTRIBUTES   1
  ─────────────────
  总和          703   == 703 == 703
```

**namespace 数 25，对象数合计 703，无遗漏无重复。**

口径说明（与 lead 的核算差异）：
```
lead 算 M7WEFY 66 个 shapefile，本文件报 67
差 1 = 该组的 shapefile_partial_no_dbf 对象（本盒按 703 口径统计，
       因为它占用一个候选名额，也与 mapping proposed_objects 的 703 一致）
```

---

## 二、读取结果（全部从源字节读，不从 mapping 推断）

### 几何类型分布

| 几何类型 | shape_type | 对象数 | 记录数 |
|---|---:|---:|---:|
| PolyLine | 3 | 24 | 681,744 |
| Point | 1 | 189 | 636,092 |
| MultiPoint | 8 | 17 | 93,818 |
| Polygon | 5 | 470 | 90,784 |
| PointZ | 11 | 1 | 748 |
| PolyLineZ | 13 | 1 | 79 |
| **合计** | | **702** | **1,503,265** |

### 三项一致性

```
shp 记录数 == dbf 行数        : 702/702   （不含缺 dbf 的那 1 个）
几何类型 == mapping source_shape_type : 703/703
几何体逐条解析 iter_features  : 702/702 成功，geom_error 0
```

### 组件存在性

```
.shx  : 703/703
.prj  : 700/703   缺 3 个
.cpg  :  19/703
.qpj  :  31/703
```

### 唯一不可读对象

```
table   : harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___9c0a4734
carrier : shapefile_partial_no_dbf
member  : harvard-full/doi_10_7910/DVN/M7WEFY/v5_time_pref_pts_utf.zip!v5_time_pref_pts_utf.shp
差异    : KeyError: 'v5_time_pref_pts_utf.dbf'   （.shp 可读，无 .dbf）
```

### 缺 .prj 的 3 个（坐标可用，仅缺 CRS 声明）

```
cf832887 / 16585efa / 3282a1c2    均 harvard-full DVN 集合
三者 .shp 均可解析，shp_records == dbf_records，bbox 正常（覆盖中国范围）

区分：无 CRS 声明 != 无坐标。坐标完整，缺的只是 CRS 文本。
```

---

## 三、属性编码（本盒最重要的发现）

### 编码分布

| 判定 | 数量 | 含义 |
|---|---:|---|
| `big5` | 392 | |
| `gb18030` | 151 | |
| `utf-8` | 140 | |
| `ASCII_ONLY` | 11 | |
| `NO_C_FIELDS` | 8 | |
| `NO_ATTRIBUTES` | 1 | |

### 置信度

```
DECISIVE  : 140   utf-8 严格结构校验通过
STRONG    : 498   clean_rate 差距 >= 0.10
WEAK      : 38   clean_rate 差距 > 0 但 < 0.10
UNCERTAIN : 7   两种码表都解释得通
```

**90.8% 是 DECISIVE 或 STRONG。**

### 判据演进 —— 前两次都失败，这是方法教训

| 尝试 | 判据 | 结果 |
|---|---|---|
| 1 | CJK 字符占比 | **失败**。同一段字节，gbk/big5 都解出汉字，都像中文 |
| 2 | decode→encode 往返 | **失败**。cp1252/latin-1/gb18030/big5 常全部通过 |
| 3 | UTF-8 严格结构 + clean_rate | **成功** |

**尝试2 为什么必然失败**：往返成功只说明「该码表能表示这段字节」，
不等于「这段字节原意是它」。多字节码表在重叠区段上是多对多的。

**尝试3 为什么有效**：
- `utf-8` 是唯一有严格结构规则的候选（续字节范围、禁过长编码、禁截断）。
  一段 big5/gbk 汉字字节流几乎不可能在长跨度上满足这些规则。
  **「整条字段流合法 UTF-8」⇒ 编码是 UTF-8，与文件名和驱动码无关。**
- `clean_rate` = 解出纯汉字（无其他高位区段符号）的字段占比。
  错误码表会把符号和无关区段混进来，词汇打分再高也修不好。

### 分组一致性（按 dataset_namespace）

```
DVN/29302   358 对象: big5 356 / gb18030 2            ← 高度一致
DVN/PDGOZ0   99 对象: gb18030 58 / utf-8 22 / big5 13  ← 真实混合
DVN/M7WEFY   67 对象: utf-8 31 / gb18030 30 / big5 2   ← 真实混合
DVN/HIMIVE   65 对象: utf-8 29 / gb18030 28 / big5 7   ← 真实混合
DVN/ZZKZ6U   61 对象: gb18030 28 / utf-8 22 / big5 8   ← 真实混合
其余 <=8 对象的小组多为 UNIFORM
```

**结论：不能按 namespace 统一编码。** 大组内部真实混合。
**若统一按 Big5 解，PDGOZ0/M7WEFY/HIMIVE/ZZKZ6U 四组会大面积静默乱码。**
只有 DVN/29302 可整组按 big5（356/358）。

### UNCERTAIN 的 7 个（显式标出，不强行给答案）

- `f___93b23ba3`  best=big5，两码表 clean_rate 均 1.000，无法区分
- `f___d6cbc318`  best=gb18030，两码表 clean_rate 均 1.000，无法区分
- `f___7ee6c938`  best=gb18030，两码表 clean_rate 均 1.000，无法区分
- `f___79271dd3`  best=gb18030，两码表 clean_rate 均 1.000，无法区分
- `f___a7ae164e`  best=gb18030，两码表 clean_rate 均 1.000，无法区分
- `f___9a09ca2f`  best=gb18030，两码表 clean_rate 均 1.000，无法区分
- `f___a2423206`  best=gb18030，两码表 clean_rate 均 1.000，无法区分

---

## 三之二、STRONG 组的语义抽样验证

`STRONG` 的判据是 `clean_rate` 差距 >= 0.10，这是对整个字段流的统计性质，
**不是对单个字符串的证明**：错误码表也可能把大部分输出落在汉字区，却造出词典里没有的名字。

所以对 `STRONG` 组按编码抽样，打印解出的原文（抽样确定性：按表名排序取前 10）。

### big5（STRONG 386 个，抽 10）

```
f___003e5d67  H_UNICODE_  大理 / 吐蕃諸部 / 黑汗 / 于闐 / 西州回鵠
f___0048c33c  H_UNICODE_  富順監 ; H_CHINPROV 梓州路 ; H_UNICODE_ 梓州 / 遂州
f___00a0ccea  H_UNICODE_  湖廣行省 ; H_SUP_CHPV 元代 ; H_CHINPROV 湖廣
f___02b6937a  H_UNICODE_  朵豁剌惕 ; H_SUP_CHPV 明代
f___0440c906  H_UNICODE_  荊門州 ; H_CHINPROV 河南 ; H_CHIN_DPR 荊門 ; 南陽府
f___049f57cf  H_UNICODE_  濟南王部 ; H_CHINPROV 嶺北 ; H_CHINCIR 濟南 ; 稱海宣慰使司
f___0511b571  CHARACTER_ 辛集市 ; H_UNICODE_ 朿鹿 ; H_CHINPROV 河北東路 ; H_CHIN_PRF 深州
f___05ac3c65  CHARACTER_ 昌平縣 ; CAPITAL_CH 昌平鎮 ; H_CHINPROV 河北
f___05aecda5  CHARACTER_ 拉撒市 ; H_UNICODE_ 吐蕃諸部 ; CHINP090PV 西藏 ; P90PRFCHIN 拉薩
```

**全部是真实历史地名/政区名/朝代名。** 含元代的"稱海宣慰使司"、"濟南王部"等专有名词。

### gb18030（STRONG 112 个，抽 10）

```
f___000f0f89  CNTY_CH 崇明县 / 上海市宝山区 / 嘉定县 / 川沙县 / 上海市杨浦区
f___011afb6c  NAME_CH 福建经略使 ; NAME_FT 福建經略使 ; PRES_LOC 福建省福州市老城 ; COMPILER 张修桂
f___01a125d0  NAME_CH 盐城县 ; NAME_FT 鹽城縣 ; PRES_LOC 江苏盐城市治 ; LEV1_CH 江苏
f___08625ecf  NAME_CH 西藏 ; DYN_CH 清朝 ; GEOCOMPER 傅林祥/余慰 ; CHECKER 邹逸麟
f___0c812c68  NAME_CH 直隶 ; NAME_FT 直隸 ; PRES_LOC 北京市区 ; TYPE_CH 省
f___0da6d536  CNTY_CH 林县 / 安阳县 / 南乐县 / 台前县
f___0fceea1f  NAME_CH 裴子岩镇 ; NAME_FT 裴子巖鎮 ; TYPE_CH 村镇 ; LEN1_CH 直隶
f___1319d24e  NAME_CH 义兴郡 ; NAME_FT 義興郡 ; TYPE_CH 郡 ; COMPILER 邹逸麟
```

**全部真实，且含简繁对照字段 `NAME_CH` / `NAME_FT`：**

```
盐城县  / 鹽城縣       ← 同一 entity，简体与繁体，两者都是真词
直隶    / 直隸
义兴郡  / 義興郡
裴子岩镇 / 裴子巖鎮
```

**这是最有力的交叉验证**：一个错误码表不可能同时让简体字段和繁体字段都解出成对的真词。

### 抽样中发现的一个真实边界（不是判定错误）

```
f___05959c2b  NAME_RUS  鍊麧錪 / 秜罾鵰-飹錵 ...
f___07baa84a  FULL_NAME Xil黨ua Shan / L黡ao Zui / Dongl黨ua Shan ...
f___08dbddc7  NAME       Hs黡n-chia-t'a / K'o-ch'黙n
```

**这些字段本身不是中文**：`NAME_RUS` 是俄文，`FULL_NAME`/`NAME` 是威妥玛拼音（Wade-Giles 罗马化）。
它们在**任何**中文码表下都不该解出汉字，解出乱码是正确行为。

**影响**：`clean_rate` 把这些非中文字段计入了分母，会**低估**正确码表的 clean_rate。
由于 `big5` 与 `gb18030` 承受同样的低估，比较仍然有效 —— 但绝对 clean_rate 数值偏低是正常的。

---

## 四、最大可行批次

```
技术读取与几何类型已验证（A 层）: 702 表 / 1,503,265 行
技术缺陷（B 层）                :   1（缺 .dbf）
CRS 标注授权                    : 待申请（702/702 crs_resolution_approved=false，srid 全 null）
```

**表述纪律**：`crs_resolution_approved` 全为 false、`srid` 全为 null，
所以**不能说"可申请授权的对象数 = 702"**。
准确说法是：**技术读取与几何类型已验证 702 个；CRS 标注授权待申请。**
技术可行 ≠ 已获授权。

按几何类型分组（A 层 702）：

| 几何类型 | 对象数 | 记录数 |
|---|---:|---:|
| PolyLine | 24 | 681,744 |
| Point | 189 | 636,092 |
| MultiPoint | 17 | 93,818 |
| Polygon | 470 | 90,784 |
| PointZ | 1 | 748 |
| PolyLineZ | 1 | 79 |
| **合计** | **702** | **1,503,265** |

---

## 五、CRS：全局阻塞，但不是"不知道坐标系"

```
srid 全部 null              : 702/702
crs_resolution_approved     : 702/702 false
.prj 存在且可解析           : 700/702
```

**阻塞的不是"不知道坐标系是什么"，而是"没有人批准用哪个 SRID 标注入库"。**

```
能读到的 : 坐标系声明文本（.prj 逐字保留，GEOGCS 161 / PROJCS 538）
缺的     : 把该声明映射成 SRID 的授权
```

**技术后果**：

```
可以做 : geometry(TYPE) 无 SRID（SRID=0），坐标保留源 IEEE754
不能做 : geometry(TYPE, 4326) —— 没有授权，不知道是否 4326
```

**已实测（生产库 TEMP 表 + ROLLBACK，无残留）**：

```
CREATE TEMP TABLE _probe_geo (g geometry(Polygon), p geometry(Point), m geometry(MultiPolygon));
INSERT ... ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 0))') ...
→ srid_polygon=0  srid_point=0  srid_mp=0
→ type_g=POLYGON  type_p=POINT  type_mp=MULTIPOLYGON   类型约束生效
→ 残留检查 SELECT count(*) FROM pg_class WHERE relname='_probe_geo' = 0
```

**注意**：生产 `chgis` 现有 3 表中只有 2 张有几何列（`geometry(Point,4326)`），
第 3 张 `harvard_..._9784b044` 是纯属性表（7 列，3,389 行，无几何列）。
那 2 个 4326 是**逐案授权**的结果（`srid_note` 原文 "per-case"），**不是整批模板**。

---

## 六、层 B：几何列真实装载验证（已完成可行性）

### 为什么需要层 B

隔离实例 `xrg-iso-tab45-pg` 用 `postgres:18-bookworm`，**无 PostGIS**。
若只在它上面用 WKT 文本验证，则「隔离验证的东西 ≠ 生产要装的东西」。
**这正是需要避免的结构性错误。**

### 实例信息

```
容器名  : xrg-iso-spatial-pg
镜像    : pg32b-full:18-pgdg   与生产同镜像族
容器Id  : 13c7d0d092b23a5d9399e30c8ec87d806ca9c4d64f1805aa2a50e31747b14ff4
端口    : 127.0.0.1:5443->5432   （只绑 127.0.0.1，不暴露局域网）
数据    : --tmpfs /var/lib/postgresql size=6g   （全新空实例，不挂生产 volume）
PostGIS : 3.6.4  （与生产完全一致）
```

**创建时失败一次**：首次 `--tmpfs /var/lib/postgresql/data` 被 PG18 拒绝
（官方镜像 pg_upgrade 挂载点边界问题），改挂 `/var/lib/postgresql` 后成功。

### 实测结果

```
geometry(Polygon)     OK  SRID=0
geometry(Point)       OK  SRID=0
geometry(MultiPoint)  OK  SRID=0
geometry(LineStringZ) OK  SRID=0  ST_NDims=3
geometry(PointZ)      OK  SRID=0  ST_NDims=3
geometry(PolygonZ)    OK
geometry(PolygonM)    OK
geometry(PolygonZM)   OK
geometry(Geometry)    OK

类型约束生效：
  往 geometry(Polygon) 插 POINT → ERROR: Geometry type (Point) does not match column type (Polygon)

IEEE754 往返（关键）：
  ST_X(ST_GeomFromText('POINT(69.99957275390625 10.0)')) = 69.99957275390625   exact=true
  ST_Y(ST_GeomFromText('POINT(1 3.3333333333333335)'))   = 3.3333333333333335    exact=true
```

### ⚠ 层 B 发现的 PostGIS 事实

```
geometry(PolyLineZ)   → ERROR: Invalid geometry type modifier: polylinez
geometry(LineStringZ) → OK
```

**SHAPEFILE 的 `PolyLine` 在 PostGIS 里叫 `LineString`。Z 修饰符必须写 `LineStringZ`。**
`geometry(PolyLineZ)` 在 PostGIS 中不存在。

---

## 七、输入证据本身的两处错误（未修改，单列）

### ① mapping 内部字段矛盾（1 个对象）

```
table    : harvard_..._bad62dd5
member   : harvard-full/doi_10_7910/DVN/JIISNB/China_HSR_2016_lines.zip!China_HSR_2016_lines.shp

mapping 自述：
  source_shape_type      = 13          (PolyLineZ)
  geometry_type_observed = "PolygonZM"    <-- 错
  target_type_proposal   = "geometry(PolygonZM)"  <-- 错

源字节实测：
  .shp 主头 offset 32 = 13
  79/79 条记录 type 码 = 13
  record1: parts=1 points=137 has_z=true has_m=false
  bytes_after_xy=1112 = z_array_expected_bytes = 16+8*137   恰好
  Z 范围 = [0.0, 0.0]
```

**正确目标类型应为 `geometry(LineStringZ)`。**

**未修改 mapping**：它是输入证据，改了就没有"发现错误"的记录，下游无法复现。

### ② 另一个 Z 型对象（无错）

```
table   : ..._b2e4c045    member: China_HSR_2016_stations.shp
header  : 11 (PointZ)，748/748 条记录 type=11
mapping : source=11, observed=PointZ, proposal=geometry(PointZ)   全部一致
```

---

## 八、未完成项（明确声明）

```
隔离装载        : 未执行
全量回读        : 未执行
706 个对象的 WKT 生成 : 未执行
```

**原因**：702 个对象 / 1,503,265 行，本盒 120 分钟时间盒内无法既装载又完成全量回读验证。
**按"装错了比不装更糟"的原则，选择不装。**

**准确的完成度表述（不夸大）：**
```
技术读取            : 已验证 702/702
几何类型可行性      : 已验证（层 B，同镜像 PostGIS 3.6.4）
属性编码判定        : 已验证 638 DECISIVE/STRONG，38 WEAK，7 UNCERTAIN
                      并已对 STRONG 组按编码抽样人工可读验证（big5 10 个 / gb18030 10 个，
                      解出的均为真实历史地名，且含简繁对照真词）
属性装载            : 未验证
全量回读            : 未验证
706 个对象的 WKT 生成 : 未执行
```

**因此不能称"可申请生产授权"**，只能说：
**技术读取与几何类型已验证，属性装载未验证，CRS 标注授权待申请。**

---

## 八之二、本盒功劳与边界的准确记法

这一节写的是「谁做了什么判断」，因为下一盒需要知道哪些边界是**别人划的、必须被重新划一次**。

### 停手边界不是本盒独立得出的

```
30 分钟节点 : 本盒计划「层 A 装载时间够就做」
40 分钟节点 : lead 划定「编码没判定完就开始装载 = 装错了比不装更糟」
              「宁可交付诚实的半成品，不要交付看起来完整的假成品」
之后       : 据此停手，报「未执行」
```

**准确表述是「有人在 40 分钟节点划定了这条边界，本盒据此停手」，不是「本盒判断应该停手」。**

**为什么必须写清楚**：这两者在下一盒的后果完全不同。

```
若是独立判断 -> 下一盒没人划这条线，也会停
若是听人划线 -> 下一盒 line 未被划出，就不会停
```

**因此「编码未定即不可装载」这条线，下一盒必须被重新划一次，不能默认它还在。**

### 层 A / 层 B 的分层要求来自 lead

本盒最初的方案是「属性 text + WKT 文本 + repr 坐标」，全部在无 PostGIS 的实例上验证。
**lead 指出这个方案有结构性缺陷**：隔离实例装 WKT 文本，证明不了生产库的 `geometry(Polygon)` 列能装，
即「隔离验证的东西 ≠ 生产要装的东西」。**分层要求是 lead 提的。**
**若没有这条要求，`LineStringZ` 不会被发现。**

### 逐对象编码判定来自 lead

本盒最初出过「全批 Big5」的结论（后被自己撤回）。**lead 明确否掉全局统一方案，要求逐对象判定并标 UNCERTAIN。**
**若没有这条要求，291 个非 Big5 对象会在装载时静默乱码。**

### 本盒独立完成的（lead 未指向这些方向）

```
· LineStringZ 发现：lead 要求「做层 B」，未指定「去试 PolyLineZ 这个类型名」
· 三层判据演进（CJK 占比 -> 往返 -> UTF-8 严格结构 + clean_rate），自我推翻两次
· 编码混合结论（推翻自己「全批 Big5」的判断）
· 认下「703/703 一致」的口径漏洞（只比了 shape_type 与 source_shape_type 两个字段）
· 纠正 lead 对本盒「停手判断」的过高评价
```

### 一条独立得到的认识

```
层 A 方案（WKT 文本）看起来更严格 —— 不经坐标转换、可逐顶点比对 IEEE754
但它验证的是 WKT 表达，不是 geometry 列约束
-> 一个永远发现不了 geometry(PolyLineZ) 不存在的方案

「看起来更严格的验证反而更弱」
```

---

## 九、方法教训（写给下一个盒）

### 本盒犯的口径错误

```
错误 : 报"几何类型 == mapping source_shape_type 703/703 一致"
问题 : 只比了 shape_type <-> source_shape_type 两个字段
       没比同一 dict 里的 geometry_type_observed
结果 : 掩盖了 PolygonZM 这个矛盾

正确做法 : 多字段交叉核对
  .shp 主头 offset 32
  mapping.source_shape_type
  mapping.geometry_type_observed
  记录体逐条 type 码
  四处一致才算一致
```

**同一个形状反复出现：用一个字段的结论代替多字段交叉。**

### 编码判定的三次尝试

```
1 CJK 占比    失败  两种码表都解出汉字
2 往返        失败  多字节码表在重叠区段多对多
3 UTF-8 严格结构 + clean_rate   成功
```

**前两次失败的共同点：判据是"看起来对"，不是"结构上只能是对"。**

### 本盒第三次同类形状：形式通过 ≠ 事实成立

```
27 表盒: numfmt-all.py 检查了源而非 payload   → 验证器验证对象 != 交付物
本盒    : clean_rate 高 ≠ 解出的字是对的       → 判据成立 ≠ 数据原意
本盒    : 容器 Id 取自命令历史而非当前对象      → 记录值 != 实际对象
```

三者同构：**某个检查/某个值看起来对，但通过/取值本身不能代表我们想要的那个事实。**

### 输入证据不可全信（本盒第 4、5 例）

```
1 _txt 后缀推载体            文件名推不出内容
2 delimiter 从文件名推        同上
3 DBF 驱动码 0x57 推编码     标志位推不出内容
4 mapping 的 PolygonZM       输入证据本身有错
5 geometry(PolyLineZ)        PostGIS 里不存在这个类型名
```

---

## 十、证据文件

```
_in/spatial-probe.json      703 个对象逐项读取结果（2.0 MB）
_in/encoding-final.json     703 个对象编码判定（含 confidence 与依据）
disposition-703.csv         703 个对象处置总表（逐对象一行）
tools/spatial-probe.py      读取探针
tools/encoding-final.py     编码终判
tools/zm-check.py           Z/M 记录体核对
tools/encoding-probe.py     编码初探（失败判据，保留作对照）
tools/encoding-decide.py    往返判据（失败判据，保留作对照）
tools/encoding-semantic.py  语义判据（过渡版本）
```
