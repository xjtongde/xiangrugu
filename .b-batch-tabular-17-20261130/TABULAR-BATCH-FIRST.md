# 普通表格首批（tabular / block2）隔离构建与装载报告

- 基线提交：`dd72702072b2383df04f171e0a3ee004ed5e1974`（分支 `dsh/p01-real-prep-20261113`）
- 本盒范围：**17 个对象** = block2 独立 TSV/CSV **12 个** + retained 已命名 `.tab` **5 个**
- **本盒不写生产库。** 装载全部落在新建隔离实例 `xrg-iso-tab17-pg`。
- 生产库核对：`pg32b/xiangrugu` schema `cbdb` 装载前后均为 **78 张表**，未被触碰。

---

## 一、范围是怎么定下来的（结论先给）

`tabular/object-mapping.json` 的 `proposed_objects` 共 **170** 条，每条自带 `carrier`：

| carrier | 数量 |
|---|---|
| tsv | 132 |
| csv | 7 |
| xls | 15 |
| xlsx | 13 |
| ods | 3 |

`carrier ∈ {tsv, csv}` 共 **139**。**但 139 不能直接当"普通表格"收**——其中 127 个的源是
shapefile / MapInfo 包内的附属成员，与几何强绑定，不能脱离几何单独入库。

按 zip 内**实际成员路径**（`source_file_or_chain` 的 `!` 之后部分）机械分类：

```
170 = AUX_SPATIAL 131  +  STANDALONE 39
AUX_SPATIAL: shapefiles/ 65 + mapinfo/ 66
STANDALONE : tsv 6 + csv 6 + xls 11 + ods 3 + xlsx 13 = 39
```

**本批 = STANDALONE 中载体为 tsv/csv 的 12 个** + retained 的 5 个 `.tab`。

判定依据（两侧样本）：

```
几何附属：shapefiles/chgis_tmpl_pts_utf.ZIP/CHGIS_TMPL_28apr.xls   ← 紧随 .shp/.dbf
          mapinfo/v3_1911_cnty_pgn_PRC.ZIP/v3_1911_cnty_pgn.txt
属性表  ：KML/ChinaW_KML_utf.zip/ChinaW.Master.Beta.csv            ← KML 包内属性表，无几何
```

`KML/` 前缀不能一律当几何附属：KML 包内是属性表。第一版按 `shapefiles/|mapinfo/|kml/` 分类
得到 138/32，与权威 131/39 不符，差异正是这 2 个 KML 成员；修正规则（只把 `shapefiles/`、
`mapinfo/` 记为附属）后与 131 + 39 完全一致。

`carrier` **不能**作为格式依据：132 个标 `tsv` 的对象里 `delimiter=','` 有 126 个，
`tib19pdb_orig.txt` 就是 `carrier=tsv` 但实际分隔符为 `,`。本批一律**按源字节实测**分隔符。

---

## 二、17 个对象固定清单（源路径 + sha256 + 实测编码）

源一律取**版本化快照** `/opt/mydocker/xiangrugu/data/imports/usedata/2026-10-07-bootstrap`。
`roots.yaml` 明确要求「核实来源后复制到项目版本化快照，独立校验清单及摘要；**不建立源临时挂载**」，
故未对权威源做任何临时挂载。

### 2.1 block2 独立 TSV/CSV 12 个

| # | 源（zip 内成员） | 字节 | 实测分隔符 | 实测编码 | BOM | 行数 | 列数 |
|---|---|---|---|---|---|---|---|
| 1 | `KML/ChinaW_KML_utf.zip/ChinaW.Master.Beta.csv` | 1,216,908 | `,` | **gb18030** | 无 | 2,403 | 159 |
| 2 | `KML/ChinaW_KML_utf.zip/ChinaWBeta.Field.Definitions.txt` | 17,580 | `\t` | **utf-16** | **有** | 159 | 7 |
| 3 | `MajorChinaPeriods_Lex_2015-12-21.csv` | 6,816 | `,` | utf-8 | 无 | 52 | 13 |
| 4 | `MingGarrisonsSheet_29jan08.csv` | 30,473 | `,` | utf-8 | 无 | 375 | 11 |
| 5 | `Tibet_twns_2009_utf8.csv` | 129,897 | `,` | utf-8 | 无 | 933 | 13 |
| 6 | `china_chron/china_chron.txt` | 82,206 | `\t` | utf-8 | 无 | 676 | 20 |
| 7 | `hist_sites.csv` | 3,515 | `,` | utf-8 | 无 | 82 | 5 |
| 8 | `ngia_dsg_codes_2017-03-15.csv` | 90,601 | `,` | utf-8 | **有** | 631 | 6 |
| 9 | `nima_feat_desig.txt` | 12,742 | `\t` | utf-8 | 无 | 641 | 8 |
| 10 | `tan_GBK_names1.txt` | 803,708 | `\t` | **gb18030** | 无 | 36,780 | 5 |
| 11 | `tan_GBK_names2.txt` | 872,297 | `\t` | **gb18030** | 无 | 38,500 | 5 |
| 12 | `tib19pdb_orig.txt` | 90,558 | `,` | **cp1251** | 无 | 555 | 20 |

