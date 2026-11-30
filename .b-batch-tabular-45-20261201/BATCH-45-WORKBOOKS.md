# 普通表格收尾批（45 候选 → 30 可装 → 22 工作簿已隔离装载）

日期 2026-12-01。本盒范围：31 工作簿 + 14 文本（45 对象）中的**工作簿部分**。
本盒**未写生产库**。

## 一、45 候选的去向账

45 = 31 工作簿（xls 15 / xlsx 13 / ods 3）+ 13 tsv + 1 csv。

载体一律取 `object-mapping.json` 的 `carrier` 字段。此前的清单按对象名后缀 `_txt`
推断载体，把 13 个 tsv 全标成了 txt —— 若照此读取，制表符会被当作无分隔文件的
自由文本，列会切错。权威分布中**没有 txt**：

```
xls 15 / ods 3 / tsv 13 / xlsx 13 / csv 1
```

去重键为 **(源文件 sha256, worksheet 名)** 联合键。只用文件 sha 不够：同一文件里的
两张工作表是两个合法对象。

```
45 候选
  -13  (sha,sheet) 联合键去重（13 组内部镜像，见 §二）
   =32
   -2  已装表的字节级镜像：d5ee0bcc、71ba（见 §三）
   =30
```

30 的构成：`xls 12 / xlsx 7 / ods 3 / tsv 8`。
其中 tsv 8 里有 3 个待裁（NIMA、v3_ts_cnty_pts_utf、v4_time_cnty_pts_utf），
**可装 27 = 工作簿 22 + tsv 5**。本盒只装载了 22 个工作簿。

## 二、13 组内部镜像（(sha, sheet) 联合键，保留 / 丢弃）

| 保留 | 丢弃（MIRROR_OF 保留名） | 源 sha256 前 16 | 字节 |
|---|---|---|---|
| `v4_data_dictionary_xlsx_dd751b18_325ff1b7` | `v6_data_dictionary_xlsx_u5f_6b63_47d7ba76` | `04c602c6b075206c` | 11,248 |
| `v4_feature_types_xlsx_u5f_8d81_a853be95` | `v6_feature_types_xlsx_u5f_1606_b5d75407` | `bcb4e71203d6d674` | 12,822 |
| `xtra_change_types_xlsx_u5f_7fad_086fafbf` | `xtra_change_types_xlsx_u5f_6c20_f7878be3` | `c1b5583632535125` | 9,490 |
| `xtra_contributors_xlsx_u5f_9756_16d8f600` | `xtra_contributors_xlsx_u5f_64ce_4597b7aa` | `02de48eaa8b73243` | 8,860 |
| `xtra_date_rules_xlsx_df2b9f5f_71d63aa1` | `xtra_date_rules_xlsx_d10a3ce3_a69f3cd3` | `b30272d97fc34860` | 9,023 |
| `xtra_geo_source_xlsx_e9c83d99_9d82ba50` | `xtra_geo_source_xlsx_u5f_602d_7dd46c0c` | `482d2ea53f3f2c19` | 9,013 |
| `chinaw_master_beta_xls_u5f_1f56_f9b85183` | `chinaw_master_beta_xls_u5f_7de2_46688493` | `d1ff9ecb736282af` | 4,828,160 |
| `gazetteers_beta_xls_u5f_2073_076c1d8a` | `gazetteers_beta_xls_e7fa12d4_0ca5938f` | `bbf2d21cf0e71423` | 233,472 |
| `chgis_tmpl_28apr_xls_u5f_0603_7779403f` | `chgis_tmpl_28apr_xls_u5f_836b_da661361` | `27db25a568416188` | 989,184 |
| `v3_ts_cnty_pts_gb_txt_d2cda36a_6e6d7b4b` | `v3_ts_cnty_pts_gb_txt_e83184bd_d99ed2ae`<br>`v3_ts_cnty_pts_gb_txt_bb69bcad_33aec8fe` | `1a1818217af41f94` | 545,203 |
| `v4_1911_twn_pts_txt_u5f_657b_39e8ffc5` | `v4_1911_twn_pts_txt_a3000e9e_fc50b772` | `befadcfc0bc48452` | 9,382,447 |
| `v4_time_cnty_pts_txt_u5f_8096_ecca25ba` | `v4_time_cnty_pts_txt_u5f_3188_e8e4e1ab` | `bf8ad9fb4fb3dc39` | 943,749 |
| —（独立装载） | `chgis_tmpl_28apr_xls_e255f902_fa4c1c4d` | `c40743ac9c977521` ≠ 另两个 | — |

