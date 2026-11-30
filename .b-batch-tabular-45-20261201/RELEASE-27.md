# 放行包：27 张表 / 103,998 行

本文件是本盒的放行清单。生产库未写入任何一行（`harv` 129 表 / 383,019 行 与基线一致）。

合同 sha256：`3a39f2c7ed40f16ee19b57b486b534ea0828f0cb2680c988240154ff679a4173`

---
## 一、COPY NULL 标记缺陷（本盒最重要的修正）

### 缺陷

`iso-load.py` 原先使用：

```sql
\copy harv.<table> FROM stdin WITH (FORMAT text, DELIMITER E'\t', NULL E'\N')
```

`E'\N'` 是 PostgreSQL 的**转义字符串**字面量，其中 `\N` 不是合法转义序列，
PostgreSQL 把它退化为**单个字符 `N`**。于是 COPY 的 NULL 标记实际是字母 `N`，
任何内容恰为 `N` 的字段都被静默读成 NULL。

字节级证据（两个实例一致）：

```
plain '\N'  -> length 2, hex 5c4e    正确
E'\N'       -> length 1, hex 4e      缺陷根源：就是字母 N
standard_conforming_strings = on      隔离实例与生产实例均如此
```

### 影响面

```
payload files               : 22
total fields                : 565,577
empty fields                : 20,467   (未受影响)
fields whose text is bare N : 3,025    (被静默读成 NULL)

  chinaw_master_beta_xls_u5f_1f56_f9b85183        2,709
  thdl_admareas_rev022401_xls_u5f_022a_b8028baf     316
bare \N tokens             : 0
```

### 修正

`NULL E'\N'` → `NULL '\N'`（去掉 `E`）。实质改动一行，其余为注释。

### 四值小样验证（新参数）

```
case             is_null  quote_nullable len   hex
1_literal_N      false    'N'            1     4e
2_empty_string   false    ''             0     (空)
3_real_NULL      true     NULL           -1    3c4e554c4c3e
4_backslash_N    false    E'\\N'        2     5c4e

4 rows, 4 distinct
VERDICT: ALL FOUR DISTINCT AND CORRECT
```

`1_literal_N` 的 hex 是 `4e`（单字节），`4_backslash_N` 是 `5c4e`（两字节），
两者不同，证明 `N` 与 `\N` 不再混淆。

---
## 二、重装的 2 张表：逐列全量验证

重装（`TRUNCATE` + 新参数 `COPY`），然后对**每一列**做多重集比对：

```
chinaw_master_beta_xls_u5f_1f56_f9b85183
  含 N 的列         : 14 个 [70,78,79,86,87,91,95,103,104,111,112,116,128,129]
  这些列不匹配      : 0
  其余列            : 145 个，不匹配 0
  payload N 总数    : 2,709    表内 N 总数: 2,709
  VERDICT: PASS

thdl_admareas_rev022401_xls_u5f_022a_b8028baf
  含 N 的列         : 2 个 [13,17]
  这些列不匹配      : 0
  其余列            : 19 个，不匹配 0
  payload N 总数    : 316      表内 N 总数: 316
  VERDICT: PASS
```

行集合等价（以同一途徑重建后双向 EXCEPT）：

```
chinaw_master_beta_xls : 主表 2,403 / 重建 2,403 / 双向 EXCEPT = 0
thdl_admareas          : 主表   165 / 重建   165 / 双向 EXCEPT = 0
```

空串与 NULL 语义未受影响：

```
空串总数 4,926 / 1,693  重装前后不变
NULL 总数 2,709 /   316  重装后 0 / 0
```

### 副作用：大表物理行序被重写

`chinaw_master_beta_xls` 重装后物理写入顺序与 payload 顺序不同（第 177 位起分岔），
`thdl_admareas` 顺序保持一致。行集合等价已证明，**数据正确性无影响**，
但任何依赖行序的下游逻辑对这 2 张表不能假设按源文件顺序。其余 20 张未重装，行序保持原状。

---
## 三、5 个 TSV：csv.reader 读取并装载

### 分隔符

5 个对象的权威 `delimiter` 全部是 `,`，不是制表符，尽管命名含 `txt`/`tsv`。
按制表符切分每行只会得到 1 列，全部失败。

### `41,376` 假警报

首次扫描用 `str.split(',')`，在 3 个文件各发现 3 行"多 1 列"。字节级检查确认：

```
context bytes: b'7,"41,376","...'
char before value: '"'
char after  value: '"'
```