编码分布：utf-8 **7** / gb18030 **3** / utf-16 **1** / cp1251 **1**——四套编码全覆盖。

### 2.2 retained 已命名 `.tab` 5 个

`naming-draft.json` 的 `retained` 中 `kind=tabular_object` 的 5 个，`action=RETAIN_UNCHANGED`，
`disposition-ledger-fa28a878-20261126.json` 中 `disposition=IMPORT`、`explained=true`。

| # | 源路径 | 字节 | 行数 | 列数 | BOM | 编码 |
|---|---|---|---|---|---|---|
| 13 | `harvard/tab/ACADEMY_Data.tab` | 714,962 | 2,957 | 54 | **有** | utf-8 |
| 14 | `harvard/tab/Index_of_the_Complete_Prose_of_the_Yuan_Dynasty_vol_1-60.tab` | 2,619,410 | 40,199 | 5 | **有** | utf-8 |
| 15 | `harvard/tab/writings of the 19c missionaries in China.tab` | 193,811 | 1,033 | 11 | 无 | utf-8 |
| 16 | `harvard-full/doi_10_7910/DVN/MI56KU/2001_Shanghai_0_INDEX_OF_PRESENTATIONS.tab` | 3,727 | 29 | 7 | 无 | utf-8 |
| 17 | `harvard-full/doi_10_7910/DVN/SK7KGK/GB_91_HZ_040201_UTF8.tab` | 137,961 | 3,389 | 6 | 无 | utf-8 |

**BOM 逐文件判断**：5 个 `.tab` 里只有前 2 个带 UTF-8 BOM，其余 3 个没有。
按扩展名统一假设 BOM 会让首列名带上 `\ufeff`，本批逐文件实测后再剥离。

完整 sha256 见契约 `artifacts/contract-tabular-17.json`（sha256
`31ac2da92f997aabab1c5d5833a3bdfd7e2708067cc6671988738fb58300c807`，72,044 字节）。

---

## 三、编码判定：不采信元数据

### 3.1 `latin-1` 在语义上等于「未判定」

`tabular/object-mapping.json` 把 `tib19pdb_orig.txt` 标为 `encoding_strict_ok="latin-1"`。
**latin-1 能解码任意字节序列，因此它永远不会失败，也就永远不提供信息**——它是兜底结果，不是探测结果。

全文件硬证据：

```
bytes=90,558   高字节(>=0x80)=7,348   cyrillic_chars(cp1251)=7,348   ← 完全相等
gb18030 在字节 231 失败: b'0,1,34,34,\xe1\xe5\xe7 \xe8\xec\xe5\xed\xe8,,no name,...'
```

同一位置四种候选解码对比：

| 编码 | 结果 | 判读 |
|---|---|---|
| **cp1251** | `без имени` | 俄语「无名」，与紧随的 `no name` 逐词对应 |
| koi8-r | `АЕГ ХЛЕМХ` | 乱码 |
| iso8859-5 | `схч шьхэш` | 乱码 |
| cp1252 / latin-1 | `áåç èìåíè` | 乱码 |

行内中外对照（俄/英成对）：

```
Пен  ↔ Pen         Пенъ ↔ Pen
Ман-дон-зар-па ↔ Lon-don-zar-pa
без имени    ↔ no name
```

**判定：真实编码为 CP1251。** 装载后端到端复核：

```
select count(*) from harv.tib19pdb_orig_txt where c5_name_rus ~ '[А-Яа-я]'  ->  555
（表总行数 555，即全部含西里尔字母行均可读，无乱码残留）
```

样本：`без имени`、`Цза-ра-ла`、`Ман-дон-зар-па`。

### 3.2 「能解码」不等于「是那个编码」

