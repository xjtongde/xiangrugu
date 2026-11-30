# 放行包 v2：27 表 / 103,998 行（payload 精度修复版）

本文件是 `RELEASE-27.md` 的补充。与 v1 的差别只有一处：**`chinaw_master_beta_xls_u5f_1f56_f9b85183` 的 payload 重新渲染**，
使 4,256 处精度损失归零。

**生产库未写入任何一行**（只读预检通过，正式入口未执行）。

```
合同文件 sha256（文件字节）: cca3213713d355e9d7091f0c0e93a435696894c9fecfadc1930af8a696bdd2ec
合同内容 sha256（规范化）    : f5af627c5f098ee2a1c9b2779b948a0f67019d1c9e7c2889d479028de729ff2b
```

---

## 一、payload 重建：4,256 处归零

### 改动点

`build-workbooks.py:130` 唯一一处：

```diff
- return repr(v) if not isinstance(v, float) else ("%.15g" % v)
+ return repr(v)
```

**只影响非整数浮点分支。** 整数仍走 `str(int(v))`，转义规则、行序、空串语义全部不变。

### 自证：重建逻辑 == 原逻辑

重建脚本先用**旧渲染函数**完整重跑一遍，与磁盘现有 payload 逐字节比对：

```
rendered old equals file on disk : True
```

**这证明"其他一切不变"是与原实现一致，不是另写一套。**

### 变更统计

```
rows                                       : 2403
cols                                       : 159
changed cells                              : 4256
old bytes                                  : 1301933
new bytes                                  : 1309336
changes NOT justified as round-trip repair : 0
```

每处变更均校验四个条件：是 float、非整数、旧文本确实不精确、新文本确实精确。**0 处不满足。**

样例：

```
r2   c126  '1.2769'            -> '1.2768999999999997'   src=1.2768999999999997
r2   c131  '8.66666666666667'  -> '8.666666666666666'    src=8.666666666666666
r2   c151  '3.33333333333333'  -> '3.3333333333333335'   src=3.3333333333333335
```

### 直接验证 payload 字节

```
payload rows                 : 2403   (源 2403)
payload widths                : 单一 159 列
数值单元格                    : 151041
  整数                        : 134695   渲染出 .0 : 0
  非整数                      : 16346
payload 文本 -> 源 float 失配 : 0
VERDICT: PASS
```

**①②③ 仍为 0，④ 归零。**

---

## 二、只有一份 payload 改变（27 份 sha256 前后全表）

```
total: 27    same: 26    changed: 1
```

**变更的唯一一份：**

| 表 | before | after | bytes |
|---|---|---|---|
| `chinaw_master_beta_xls_u5f_1f56_f9b85183` | `a1842a0f7ecf95eb1fdc09ca` | `1f6264d25395f68369e74a12` | 1301933 -> 1309336 |

**其余 26 份逐字相同：**