保留规则：`v4_*` 优先于 `v6_*`；`KML/ChinaW_KML_utf/` 优先于 `shapefiles/ChinaW_pts_gbk/`；
`chgis_tmpl` 保留 `0603`；文本组保留字母序首个。

**`minggarrisonssheet` 不合并。** 这一组是联合键规则的关键样本：

```
0e2674e1   chain ...KML/ming_garrisons_KML.zip/MingGarrisonsSheet_29jan08.xls
           worksheet Sheet1   14 列   772 行
04e26d04   chain 完全相同
           worksheet Sheet2   11 列   375 行
```

源链相同、工作表不同 —— 是两个必须分别装载的对象。只按文件 sha 判重会把它们误
合并成一张，丢掉 375 行。

**`manshu_index_stanford_links` ods 与 xlsx 不合并**（载体不同、内容有实质差异，见 §六）。

## 三、已装表的字节级镜像（不装）

| 本批对象 | MIRROR_OF（已装） | 源 sha256 | 字节 |
|---|---|---|---|
| `chinawbeta_field_definitions_txt_d5ee0bcc_6dbbb1e6` | `chinawbeta_field_definitions_txt_b4292093_94e271ce` | `240115892831a600…` | 17,580 |
| `chinaw_master_beta_csv_u5f_71ba_28e7e301` | `chinaw_master_beta_csv_u5f_60ca_35f67948` | `a8ebb6df603f01d3…` | 1,216,908 |

第二项的来源是 `shapefiles/ChinaW_pts_gbk.zip/`，已装项来自 `KML/ChinaW_KML_utf.zip/`，
两者源字节完全相同。它原被列为 bom=None 待裁对象；判定为镜像后该待裁项消解。

### 账目闭环

`merge-decisions.json` 最初写在 `71ba` 镜像判定**之前**，当时 `71ba` 被记为 `kind=single`
并留在 `final` 里当作可装，而 `mirror_of_loaded` 只有 `d5ee0bcc` 一条。这使
`final 31 + dropped 13 + mirror_of_loaded 1 = 45` 在算术上仍等于 45，但**分类是错的**：
一个已判定不装的对象挂在了「可装」数组里。

修正后该文件带显式闭环字段：

```
final_loadable        30
dropped_internal_mirror 13
mirror_of_loaded       2
total                 45   closed = true
```

45 个对象每个恰好落在三个处置之一，不存在只靠人读差集才能发现的遗漏。

## 四、22 个工作簿：隔离装载结果

隔离实例 `xrg-iso-tab45-pg`（127.0.0.1:5442，postgres:18-bookworm，PG 18.4，UTF8），
本盒新建，**未触碰 pg32/pg32b 及既有 6 个隔离实例**。

```
FAILURES=0
TOTAL_LOADED_ROWS=14093 over 22 tables
EXPECTED_TOTAL=14093
表所有者：xiangrugu_loader（22/22）
SET ROLE xiangrugu_loader 下可见表数：22
```