`nima_feat_desig.txt` 与 `ngia_dsg_codes_2017-03-15.csv` 的 `gb18030` 也返回 OK，但两者内容几乎全 ASCII，
而 gb18030 是 ASCII 超集，必然通过。判定时以语义可读性与字符区统计为准，不以"没报错"为准。

`tan_GBK_names1/2.txt` 的 gb18030 佐证：

```
tan_GBK_names1.txt  chars=565,383  cjk=238,213 (42.1%)  样本='也儿的石河\t元朝\t水\t7\t3'
tan_GBK_names2.txt  chars=607,763  cjk=264,365 (43.5%)  样本='临济\t秦朝\t地名\t2\t7'
```

中文地名／朝代／类型通顺，不是"能解码但乱码"。

### 3.3 utf-16 必须先剥 BOM 再判编码

`ChinaWBeta.Field.Definitions.txt` 首字节 `ff fe`。若不先识别 BOM 而直接对整串试解码，
`utf-8` 在 7120 处失败、`gb18030` 反而通过——会被误判成 gb18030。
本批做法：先按 BOM 定型（`ef bb bf`→utf-8；`ff fe`/`fe ff`→utf-16），再从剩余字节判定。

---

## 四、装载链的四条硬约束（全部实测复验）

新建的 tabular 链不是重踩旧坑的理由。四条约束逐条落地并有独立探针证据。

### 4.1 NULL 与空串必须可区分（B3）

`psql -tA --csv` 会把 SQL NULL 与 `''` 渲染成同一个空字段，这一条曾把空 `c_notes` 静默变成 NULL。
本链运输方式：库内 `encode(convert_to(j::text,'UTF8'),'base64')`，按物理行剥 psql 软换行后 `json.loads`。
JSON 中 `null` / `""` / 字符串 / 整数四类保持互异。

**实现中遇到并解决的两个真实上限：**

1. `json_build_array(...)` **最多 100 个参数**，而 `ChinaW.Master.Beta.csv` 有 **159 列**，直接
   `ERROR: cannot pass more than 100 arguments to a function`。
2. 换成 `jsonb_build_array(...)` **同样**受 100 参数上限限制（PostgreSQL `MAX_FUNCTION_ARGS` 是硬限制）。
3. 最终采用 `json_agg(to_jsonb(x))`：**整行作为一个参数**，无参数上限，且保留列的原生类型；
   读回后按契约列序重排，并校验列数，列序漂移不会被静默放过。

期间另修一处我自己验证器的缺陷：`json` 走原生类型时 bigint 列读回是 `int`，而 payload 侧对比值恒为 `str`，
首轮出现 `readback=1 payload='1'` 的假失败。已加 `_coerce()` 按契约列类型归一。

### 4.2 TSV 转义：反斜杠优先（C3）

`esc()` 先转反斜杠，再 TAB/CR/LF：

```python
s.replace("\\","\\\\").replace("\t","\\t").replace("\n","\\n").replace("\r","\\r")
```

COPY text 格式把反斜杠当自己的转义符，值尾若是字面反斜杠会吞掉后面的 TAB，整行被读成更短的行。

### 4.3 空 payload 不得走 COPY

0 字节 payload 不能被当成"一行空字段"。本链保留 `if pbytes:` 守卫。

**如实记录一处与本盒既有认知的差异**：独立探针显示，在 psycopg 3 的 `cur.copy()` 上下文里
`cp.write("")` **不报错且写入 0 行**（`rows after empty copy: 0`），未复现历史上的
`invalid input syntax for type bigint: ""`。该历史缺陷的触发条件（文本不以换行结尾时 helper 补 `\n`）
在 psycopg3 的 copy 上下文中不出现。守卫仍然保留，因为它是正确做法；但"会失败"这一条在本链上不成立，
不把未复现的现象写成已复现。

### 4.4 `SET LOCAL` 必须在 BEGIN 之后并可读回

独立探针（实跑输出）：

```
=== A. SET LOCAL 在事务块外 ===
  SET LOCAL outside txn: NO ERROR (this is the trap)
  lock_timeout now = 0

=== B. BEGIN 之后设置 + 读回 + ROLLBACK 后回退 ===
  in-txn lock_timeout                           = 5s
  in-txn statement_timeout                      = 1min
  in-txn idle_in_transaction_session_timeout    = 1min
  after-rollback lock_timeout                   = 0
  after-rollback statement_timeout              = 0
  after-rollback idle_in_transaction_session_timeout = 0
```