**该值在源中被正确加了引号**，`split` 忽略引号才把它切开。这是 CSV 的正确用法，
不是源缺陷。改用 `csv.reader` 后：

```
5 个文件 全部：单一列宽 == 权威列数；rows-1 == 权威行数
含分隔符的字段：3 个（正是那 3 处 "41,376"）
```

### 引号转义检查

```
"" 出现总数                : 178,248
  作为空字段 ""            : 178,248
  作为真正的引号转义       : 0
解析后含引号字符的字段      : 0
```

源数据不使用 `""` 转义，`csv.reader` 默认参数即可。

### 装载结果

```
表                                           权威行   实装行   列数  NULL
v3_ts_cnty_pts_gb_txt_d2cda36a_6e6d7b4b       2,812    2,812    24    0
v4_1911_twn_pts_gbk_txt_u5f_2927_f1d47118    38,599   38,599    30    0
v4_1911_twn_pts_txt_u5f_657b_39e8ffc5        38,599   38,599    29    0
v4_time_cnty_pts_gbk_txt_dda42ad6_9b27ac84    4,891    4,891    25    0
v4_time_cnty_pts_txt_u5f_8096_ecca25ba        5,004    5,004    23    0
--------------------------------------------------------------------------------
合计                                         89,905   89,905
全部：row multiset vs payload = 0（IDENTICAL）
```

### `41,376` 回读验证

```
v3_ts_cnty_pts_gb_txt      c18 = '41,376' × 3   无 '41'+'376' 相邻对
v4_time_cnty_pts_gbk_txt   c19 = '41,376' × 3   无
v4_time_cnty_pts_txt       c17 = '41,376' × 3   无
v4_1911_twn_pts_* (两个)    该文件无此值
```

`41,376` 是**单一字段**，未被切开。相邻 `41` + `376...` 对为 0，排除分裂可能。

---
## 四、放行清单：27 张表 / 103,998 行

| 表 | 载体 | 行数 | 列数 | 权威列名数 |
|---|---|---|---|---|
| `chgis_tmpl_28apr_xls_e255f902_fa4c1c4d` | xls | 2407 | 23 | 23 |
| `chgis_tmpl_28apr_xls_u5f_0603_7779403f` | xls | 2407 | 23 | 23 |
| `china_chron_fields_xls_d2e20aa4_fd87fc89` | xls | 20 | 2 | 2 |
| `china_chron_xls_u5f_3b64_7ed45e0b` | xls | 677 | 20 | 20 |
| `chinaw_master_beta_xls_u5f_1f56_f9b85183` | xls | 2403 | 159 | 159 |
| `codebook_tibet_monasteries_20120629_xls_b101ab96_16bd6ea9` | xls | 18 | 4 | 4 |
| `gazetteers_beta_xls_u5f_2073_076c1d8a` | xls | 962 | 10 | 10 |
| `majorchinaperiods_lex_2015_12_21_ods_a1f4c030_d302b588` | ods | 52 | 13 | 13 |
| `manshu_index_stanford_links_ods_eadb680d_870a6cfb` | ods | 60 | 10 | 10 |
| `manshu_index_stanford_links_xlsx_u5f_550f_f3865b75` | xlsx | 60 | 10 | 10 |
| `minggarrisonssheet_29jan08_xls_u5f_04e2_564b329b` | xls | 375 | 11 | 11 |
| `minggarrisonssheet_29jan08_xls_u5f_0e26_6517db9f` | xls | 772 | 14 | 14 |
| `ngia_dsg_codes_2017_03_15_ods_b18efa3f_6bd60cdd` | ods | 631 | 5 | 5 |
| `thdl_admareas_rev022401_xls_u5f_022a_b8028baf` | xls | 165 | 21 | 21 |
| `tib19pdb_orig_xls_u5f_7f99_c8e24baa` | xls | 555 | 20 | 20 |
| `u5f_1999_gb_pop_uce_xls_u5f_002a_a3451e8d` | xls | 2360 | 6 | 6 |
| `v3_ts_cnty_pts_gb_txt_d2cda36a_6e6d7b4b` | tsv | 2812 | 24 | 24 |
| `v4_1911_twn_pts_gbk_txt_u5f_2927_f1d47118` | tsv | 38599 | 30 | 30 |
| `v4_1911_twn_pts_txt_u5f_657b_39e8ffc5` | tsv | 38599 | 29 | 29 |
| `v4_data_dictionary_xlsx_dd751b18_325ff1b7` | xlsx | 64 | 3 | 3 |
| `v4_feature_types_xlsx_u5f_8d81_a853be95` | xlsx | 62 | 8 | 8 |
| `v4_time_cnty_pts_gbk_txt_dda42ad6_9b27ac84` | tsv | 4891 | 25 | 25 |
| `v4_time_cnty_pts_txt_u5f_8096_ecca25ba` | tsv | 5004 | 23 | 23 |
| `xtra_change_types_xlsx_u5f_7fad_086fafbf` | xlsx | 25 | 3 | 3 |
| `xtra_contributors_xlsx_u5f_9756_16d8f600` | xlsx | 5 | 3 | 3 |
| `xtra_date_rules_xlsx_df2b9f5f_71d63aa1` | xlsx | 7 | 3 | 3 |
| `xtra_geo_source_xlsx_e9c83d99_9d82ba50` | xlsx | 6 | 3 | 3 |