| 表 | carrier | 期望 | 实装 | 列 |
|---|---|---|---|---|
| chgis_tmpl_28apr_xls_e255f902_fa4c1c4d | xls | 2,407 | 2,407 | 23 |
| chgis_tmpl_28apr_xls_u5f_0603_7779403f | xls | 2,407 | 2,407 | 23 |
| china_chron_fields_xls_d2e20aa4_fd87fc89 | xls | 20 | 20 | 2 |
| china_chron_xls_u5f_3b64_7ed45e0b | xls | 677 | 677 | 20 |
| chinaw_master_beta_xls_u5f_1f56_f9b85183 | xls | 2,403 | 2,403 | 159 |
| codebook_tibet_monasteries_20120629_xls_b101ab96_16bd6ea9 | xls | 18 | 18 | 4 |
| gazetteers_beta_xls_u5f_2073_076c1d8a | xls | 962 | 962 | 10 |
| majorchinaperiods_lex_2015_12_21_ods_a1f4c030_d302b588 | ods | 52 | 52 | 13 |
| manshu_index_stanford_links_ods_eadb680d_870a6cfb | ods | 60 | 60 | 10 |
| manshu_index_stanford_links_xlsx_u5f_550f_f3865b75 | xlsx | 60 | 60 | 10 |
| minggarrisonssheet_29jan08_xls_u5f_04e2_564b329b | xls | 375 | 375 | 11 |
| minggarrisonssheet_29jan08_xls_u5f_0e26_6517db9f | xls | 772 | 772 | 14 |
| ngia_dsg_codes_2017_03_15_ods_b18efa3f_6bd60cdd | ods | 631 | 631 | 5 |
| thdl_admareas_rev022401_xls_u5f_022a_b8028baf | xls | 165 | 165 | 21 |
| tib19pdb_orig_xls_u5f_7f99_c8e24baa | xls | 555 | 555 | 20 |
| u5f_1999_gb_pop_uce_xls_u5f_002a_a3451e8d | xls | 2,360 | 2,360 | 6 |
| v4_data_dictionary_xlsx_dd751b18_325ff1b7 | xlsx | 64 | 64 | 3 |
| v4_feature_types_xlsx_u5f_8d81_a853be95 | xlsx | 62 | 62 | 8 |
| xtra_change_types_xlsx_u5f_7fad_086fafbf | xlsx | 25 | 25 | 3 |
| xtra_contributors_xlsx_u5f_9756_16d8f600 | xlsx | 5 | 5 | 3 |
| xtra_date_rules_xlsx_df2b9f5f_71d63aa1 | xlsx | 7 | 7 | 3 |
| xtra_geo_source_xlsx_e9c83d99_9d82ba50 | xlsx | 6 | 6 | 3 |

## 五、行数口径：空行是记录

`data_records_observed == nrows - 1` 在全部 15 个 xls 上成立，无一例外。第 0 行是
表头，其余**每一行**（含全空行）都是记录。

第一版读取器把全空行当格式残留跳过，`gazetteers_beta` 因此少 9 行（962→953），
`thdl_admareas` 少 1 行。这不是无害偏差：这些空行分隔的是分节标题行，本身有语义。
改后实测入库情况：

```
gazetteers_beta  全空行 9 行入库 + 1 行内容为单个空格 " "（保留原样）
                 5 个分节标题行均在：1 COUNTY-LEVEL / 2 PREFECTURAL LEVEL /
                 3 PROVINCIAL LEVEL / 4 EMPIRE-WIDE / 5 MISCELLANEOUS
thdl_admareas    全空行 1 行入库
```

## 六、manshu ods 与 xlsx：真实差异

`carrier_compare.json` 记录 `row_order_differs=true`。实测确认行序确实不同：

```
ods  物理前 5 行 c1: 121 122 105 103 118
xlsx 物理前 5 行 c1:  89  90  91  92  93
```

但差异不止行序。逐列比对（按 c1,c2 对齐）：

```
c1..c6, c9, c10 差异 0
c7 差异 38 行
c8 差异 42 行
```

c7/c8 的差异是**浮点文本表示**，不是数值不同：

```
ods  46.6666    xlsx 46.666600000000003
ods  40.666     xlsx 40.665999999999997
```

把 c7/c8 四舍五入到 4 位后双向 EXCEPT 均为 0/0，即**数值集合完全一致**。
若只比 c1..c6,c9,c10，双向 EXCEPT 也是 0/0。

结论：两者内容相同、行序不同、浮点表示精度不同。**不合并**，各自独立装载。

## 七、读取器与两个已修缺陷

镜像 `xiangrugu@sha256:6144346a…` 只带 xlrd 2.0.2，无 openpyxl / odf / lxml / pandas；
其余 5 个 xiangrugu 镜像经检查也都没有。本盒铁律禁止装包与重建镜像，故 xlsx/ods 用
`zipfile` + `xml.etree.ElementTree` 标准库读取（`read-odf.py`），xls 用 xlrd
（`build-workbooks.py`）。

过程中修掉的两个自身缺陷，均属"局部证据推全局"：