正式装载日志中同样读回并记录事务内值与提交后的回退值：

```
SETLOCAL in_txn isolation=read committed
SETLOCAL lock_timeout                           = 5s
SETLOCAL statement_timeout                      = 1min
SETLOCAL idle_in_transaction_session_timeout    = 1min
SETLOCAL post-commit lock_timeout                 = 0
SETLOCAL post-commit statement_timeout            = 0
```

---

## 五、目标表结构规则

- schema：`harv`
- 表名：由源成员名 slug 化（小写、非字母数字转 `_`、截断 48 字符），如
  `hist_sites.csv` → `hist_sites_csv`
- 列名：`c<序号>_<源表头 slug>`，源表头含中文或为空时退化为 `c<N>_c<N>_extra`
- 列类型：**全列非空值均为整数时用 `bigint`，否则 `text`**（空值不参与判定）
- **NULL/空串规则**：CSV/TSV 载体没有 NULL 标记，空字段一律映射为 **NULL**（payload 中写 `\N`），
  该策略显式写入契约字段 `empty_value_policy`，不靠默会
- 源中字面的两字符 `\N` 会被 `esc()` 转成 `\\N`，不会被当成 NULL
- 可空性：全部 `nullable`（tabular 源不声明 NOT NULL）
- 无主键、无索引（本批只做装载与回读验证）

行宽不齐的源不做截断也不中止整批：取最大列数为表宽，短行补 **NULL**（不是空串），
差异记入契约 `row_widths_observed` / `ragged_rows_padded` 并进待裁清单。
`nima_feat_desig.txt` 即属此类（3 字段 625 行 + 8 字段 16 行）。

---

## 六、隔离环境

新增实例（**未触碰既有两个证据实例** `xrg-iso-b3-pg` 48 表、`xrg-entry28-pg` 28 表）：

```
容器   xrg-iso-tab17-pg
镜像   postgres:18-bookworm
网络   bridge；端口 127.0.0.1:5436 -> 5432（仅本机）
数据   /opt/mydocker/xiangrugu/data/var/b-batch/iso-tabular-17-20261130T190032/pg
       （PG18 要求挂到 /var/lib/postgresql，不是 /var/lib/postgresql/data）
库     xiangrugu_iso
装载前 0 张表（空白基线，已用 DROP SCHEMA IF EXISTS harv CASCADE 复位后确认）
```

装载容器（与生产链同一镜像 digest）：

```
xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03
```

---

## 七、装载与四项回读原始输出

完整正式命令（宿主 32 执行）：

```bash
RT=/opt/mydocker/xiangrugu/data/var/b-batch/tabular-17-20261130
ISO=/opt/mydocker/xiangrugu/data/var/b-batch/iso-tabular-17-20261130T190032

# 1. 构建 payload 与契约（源只读挂载快照，网络关闭）
docker run --rm --network none \
  --mount type=bind,src=/opt/mydocker/xiangrugu/data/imports/usedata/2026-10-07-bootstrap,dst=/snap/2026-10-07-bootstrap,readonly \
  --mount type=bind,src=$RT,dst=/work \
  --entrypoint python3 xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03 \
  -B /work/build-tabular-17.py

# 2. 装载 + 四项回读（隔离实例，端口 5436）
docker run --rm --network host \
  -e PGHOST=127.0.0.1 -e PGPORT=5436 -e PGDATABASE=xiangrugu_iso \
  -v $ISO/.pw:/secrets/iso.pw:ro \
  -v $RT:/work \
  --entrypoint python3 xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03 \
  -B /work/load-tabular-17.py
```

`load.stdout.txt`（2,147 字节，sha256 `719a11fd621f2b673801c9a9dd8bcd3a58e99d8b689dd41a60a5e826c9b12870`）原文：