载体分布：xls 12 / xlsx 7 / ods 3 / tsv 5

**列名全部取自 `object-mapping.json` 的 `fields[].target_name`，无一处自造。**
30 张表（含 3 个待裁）的权威列名数与其列数全部吻合，0 处不匹配。

---
## 五、正式装载命令（按 harv 129 表 / 383,019 行基线）

```bash
# 前置：确认 NULL 标记所需的服务端设置
docker exec -i pg32b psql -U postgres -d xiangrugu -At -c 'SHOW standard_conforming_strings'
# 期望：on   若为 off 则 '\N' 也会退化为 N，必须停手

# 建表（列名来自合同，此处以一张为例）
docker exec -i pg32b psql -U postgres -d xiangrugu -v ON_ERROR_STOP=1 <<'SQL'
SET ROLE xiangrugu_loader;
CREATE TABLE harv.<table> (c1 text, c2 text, ...);
SQL

# 装载：NULL 标记不带 E 前缀
docker exec -i pg32b psql -U postgres -d xiangrugu -v ON_ERROR_STOP=1 <<SQL
SET ROLE xiangrugu_loader;
\copy harv.<table> FROM stdin WITH (FORMAT text, DELIMITER E'\t', NULL '\N')
SQL
# payload 由 stdin 送入，见 iso-load.py

# 装载后必须复核
docker exec -i pg32b psql -U postgres -d xiangrugu -At -c '
  SELECT count(*) FROM harv.<table>'
```

**关键参数**：`NULL '\N'`，不带 `E`。这一处若写成 `NULL E'\N'`，所有内容为 `N`
的字段会被读成 NULL，而行数与列数校验依然全部通过。

---
## 六、生产只读预检（装载前，两次一致）

```
schema 表数    cbdb 78  /  harv 129  /  chgis 3  /  public 2
harv 精确行数  383,019
chgis 精确行数 3,507
harv oid 范围  490097 .. 492960
harv 所有者    129/129  xiangrugu_loader
本批表名冲突   0 of 27 已存在于生产 harv
```

---
## 七、待裁清单（6 条）

### 1. chinaw_master_beta 省会城市经纬度表头与数值互换

```
w71（表头 'Lat.  of capital cities'；0-based 56 / 1-based 57）
    实际值域 75.86–140.41，全部落在经度范围，inLat=0/2403
w72（表头 'Long. of capital cities'；0-based 57 / 1-based 58）
    实际值域 18.38–52.06，全部落在纬度范围，inLon=0/2403
```

**范围**：
- xls 载体 `chinaw_master_beta_xls_u5f_1f56_f9b85183`，2,403 行全部
- **生产已装 csv 载体 `chinaw_master_beta_csv_u5f_60ca_35f67948` 同样换位**
  （列名 `w71_u20_lat_u2e__u20_of_u20_capital_u20_cities` /
  `w72_u20_long_u2e__u20_of_u20_capital_u20_cities`）

**判定**：中国领土范围内统计（纬 18–54N，经 73–135E），**逐行非抽样**。
`w71` 列 inLat=0/2403；`w72` 列 inLon=0/2403。

**本批处置**：按源原样装载，未交换、未改名。

**风险**：下游按表头语义使用则坐标错置（经纬互换）。

**建议**：与源方（chinawbeta）确认是表头笔误还是数据错位；
**若要修，必须同时处理已装 csv 版本，否则两版不一致。**

### 2. 单字符 `'N'` 的语义