| `chgis_tmpl_28apr_xls_e255f902_fa4c1c4d` | `898560835f2da9920226dc4c` |
| `chgis_tmpl_28apr_xls_u5f_0603_7779403f` | `898560835f2da9920226dc4c` |
| `china_chron_fields_xls_d2e20aa4_fd87fc89` | `db1682235a9cb81b889c8f27` |
| `china_chron_xls_u5f_3b64_7ed45e0b` | `c59eee249cf3a8f665d9c1e3` |
| `codebook_tibet_monasteries_20120629_xls_b101ab96_16bd6ea9` | `525fbf8a385aecd99823089a` |
| `gazetteers_beta_xls_u5f_2073_076c1d8a` | `86a305e2babd88ef7a577987` |
| `majorchinaperiods_lex_2015_12_21_ods_a1f4c030_d302b588` | `db9c7025619ee34d7b2d2945` |
| `manshu_index_stanford_links_ods_eadb680d_870a6cfb` | `e99d5384b9a2c2654db9d89b` |
| `manshu_index_stanford_links_xlsx_u5f_550f_f3865b75` | `a5af2db6f7f47e1f7873df67` |
| `minggarrisonssheet_29jan08_xls_u5f_04e2_564b329b` | `388526f0e4051b7dab009a2b` |
| `minggarrisonssheet_29jan08_xls_u5f_0e26_6517db9f` | `8954fb75495c29daba8913e1` |
| `ngia_dsg_codes_2017_03_15_ods_b18efa3f_6bd60cdd` | `a17e11edebb30546ef8c59b2` |
| `thdl_admareas_rev022401_xls_u5f_022a_b8028baf` | `68718f7e969e135ed4ef53f4` |
| `tib19pdb_orig_xls_u5f_7f99_c8e24baa` | `0399f12a3c5e7bfbff9141c2` |
| `u5f_1999_gb_pop_uce_xls_u5f_002a_a3451e8d` | `198b9dc7b0b5f82ed8021632` |
| `v3_ts_cnty_pts_gb_txt_d2cda36a_6e6d7b4b` | `e3c6067ce7ef80b506b58244` |
| `v4_1911_twn_pts_gbk_txt_u5f_2927_f1d47118` | `856459fd93936ff06cf49cfd` |
| `v4_1911_twn_pts_txt_u5f_657b_39e8ffc5` | `315126b65aeabd207ba90f2c` |
| `v4_data_dictionary_xlsx_dd751b18_325ff1b7` | `bed990c32f7c6f40a2bbaec0` |
| `v4_feature_types_xlsx_u5f_8d81_a853be95` | `828f674cff1fdec4eafa7d30` |
| `v4_time_cnty_pts_gbk_txt_dda42ad6_9b27ac84` | `9e5168d5e78e30c584811fb8` |
| `v4_time_cnty_pts_txt_u5f_8096_ecca25ba` | `4769c9b65413ee714ad7fcac` |
| `xtra_change_types_xlsx_u5f_7fad_086fafbf` | `e5213ad0101402c85630195e` |
| `xtra_contributors_xlsx_u5f_9756_16d8f600` | `e92d6b173d82b3e3d63bdbf2` |
| `xtra_date_rules_xlsx_df2b9f5f_71d63aa1` | `5940e0bfe16ac694f9158edb` |
| `xtra_geo_source_xlsx_e9c83d99_9d82ba50` | `5416ff0e9b5ee2c321cb15fb` |

证据文件：`_in/before-sha.tsv` / `_in/after-sha.tsv`（各 27 行，`name|sha256|bytes|lines`）

---

## 三、隔离验证结果

### 装载

```
STATUS=COMMITTED  TABLES=27  ROWS=103998
耗时 3.4 秒
```

### ① 逐表行数/列数/属主

```
tables loaded            : 27
total rows               : 103998  (期望 103998)
tables with any mismatch : 0
属主 27/27 = xiangrugu_loader
```

### ② 3,025 个字面 `'N'`，从 DB 查

```
chinaw_master_beta_xls_u5f_1f56_f9b85183 期望 2709 实际 2709
thdl_admareas_rev022401_xls_u5f_022a_b8028baf 期望 316 实际 316
合计 3025
```

**从数据库查出，不是从 payload 文本推断。** 全表 NULL 单元格数：**0**。

### ③ 4,256 处归零：DB 值 == 源 float 逐单元格

```
数值单元格比对 : 151041
失配          : 0
VERDICT: PASS
```

**判定方式（重要）**：159 列全部是 `text` 类型，DB 存的就是 payload 的字符。
判据是 `float(DB值) == 源 xls 单元格 float`，逐单元格，151041 个全覆盖。
**不是"payload 文本对"，是"DB 里的值对"。**

v1 的 4,256 处在此项下会全部失配；现在为 0。

---

## 四、完整正式命令

### 隔离实例（本盒已执行，3.4 秒，COMMITTED）

```bash
cd /opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work
python3 prod_entry_tabular_27.py \
  --artifacts /opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out/release-art \
  --connect-user postgres --expect-superuser true \
  --port 5442 --db xiangrugu \
  --password-container xrg-iso-tab45-pg \
  --baseline-tables '{"harv":0,"public":22}' \
  --baseline-rows '{"harv":0,"chgis":0}' \
  --out /opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out/iso-load-27.json
```