```
SETLOCAL in_txn isolation=read committed
SETLOCAL lock_timeout                           = 5s
SETLOCAL statement_timeout                      = 1min
SETLOCAL idle_in_transaction_session_timeout    = 1min
SETLOCAL post-commit lock_timeout                 = 0
SETLOCAL post-commit statement_timeout            = 0
2001_shanghai_0_index_of_presentations_tab     OK   struct=True count=True(29) values=True payload=True
academy_data_tab                               OK   struct=True count=True(2957) values=True payload=True
china_chron_txt                                OK   struct=True count=True(676) values=True payload=True
chinaw_master_beta_csv                         OK   struct=True count=True(2403) values=True payload=True
chinawbeta_field_definitions_txt               OK   struct=True count=True(159) values=True payload=True
gb_91_hz_040201_utf8_tab                       OK   struct=True count=True(3389) values=True payload=True
hist_sites_csv                                 OK   struct=True count=True(82) values=True payload=True
index_of_the_complete_prose_of_the_yuan_dynast OK   struct=True count=True(40199) values=True payload=True
majorchinaperiods_lex_2015_12_21_csv           OK   struct=True count=True(52) values=True payload=True
minggarrisonssheet_29jan08_csv                 OK   struct=True count=True(375) values=True payload=True
ngia_dsg_codes_2017_03_15_csv                  OK   struct=True count=True(631) values=True payload=True
nima_feat_desig_txt                            OK   struct=True count=True(641) values=True payload=True
tan_gbk_names1_txt                             OK   struct=True count=True(36780) values=True payload=True
tan_gbk_names2_txt                             OK   struct=True count=True(38500) values=True payload=True
tib19pdb_orig_txt                              OK   struct=True count=True(555) values=True payload=True
tibet_twns_2009_utf8_csv                       OK   struct=True count=True(933) values=True payload=True
writings_of_the_19c_missionaries_in_china_tab  OK   struct=True count=True(1033) values=True payload=True

TABLES_IN_HARV = 17
TABLES=17  PROBLEMS=0
```

`load.stderr.txt`：**0 字节**，sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。
`load.exit.txt`：`EXIT=0`。

### 四项回读的独立复核（不采信上表自报）

用 `query_to_xml` 对每张表单独取 `count(*)`（`reltuples` 是估算值不可用）：

```
2001_shanghai_0_index_of_presentations_tab|29
academy_data_tab|2957
china_chron_txt|676
chinaw_master_beta_csv|2403
chinawbeta_field_definitions_txt|159
gb_91_hz_040201_utf8_tab|3389
hist_sites_csv|82
index_of_the_complete_prose_of_the_yuan_dynasty_|40199
majorchinaperiods_lex_2015_12_21_csv|52
minggarrisonssheet_29jan08_csv|375
ngia_dsg_codes_2017_03_15_csv|631
nima_feat_desig_txt|641
tan_gbk_names1_txt|36780
tan_gbk_names2_txt|38500
tib19pdb_orig_txt|555
tibet_twns_2009_utf8_csv|933
writings_of_the_19c_missionaries_in_china_tab|1033
```

17 张表与契约逐一相符，**合计 129,394 行**（12 个普通表格 81,787 行 + 5 个 `.tab` 47,607 行）。

口径说明：源文件行数含表头，5 个 `.tab` 源行数合计 47,612，扣除 5 个表头后数据行 47,607，与装载行数一致。

---

## 八、待裁清单

按"首个差异即记，不阻塞其余"处理。本批 17 个对象**装载与四项回读零失败**，
以下为需要裁定的账目与语义事项（非装载错误）。

### 待裁 1：`encoding_strict_ok` 字段的 `latin-1` 取值在语义上等于「未判定」

- 事实：`tabular/object-mapping.json` 把 `tib19pdb_orig.txt` 标为 `latin-1`，实测为 **cp1251**。
- 影响：latin-1 可解码任意字节，该字段取此值时**不携带任何编码信息**。
- 本批处置：按实测 cp1251 装载，证据中注明"与元数据不一致，已实测纠正"。
- 需裁定：`object-mapping.json` 是已提交契约，该字段作为下游装载依据的**可信度**如何界定；
  全量范围内还有多少对象取 `latin-1`、是否存在系统性误判。（本盒只查了本批 12 个，未做全量排查。）

### 待裁 2：`SHA256SUMS-b2` 损坏且不完整（**不阻断**，替代遮蔽存在）

实测：

```
大小 22,071 字节；NUL 字节 126 个，连续段 126，首个 NUL 偏移 21945 (0x55B9) 至文件尾
覆盖：harvard-full 171 条 / chgis-v6 1 条 / harvard/ 0 条
-> 无法用于 sha256sum -c
```

但**校验权威不在该文件**：`disposition-ledger-fa28a878-20261126.json`（records 8004，status frozen）
对 5 个 `.tab` 全部有条目，`disposition=IMPORT`、`explained=true`，且 sha256 与本批独立实测完全一致。
**结论：存在完整遮蔽，不构成阻断项。**

另：`imports/usedata/` 下存在空目录 `2026-1007-bootstrap`（比正规快照名少一个 `-`，root 所有，0 文件），
疑似拼写残留。