```
分布：chinaw_master_beta 14 列、thdl_admareas 2 列，共 3,025 个
       chinaw_master_beta 列号 [70,78,79,86,87,91,95,103,104,111,112,116,128,129]
       thdl_admareas 列号 [13,17]
本批：已按字符串 'N' 正确装载（COPY NULL 修复后）
待裁：'N' 是否为缺失值标记，需 chinawbeta 字段定义佐证
```

### 3. XLS 数值渲染 `%.15g` 劣化（建议下批修）

```
范围：4,256 项，10 列
构成：7 个城墙/护城河测量「米」列 + 1 个丈列（c138，对账列）
      + 1 个 intramural area 列（c126）+ 1 个经度列（c58）
性质：源值距 10/3 真值 6.67e-16，渲染值距 3.33e-15，劣化 5 倍
方向确定：渲染值离真值更远（不是随机误差，是固定的向下劣化）
修法：渲染改 repr(v)，实测 4,256 项全部零劣化往返
本批：不改（超范围 + 需重装）
```

**这一条的性质是「已知方向确定的小幅数据劣化」，不是「可选优化」。**

### 4. c138 数据质量线索

```
列   ：w185 Base thickness reconciled single rel. in zhang
       （0-based 137 / 1-based 138）
现象 ：表头 in zhang（丈列），却有 418 项 %.15g 往返失败
含义 ：该列可能混入 10/3 换算残留，recalibration 过程疑有瑕疵
对照 ：同组七对配对中，其余六对的丈列均为零失败
本批 ：如实装载，仅登记
```

### 5. manshu ods/xlsx 浮点表示口径

```
两载体数值集合一致（4 位小数舍入后双向 EXCEPT=0）
行序不同
浮点文本精度不同（ods 46.6666 vs xlsx 46.666600000000003）
本批：各自载体的源精度独立保留，未合并
待裁：跨载体比对以哪个为准 —— 「值级等价」未证实
```

### 6. 3 个未装对象（8,344 行）

```
nima_feat_desig_txt_b283b7f1_16d6ab6c            641 行
v3_ts_cnty_pts_utf_txt_a829f952_7b3cf198       2,812 行
v4_time_cnty_pts_utf_txt_u5f_75a6_f52848b7     4,891 行
                                              --------
                                               8,344 行
均保留原字段、原字节、记录位置，未装
（其中 nima 含 R6 语义规则待裁；另两个含 4 个 U+FFFD 记录：
  v3_ts_cnty_pts_utf 行 580/581，v4_time_cnty_pts_utf 行 1319/1320）
```

---
---

## 附：XLS 数字格式化检查（茶香点名项）

### 背景

XLS 数值经 `cell_text` 渲染成 payload 文本：整数用 `str(int(v))`，非整数用 `%.15g`。
`%.15g` 照 Excel 的 15 位显示精度选。

**关键前提：payload 文本就是入库的值。** 它不是显示层的截断 —— `COPY` 把这段文本原样写进
`text` 列。渲染格式若损失精度，**库里存的就是损失后的值**。

### 列号口径（重要）

源工作簿 159 列。同一列有三种编号，**必须区分**：

```
xlrd 0-based index   : 0 .. 158
Excel 列号 (1-based) : 1 .. 159     ← 本文档全部使用这一套
表头内的 wNNN 前缀    : 源方自有字段编号，与列位置无固定关系（本表恒差 47）
```

表头文字直接读自 `sh.cell_value(0, col1-1)`，**不取自任何中间产物的 sanitized 名**。

### 四组数字（12 个 xls 逐表）

| 表 | 数值单元格 | `.0`后缀整数 | 有效数字>15 | 往返不精确 |
|---|---|---|---|---|
| `chgis_tmpl_28apr_xls_e255f902_fa4c1c4d` | 19256 | 0 | 0 | 0 |
| `chgis_tmpl_28apr_xls_u5f_0603_7779403f` | 19256 | 0 | 0 | 0 |
| `china_chron_fields_xls_d2e20aa4_fd87fc89` | 0 | 0 | 0 | 0 |
| `china_chron_xls_u5f_3b64_7ed45e0b` | 685 | 0 | 0 | 0 |
| `chinaw_master_beta_xls_u5f_1f56_f9b85183` | 151041 | 0 | 0 | 4256 |
| `codebook_tibet_monasteries_20120629_xls_b101ab96_16bd6ea9` | 0 | 0 | 0 | 0 |
| `gazetteers_beta_xls_u5f_2073_076c1d8a` | 938 | 0 | 0 | 0 |
| `minggarrisonssheet_29jan08_xls_u5f_04e2_564b329b` | 2604 | 0 | 0 | 0 |
| `minggarrisonssheet_29jan08_xls_u5f_0e26_6517db9f` | 2918 | 0 | 0 | 0 |
| `thdl_admareas_rev022401_xls_u5f_022a_b8028baf` | 661 | 0 | 0 | 0 |
| `tib19pdb_orig_xls_u5f_7f99_c8e24baa` | 2220 | 0 | 0 | 0 |
| `u5f_1999_gb_pop_uce_xls_u5f_002a_a3451e8d` | 2357 | 0 | 0 | 0 |
| **合计** | **201936** | **0** | **0** | **4256** |