### 生产（本盒未执行，待授权）

```bash
cd /opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work
python3 prod_entry_tabular_27.py \
  --artifacts /opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out/release-art \
  --connect-user postgres --expect-superuser true \
  --port 5433 --db xiangrugu \
  --password-container pg32b \
  --out /opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out/prod-load-27.json
```

**生产命令不传 `--baseline-*`，使用内置生产基线**（harv 129 / 383,019，chgis 3,507）。
若目标实例与基线不符，GATE5 直接 STOP，不写入。

**先 `--dry-run` 再执行。**

---

## 五、门禁清单（14 道，全部保留自 114 入口）

| 门禁 | 内容 | 27 表适用性 |
|---|---|---|
| GATE1 | 目标实例：容器 id、端口映射、凭据存在 | 适用，未改 |
| GATE2 | 身份：db 名、session_user、superuser 声明 | 适用，未改 |
| GATE3 | 合同 sha + 27 份 payload 逐份 sha | 适用，常量改 27 表合同 |
| GATE4 | 目标表名冲突检查 | 适用，未改 |
| GATE5 | 既有 schema 表数与行数 == 基线 | 适用，基线改 harv 129 / 383,019 |
| GATE6 | nima 排除 | 适用，未改 |
| GATE7 | SET ROLE 双身份 | 适用，未改 |
| GATE8 | harv schema CREATE 权限 | 适用，未改 |
| GATE9 | 建表后属主 == xiangrugu_loader | 适用，未改 |
| CONSTRAINT1 | SET ROLE 在 BEGIN 之前 | 适用，未改 |
| CONSTRAINT2 | COMMIT 前 current_user 未漂移 | 适用，未改 |
| WRITE | 逐表行数 + 总行数 == 103,998 | 适用，常量改 103,998 |
| ROLLBACK | 任何失败整批回滚 | 适用，未改 |
| POST | COMMIT 后 schema 计数复核 | 适用，未改 |

**本盒对入口的三处改动：**

1. **合同结构适配**（GATE3 之后）：27 表合同以表名做 key、列名为字符串；114 合同带
   `target_schema`/`target_table`/typed columns。做一次规范化，**所有列声明为 `text`**
   —— payload 就是文本，声明 text 是陈述实际存储，不是断言没人验证过的类型。
   规范化时**校验 `len(columns) == ncols`**，不符即 STOP。

2. **基线可参数化**：`--baseline-tables` / `--baseline-rows`。生产默认值不变（是证据不是配置）。
   覆盖时在 evidence 记 `overridden: true` 并保留 `production_defaults`。
   **这是为了在隔离实例上真实测试 GATE5，不是放宽门禁。**

3. **GATE5 计数方式修正（真实缺陷）**：原实现从 `pg_class` 分组取 schema 表数，
   **空 schema 不出现在结果里，被当成 `None` 而非 `0`**——无法区分"schema 不存在"与"schema 为空"。
   改为 `pg_namespace LEFT JOIN pg_class`，空 schema 报 `0`。
   **此缺陷 114 入口同样存在；本盒发现并修正。**

---

## 六、生产只读预检（本盒实测）

```
cbdb 78 / harv 129 / chgis 3 / public 2
harv_rows   383,019
chgis_rows    3,507
harv oid      490097..492960
所有者        129/129  xiangrugu_loader
本批 27 表名冲突：0（查询结果 '(none)'）
```

**预期终态**：harv 156 表 / 487,017 行（129+27 / 383,019+103,998）

---

## 七、本盒新增的错误与修正（3 处）

| # | 错误 | 性质 |
|---|---|---|
| 1 | `numfmt-all.py` 不读 payload，只检查自己的渲染 | 验证器验证对象 != 交付物 |
| 2 | GATE5 用 `pg_class` 分组计数，空 schema 报 `None` | 入口真实缺陷，已修 |
| 3 | 合同 sha 用规范化哈希，入口用文件字节哈希 | 两套约定，对齐到文件字节（更严格） |

第 2 条是 114 入口就有的缺陷，本盒发现。

---