### 待裁 3：131 个 AUX 成员的归属

在 `object-index.json` 中，这 131 个同样是 `block=2`、`kind=tabular_object`
（`control_totals.block2_tabular_objects=175` = 170 draft + 5 retained），
并非 spatial_object。但其源为 shapefile / MapInfo 包内成员，与几何强绑定。

- 需裁定：是否随几何入库、与 block3 的 899 个 spatial 对象如何避免重复导入、几何关联如何保留。
- 本批处置：未纳入，未改动，留待裁定。

### 待裁 4：`nima_feat_desig.txt` 行宽不一致

- 事实：641 行中 625 行为 3 字段、16 行为 8 字段。后者表达"某要素是另一要素的子类型"，例如
  `PPLA,P,CAPITIAL_OF,A,FIRST-ORDER_ADMINISTRATIVE_DIVISION,,,`
- 另有源属性名内部含 TAB：`PPLC,P,CAPITIAL_OF,A,COUNTRY_(PCLD \t _PCLF \t _PCLI \t _PCLS)`
  ——这是源侧把属性名用 TAB 拆开了，不是解析错误
- 本批处置：取最大列数 8，短行补 **NULL**（非空串），差异记入契约
  `row_widths_observed=[3,8]`、`ragged_rows_padded=625`
- 装载结果核对：`c3` 为 NULL 的 639 行（即 3 字段块）、`c3` 非空的 2 行（`PPLA`、`PPLC`），
  其余 14 个 8 字段行尾部本即空字段，补 NULL 后与前 3 列一致，无信息丢失
- 需裁定：列语义是否应拆成两表，或统一为 8 列并接受大面积 NULL

### 待裁 5：KML 包内属性表与将来 spatial 批的重复入库风险

`ChinaW.Master.Beta.csv`（2,403 行）与 `ChinaWBeta.Field.Definitions.txt`（159 行）在
`KML/ChinaW_KML_utf.zip` 内，本批按独立属性表装载。若将来 spatial 批处理同一 KML 包，
需确认这两个属性表不重复入库。

### 待裁 6：`ChinaW.Master.Beta.csv` 列数 159

单表 159 列，接近但未超过 PostgreSQL 单表列数上限；已用 `to_jsonb(row)` 绕过
`json_build_array`/`jsonb_build_array` 的 100 参数上限。若后续批次出现更宽的源，同一写法可继续使用。
无需裁定，仅备案。

---

## 九、后置核对

```
HEAD = origin = dd72702072b2383df04f171e0a3ee004ed5e1974
staged = 0
M      = 2    （docs/superpowers/evidence/2026-11-13-p01-real-prep/ 的 p01-entry 两文件，保持未提交）
untracked（提交前） = 233
```

生产库：

```
pg32b/xiangrugu schema cbdb 基础表 = 78   （装载前 = 78，装载后 = 78，未变）
```

源件：仅只读读取，未修改、未删除；未对权威源建立临时挂载。
凭据：装载日志与报告中密码一律 `<REDACTED>`；`load.stdout.txt` / `load.stderr.txt` 对密码值
`grep -cF` 均为 **0**。

---

## 十、实际用时

约 **2 小时 5 分**（含一次范围重定：139 → 12 + 5）。
其中编码实测与 cp1251 判定约 30 分钟，装载链与三项验证器缺陷修复约 45 分钟。

---

## 十一、证据文件位置

证据根（仓库外，宿主 32）：
`/opt/mydocker/xiangrugu/data/var/b-batch/tabular-17-20261130/`

```
batch-spec.json                                 17 个对象装载规格
build-tabular-17.py                             构建器
load-tabular-17.py                              装载 + 四项回读
artifacts/contract-tabular-17.json              契约（sha256 31ac2da9…c807，72,044 B）
artifacts/<table>.payload.tsv                   17 个 payload
logs/load.stdout.txt                            2,147 B  sha256 719a11fd…2870
logs/load.stderr.txt                            0 B      sha256 e3b0c442…b855
logs/load.exit.txt                              EXIT=0
logs/counts.sql                                 独立计数查询
logs/probe_setlocal.py                          四条硬约束探针
ledger-LEDGER-1293.md                           1293 对象账目表
                                                345,700 B sha256 56b5ba7e…57db
```

隔离实例 `xrg-iso-tab17-pg`（127.0.0.1:5436，`xiangrugu_iso`，17 表）保留作本批证据。