```
① 数值单元格总数         : 201936
② 渲染成 ".0" 后缀的整数  : 0      ← 无格式污染
③ 有效数字 > 15 位        : 0      ← 无精度膨胀
④ 文本回读往返不精确      : 4256
   整数单元格             : 173944 个全部走 str(int(v))，零损失
```

**①②③ 全部为 0**：无 `.0` 污染、无 17 位膨胀。

### ④ 完整列清单（列号 → 表头原文 → 项数 → 最大差）

| 列号 | 表头原文（读自 row 0） | 含义 | 项数 | 最大绝对差 | 最大相对差 |
|---|---|---|---|---|---|
| c58 | `w72 Long. of capital cities` | 经度列（值域 18.4–52.1，实为纬度） | 3 | 7.11e-15 | 1.95e-16 |
| c126 | `w173 Estimated intramural area in sq. kilos` | 城墙内面积 | 145 | 1.78e-15 | 2.40e-16 |
| c131 | `w178 Height of wall in METERS` | 墙高·米 | 903 | 3.55e-14 | 3.27e-15 |
| c133 | `w180 Base thickness in METERS` | 墙基厚度·米 | 183 | 3.38e-14 | 3.16e-15 |
| c135 | `w182 Top thickness in METERS` | 墙顶厚度·米 | 184 | 3.38e-14 | 2.53e-15 |
| c137 | `w184 Thickness unspecified in METERS` | 未指定厚度·米 | 537 | 3.38e-14 | 3.32e-15 |
| c138 | `w185 Base thickness reconciled single rel. in ZHANG` | 墙基厚度核对版·丈 | 418 | 3.38e-14 | 3.12e-15 |
| c139 | `w186 Base thickness reconciled single rel. in METERS` | 墙基厚度核对版·米 | 776 | 4.62e-14 | 3.69e-15 |
| c151 | `w198 Depth of moat in METERS` | 护城河深度·米 | 587 | 3.38e-14 | 3.16e-15 |
| c153 | `w200 Width of moat in METERS` | 护城河宽度·米 | 520 | 3.55e-14 | 3.27e-15 |

项数合计 = 4256（= ④ 的 4256）

### ④ 归因：受影响的绝大多数是「米」列，「丈」列零命中

该表把同一物理量成对存储：一列「丈」、一列「米」，成对相邻。

完整七组配对（表头单位逐列读自 row 0）：

```
        丈列(zhang)                    米列(meters)
列    非整数  失败        |  列    非整数  失败        项目
c130  1126    0          |  c131  910     903         wall height
c132  205     0          |  c133  183     183         base thickness
c134  210     0          |  c135  185     184         top thickness
c136  610     0          |  c137  568     537         thickness unspecified
c138  738     418        |  c139  776     776         base thickness reconciled
c150  463     0          |  c151  589     587         depth of moat
c152  331     0          |  c153  522     520         width of moat
合计                 3683 / 418        |                     3733 / 3690    
```

**丈列 3683 个非整数、418 个失败；米列 3733 个非整数、3690 个失败。**

七组中六组的丈列零失败、米列几乎全失败。**只有第七组的 c138（丈列）也有失败。**
**唯一例外：c138**（`w185 Base thickness reconciled single rel. in ZHANG`，丈列，418 项失败）。
该列是**跨源对账列**，不是原始丈测量值 —— 它的值由其他来源核对算出，
带 10/3 往返换算的残留，因此虽是丈列也会出现循环小数。
**它的存在不推翻上述机制，但必须单列，不能笼统说"丈列全零失败"。**

### 裁定：方案 (a) 接受 —— 是真实值改变，但改变量物理上不可分辨

```
源单元格       : 1.2768999999999997
payload 文本   : '1.2769'          ← 这就是入库值
float(payload) : 1.2769
差             : 2.22e-16
```