1. **取 `worksheets_observed[0]` 当 sheet 名** —— minggarrisons 两个对象都取到 Sheet1，
   联合键退化成只看文件 sha，误判为重复。
2. **按对象名后缀 `_txt` 推载体** —— 13 个对象实际都是 tsv，全部标错。

另有三个读取层面的坑，均已显式处理并记录：

- `number-rows-repeated` 达 1,048,522（MajorChinaPeriods 尾部空行），直接展开会 OOM；
  仅对**空白**重复截断。
- `number-columns-repeated` 达 1,011 的尾部 padding，按权威列宽裁剪；**有值**的重复
  不裁。
- xlsx 的 `t="inlineStr"` / `t="s"` / `<rPh>` 注音跳过 / 省略的空单元格按 `r` 属性定位。

## 八、生产基线（只读预检）

```
schema 表数  cbdb 78 / harv 129 / chgis 3 / public 2     与基线一致
harv 行数    383,019                                     与基线一致
chgis 行数   3,507                                       与基线一致
harv oid     490097 .. 492960
harv 所有者  129/129 xiangrugu_loader
角色         postgres super=t login=t
             xiangrugu_loader super=f login=f
             xrg_loader super=f login=t
本批 22 表名在 harv 无冲突
```

## 九、待裁条目：manshu ods/xlsx 的跨载体差异

```
对象：manshu_index_stanford_links  ods (30d483d810aa63fe…) / xlsx (4501179ae4e9ad09…)
差异 1：行序不同
        ods  物理前 5 行 c1: 121 122 105 103 118
        xlsx 物理前 5 行 c1:  89  90  91  92  93
差异 2：浮点文本表示精度不同
        ods 46.6666  →  xlsx 46.666600000000003
        ods 40.666   →  xlsx 40.665999999999997
        c7 差异 38 行、c8 差异 42 行
数值语义：四舍五入到 4 位后双向 EXCEPT = 0/0，数值集合完全一致
本批处置：两者独立装载，不合并（已裁定）
待裁：跨载体比对时以哪个浮点表示为准？是否需要统一口径？
```

**旧证据缺口**：`carrier_compare.json` 对 manshu 只记了 `row_order_differs: true`，
**没有记浮点表示差异**。仅凭该字段会得出「只是行序不同」的结论，遗漏 c7/c8 的值文本
差异。后续跨载体比对应补记 `float_format_differs` 字段。

## 十、ODS 行重复截断的可核验证据

截断逻辑存在误删有值行的风险，故独立取证（`trunc-proof.py`，只读源件）：

| 文件 | XML 行元素 | 展开前总行数 | repeat>1 且非空白的元素 | 被截断元素 | 截断后行数 |
|---|---|---|---|---|---|
| majorchinaperiods | 55 | **1,048,576** | **0** | 1（elem 53） | 4,150 |
| ngia_dsg | 632 | 632 | **0** | 0 | 632 |
| manshu_ods | 61 | 61 | **0** | 0 | 61 |

被截断的唯一元素，逐属性：

```
elem 53:  number-rows-repeated = 1048522  ->  截为 4096
          blank = True
          first cell value-type = None      （无 value-type，即无值）
          first cell text       = ''        （空）
          rows dropped by cap   = 1044426   全部空白
```

**三个 ODS 中「repeat>1 且非空白」的行元素数量均为 0**，因此截断分支不可能命中任何
有值行；唯一实际被截断的元素是无 value-type、无文本的尾部 padding。
`ngia_dsg` 与 `manshu_ods` 的截断计数为 0，未触发该分支。

## 十一、未完成 / 待裁

- **tsv 5 个可装未装**（本盒时间配额用于工作簿）：`v3_ts_cnty_pts_gb`、
  `v4_1911_twn_pts_gbk`、`v4_1911_twn_pts`、`v4_time_cnty_pts_gbk`、`v4_time_cnty_pts`。
- **tsv 3 个待裁**：`nima_feat_desig`（3/8 混排）、`v3_ts_cnty_pts_utf`、
  `v4_time_cnty_pts_utf`（源内 U+FFFD + 裸逗号）。
- 生产装载未执行（本盒范围外）。
- `post_commit` 缺 chgis 行数字段的入口缺口仍在；回退判据已改用执行前快照差集。