**建库后库里存的是 `1.2769`，不是 `1.2768999999999997`。这是一次真实的值改变，不是显示差异。**

**可接受的理由：**

1. **改变量远低于物理可分辨尺度**：最大绝对差 `4.619e-14` 米。
   原子尺度约 `1e-10` 米，**该差异比原子小约 3–4 个数量级**
2. **渲染相对源值有确定的小幅劣化，但劣化量本身不可分辨**：
   以 `8.666666666666666`（源）→ `8.66666666666667`（渲染）为例，精确的 10/3×2.6 为
   `8.6666666666666666…`：

   ```
   |源值   − 精确| = 6.67e-16     ← 双精度能给的最好表示
   |渲染值 − 精确| = 3.33e-15     ← 约为源值的 5 倍
   ```

   **渲染值比源值离真值更远**，因为 `%.15g` 四舍五入到 15 位有效数字必然引入误差。
   **接受的理由不是"不改值"或"改得更好"，而是这个劣化量 3.33e-15
   在物理上不可分辨** —— 城墙厚度的 3e-15 米与 0 无异

3. **受影响列不含 ID、编码、汉字**：9 个测量类列 + 1 个坐标列（3 项）
4. **源数据本身可精确表示**：`repr` 往返失败为 **0**（4256 项全部可精确还原）

### ⚠ 必须记录的限制

**任何「库内值 == 源单元格值」的精确断言，对这 4256 项不成立。**

若将来做逐值比对，这些位置会显示相邻但不相等。**这是已知且已接受的行为，不是缺陷。**

**另注意单位**：`in_zhang` 与 `in_meters` 是两组独立列，值相差 10/3 倍。
读表时若把丈列当米用，会产生 3.33 倍错误。

### 可选改进路径（本批不做）

把非整数渲染从 `"%.15g" % v` 改为 `repr(v)`，实测对这 4256 项**全部精确往返**，
只改一处、无其他影响。本批不改，因超出茶香要求范围且需重新装载。

---

## 附二：新发现 —— 经纬度两列表头与数据互换（待裁，本批不动）

**这是本次数字格式调查的连带发现，不是本批引入的问题。**

```
col1=57  header='w71 Lat.  of capital cities'
         值域 75.8577 – 140.4138    99.9% 落在经度范围 (73–135)   → 实为经度
col1=58  header='w72 Long. of capital cities'
         值域 18.3755 – 52.0551     100.0% 落在纬度范围 (18–54)   → 实为纬度
```

**表头写 `Lat.` 的列装的是经度值，表头写 `Long.` 的列装的是纬度值 —— 表头与数据互换。**

判定依据是地理范围（中国纬度 18–54 N、经度 73–135 E），逐行统计 2,403 个值：

```
col1=57  在 18..54 内 : 0 / 2403 = 0.0%      在 73..135 内 : 2401 / 2403 = 99.9%
col1=58  在 18..54 内 : 2403 / 2403 = 100.0%  在 73..135 内 : 0 / 2403 = 0.0%
```

**不是本批引入，也不是渲染问题 —— 源文件即如此。** 本批按源原样装载（`忠实导入` 原则），
**不改值、不改列名**。

**待裁事项**：这属于源数据质量问题，需要与 `chinawbeta` 源方确认是表头笔误还是数据错位。
影响面：该 2 列、2,403 行。若下游按表头语义使用这两列，坐标会错。

---

## 八、本盒验证脚本的 5 次错误（记录）

| # | 错误 | 后果 |
|---|---|---|
| 1 | `dump_cells` key 用 `col:row`，payload 用 `row:col` | 首轮全部对不上 |
| 2 | 重装后把"before"当基准，但表已重装过 | 报"0 处变化、2,709 处意外 N"，自相矛盾 |
| 3 | `ORDER BY ctid` 但 SELECT `ctid::text`，按文本字典序排 | 误判 page 顺序异常 |
| 4 | 用 c1 做行身份，但 thdl 表 c1 只有 6 个不同值 | 316 个里误报 306 个 |
| 5 | `numfmt-scan.py` 写好却从未运行 | 茶香点名项无交付物 |

每一次都先查数据真值再改脚本，未据错误结论改动数据。
最终采用的**逐列多重集比对**不依赖行序、不依赖行身份、不依赖快照时序。

另有一处判断错误：首次扫描 TSV 用 `str.split(',')` 得出"源数据有漏引号"，
若据此按权威列数截断就会丢掉 `41,376` 这个值。字节级复查后确认为假警报。

---
