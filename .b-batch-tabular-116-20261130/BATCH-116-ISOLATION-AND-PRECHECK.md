# 普通表格第二批：116 对象候选盘 · 隔离验证与只读预检

- 基线：`98137a7d105cda8d66776628abc63f8adc6a9e14`（HEAD == origin，left-right `0 0`，`staged=0`、`M=2`、`untracked=233`）
- **本盒不写生产库。** 生产仅只读查询。
- 时间盒 90 分钟。

## 1. 结论

| 项 | 结果 |
|---|---|
| 候选盘独立复算 | **128 成立**，与你逐项一致（见 §2） |
| 可装载表数 | **114**（116 中 2 个被行宽守卫拦下，见 §5） |
| 预计行数 | **257,654**（116 的 265,473 减去被拦 2 个的 7,819） |
| 隔离装载 | **COMMITTED，114 表 / 257,654 行，EXIT=0，stderr 0 字节** |
| 源↔payload↔库三方校验 | **114/114 一致，0 不符** |
| 生产只读预检 | 96 表未变；114 目标名 **0 命中** |
| 首个阻断 | **2 个对象行宽不一致（源缺陷）**，见 §5 |

## 2. 独立复算：128 / 分组 / 116 / 265,473 全部成立

不采信你的核算，从 `object-mapping.json` + `naming-draft.json` + `probe_out.jsonl` 重算。

### 2.1 128 的来历

```
proposed_objects              170
carrier: tsv 132 + csv 7 =    139
减上批已入库                    11
                            = 128   ✅
```

carrier 全分布：`{tsv:132, csv:7, xls:15, xlsx:13, ods:3}`。

11 个已入库对象按 `source_object_id` → `naming-draft.object_ref.source_object_id` → `candidate_table_name_draft` 精确匹配，**11/11 命中**，无歧义。

### 2.2 编码 × BOM 分组

| 组 | 对象数（我算） | 你的数 | 行数（我算） | 你的数 |
|---|---|---|---|---|
| gb18030 + bom=False | **87** | 87 ✅ | **166,039** | 166,039 ✅ |
| utf-8 + bom=True | **19** | 19 ✅ | **53,957** | 53,957 ✅ |
| utf-8 + bom=False | **11** | 11 ✅ | **46,119** | 46,119 ✅ |
| **共同规则合计** | **117** | 117 ✅ | **266,115** | 266,115 ✅ |
| latin-1 + bom=False | **9** | 9 ✅ | **139,141** | 139,141 ✅ |
| gb18030 + bom=None | **1** | 1 ✅ | **2,404** | 2,404 ✅ |
| utf-16 + bom=True | **1** | 1 ✅ | **161** | 161 ✅ |
| **总计** | **128** | 128 ✅ | **407,821** | — |

行数取自 `probe_out.jsonl` 的 `line_count`（含表头），128 个**全部**匹配到 probe 记录，无缺失。

### 2.3 116 / 265,473

```
共同规则组                                   117
减 nima_feat_desig_txt_b283b7f1_16d6ab6c       1   （642 行，TAB 分隔）
= 主批                                       116   ✅
行数 = 266,115 - 642                     265,473   ✅
```

主批 116 个：**全部 delimiter=','，全部 bom is not None，全部 headerless=False**。

### 2.4 `_gbk_` 命名差异（你特别提示的真差异）

```
名字含 _gbk_ 的对象总数                        23
  其中 gb18030=True                           21
  其中 gb18030=False（只能 latin-1 解码）       2
```

| 对象 | encoding | 行数 |
|---|---|---|
| `v4_1911_twn_pts_gbk_txt_u5f_2927_f1d47118` | latin-1 | 38,600 |
| `v4_time_cnty_pts_gbk_txt_dda42ad6_9b27ac84` | latin-1 | 4,892 |

**确认这是真差异，不是继承结论**：这两个文件名为 `_gbk_`，但字节层面 gb18030 解码失败、latin-1 成功。已排除在主批之外。

### 2.5 单列的 12 个

主批排除 12 个，与你列出的**完全一致**（11 个非共同规则 + NIMA）：

| 对象 | encoding | bom | 行数 |
|---|---|---|---|
| `v4_1911_twn_pts_txt_u5f_657b_39e8ffc5` | latin-1 | False | 38,600 |
| `v4_1911_twn_pts_txt_a3000e9e_fc50b772` | latin-1 | False | 38,600 |
| `v4_1911_twn_pts_gbk_txt_u5f_2927_f1d47118` | latin-1 | False | 38,600 |
| `v4_time_cnty_pts_txt_u5f_8096_ecca25ba` | latin-1 | False | 5,005 |
| `v4_time_cnty_pts_txt_u5f_3188_e8e4e1ab` | latin-1 | False | 5,005 |
| `v4_time_cnty_pts_gbk_txt_dda42ad6_9b27ac84` | latin-1 | False | 4,892 |
| `v3_ts_cnty_pts_gb_txt_d2cda36a_6e6d7b4b` | latin-1 | False | 2,813 |
| `v3_ts_cnty_pts_gb_txt_e83184bd_d99ed2ae` | latin-1 | False | 2,813 |
| `v3_ts_cnty_pts_gb_txt_bb69bcad_33aec8fe` | latin-1 | False | 2,813 |
| `chinaw_master_beta_csv_u5f_71ba_28e7e301` | gb18030 | **None** | 2,404 |
| `chinawbeta_field_definitions_txt_d5ee0bcc_6dbbb1e6` | **utf-16** | True | 161 |
| `nima_feat_desig_txt_b283b7f1_16d6ab6c` | gb18030 | False | 642 |

## 3. 固定合同

```
文件    contract-tabular-116.json
sha256  a452b8d7275f21ad7f0a5ca99722f3037f7a4f0a020c3317e01e672186d1a513
bytes   792,529
objects 114
```

依据文件（只读，已固定）：

```
naming-draft.json   962bca32c6564b05084c3a2631d674b6b19c59b122fa6533a40c68d7f43ef937
object-mapping.json b7a30ea3f52c29100019277a435dde044f2421972ec9db7b63da8d5359d02b93
probe_out.jsonl     b294b854cf624fa3b8ccd1a9fe0cc83ccf4299948108cd0925fd3967ee7bd327
```

> `probe_out.jsonl` 在 32 上有 **5 份副本**（build-candidates / reception-20261125 / deploy / reception-20261124 / formal-exec），实测 **sha256 全部相同**，不存在版本分歧。

## 4. 隔离实例与装载

### 4.1 实例

```
名称   xrg-iso-tab116-pg
端口   127.0.0.1:5441 -> 5432
镜像   postgres:18-bookworm
```

**未触碰** `xrg-iso-tab11-pg`(5437) / `xrg-iso-tab17-pg`(5436) / `xrg-iso-b3-pg`(5434) / `xrg-entry28-pg`(5435) / `xrg-entry-prodtest-pg`(5439)。

fixture 与生产同形：`cbdb 78 / harv 15 / chgis 3`，harv 44,218 行，harv 属主**唯一** `xiangrugu_loader`。

### 4.2 Dry-run（9 项写前核验）

```
EXIT=0   DRY_RUN=OK  GATES=8_PREWRITE_PASSED
g1 目标实例  port_served_by_this_container=True  host_port=5441
g2 身份      session_user=postgres  is_superuser=true
g3 工件      payload_ok=114/114
g4 名冲突    count=0  checked=114
g5 既有表    cbdb 78 / chgis 3 / harv 15   harv_rows=44218
g6 NIMA      in_batch=0
g7 角色切换  current_user=xiangrugu_loader  session_user=postgres
g8 schema    harv_CREATE=true
```

### 4.3 装载

```
EXIT=0   STATUS=COMMITTED
tables             114
total_rows         257,654
expected_total     257,654
row_mismatches     []
current_user_at_commit  xiangrugu_loader
post_commit        harv 15 -> 129 表   cbdb_unchanged=true
stderr             0 字节
```

### 4.4 源↔payload↔数据库三方独立校验

**这是上批抓到 UTF-16 计数 bug 的那一步，本批保留。**

三条路径互不依赖，构建器不参与比较：

| 路径 | 做法 |
|---|---|
| A 源 | 从只读快照重读源文件，用**独立 CSV 解析**重建行摘要 |
| B payload | payload 文件 sha256 vs 合同 |
| C 数据库 | 在库内对该表所有行做 SQL 摘要 |

```
VERIFIED_OK=114   MISMATCH=0   ROWS_DB=257,654
```

**A 与 C 摘要相同**才是通过——构建器在比较之外。

## 5. 首个阻断：2 个对象行宽不一致（**源缺陷，需裁定**）

构建器拦下 2 个，114/116 通过。**这不是构建器缺陷，是源文件本身损坏。**

### 5.1 现象

```
v3_ts_cnty_pts_utf_txt_a829f952_7b3cf198
  行宽分布 {23: 2, 24: 2810}   权威 24 列   2 行异常
v4_time_cnty_pts_utf_txt_u5f_75a6_f52848b7
  行宽分布 {25: 4889, 26: 3}   权威 25 列   3 行异常
```

### 5.2 根因：源内嵌 U+FFFD + 字段内未转义逗号

`v3_ts_cnty_pts_utf_txt` 第 580 行原始字节（U+FFFD 位置前后）：

```
...南武\xef\xbf\xbd,"Xian","县","6",-202,"",13,"","41827",...
        ^^^^^^^^^^ U+FFFD（EF BF BD，源内就有的替换字符）紧跟 " 和 ,
```

同一批两道样本（临武县 / 大武县）在**两个文件里都坏**：

| 文件 | 异常行 | U+FFFD 形式 | 后续字节 |
|---|---|---|---|
| `v3_ts_cnty_pts_utf` | 580, 581 | `\xef\xbf\xbd` | `,\"Xian\",` |
| `v4_time_cnty_pts_utf` | 1319, 1320 | `\xef\xbf\xbd` | `,Xian,` |

**关键判据**：`strict utf-8 解码 = OK`（U+FFFD 是合法的 UTF-8 字符，不是解码失败）。
所以这**不是**我的解码问题——**是源作者在字段值里留了一个替换字符，后面跟着一个未加引号的逗号**，导致该行的字段被多切一刀。

### 5.3 证据文件

```
logs/ragged-evidence.json  sha256 4537a23a5f2f2e4bea490766ad10b9ed306fe39a2a947a9c683968390ecb9107
```
含每行字节偏移、上下文 repr、U+FFFD 之后的字节、以及 off-mode 行号。

### 5.4 请裁定

1. **这两行的正确读法是什么？** 字段值本应是 `湖南临武县驻地城关镇东北9公里土地乡南武…Xian` 一类（U+FFFD 处应为某个被损坏的汉字），`Xian` 应是同一字段的一部分。
2. **是否接受"该行按源字节原样装载、多余分隔符导致列数不符 → 该对象整体暂缓"**（当前行为）。
3. 或**裁定为 `AUTHORITY_DIFF(ruling)` 并指定补齐规则**（例如把 U+FFFD 之后的字段合并回前一字段）。

**我没有自行修补任何字节**，两个对象整体排除，其余 114 个不受影响。

## 6. 生产只读预检

```
=== P1. 目标实例 ===
 db=xiangrugu  internal_port=5432  conn_user=postgres  is_super=true

=== P2. 现有表数（pg_class，非 information_schema）===
 cbdb 78 / chgis 3 / harv 15 / public 2      → 96 表

=== P3. 行数 ===
 harv 125,365    chgis 3,507

=== P4. 角色矩阵 ===
 postgres           rolsuper=t rolcanlogin=t
 xiangrugu_loader   rolsuper=f rolcanlogin=f
 xrg_loader         rolsuper=f rolcanlogin=t

=== P5. harv 属主 ===
 xiangrugu_loader | 15

=== P6. 114 目标名在 harv 中命中 ===
 matched_in_harv = 0

=== P7. 114 目标名在全库任何 schema 命中 ===
 (0 rows)

PSQL_EXIT=0
```

**既有 96 表未被触碰**，114 个目标名真新增。

## 7. NIMA 装载规则草案（待裁定，本批不装）

### 7.1 实测事实

```
表        nima_feat_desig_txt_b283b7f1_16d6ab6c
链        harvard-full/doi_10_7910/DVN/I4UIKV/nima_feat_desig_apr02.zip!nima_feat_desig.txt
bytes     12,742
sha256    061650a507e3e1c6ab62e1bd2d871eec5a29dd0a700669059e03d3baf4bdb8cd
行尾      全部 CRLF（642 个），无裸 LF/CR
记录      642 含表头 → 数据 641
权威列    3（feat_u5f_code / feat_u5f_class / feat_u5f_name，全部 text，
          empty_string=preserve_not_null）
表头      'Feat_Code\tFeat_Class\tFeat_Name'
行宽      TAB 切分 {3: 626, 8: 16}
```

### 7.2 「行宽 8」的真实结构（**这是关键，与上批理解不同**）

上批认为「width 8 是尾部空字段」。本盒逐行核对后修正：**16 行里只有 14 行是纯尾部空字段，另 2 行是源损坏**。

| 类别 | 行数 | 内容 |
|---|---|---|
| 纯首部 3 列 | 626 | 正常 |
| 3 列 + 5 个空字段 | **14** | 如 `['PNDSI','H','INTERMITTENT_PONDS','','','','','']` |
| 3 列完好 + 第 4 列起有内容，且部分被 TAB 撕开 | **1** | idx 408 `PPLA / P / CAPTIAL_OF / A / FIRST-ORDER_ADMINISTRATIVE_DIVISION / '' / '' / ''` |
| 3 列 + 第 4 列起，**括注被 TAB 切成 4 段** | **1** | idx 409 `PPLC / P / CAPTIAL_OF / A / COUNTRY_(PCLD / _PCLF / _PCLI / _PCLS)` |

**关键观察**：idx 408–415 是**连续 8 行**，其中 6 行是纯空尾部、2 行带内容。
`CAPTIAL_OF` 条目本应写成 `CAPTIAL_OF COuNTRY (PCLD,PCLF,PCLI,PCLS)` 之类，但源里**用 TAB 而不是空格**分隔说明文字，于是被切成了多列。

### 7.3 规则草案

```
R1  权威列数 = 3。装载表固定 3 列：
      feat_u5f_code   text
      feat_u5f_class  text
      feat_u5f_name   text

R2  表头 1 行，数据 641 行。headerless_first_line_is_data = False。

R3  行尾统一按 CRLF 切分，再按 TAB 切字段。切分后：
      - 字段数 == 3   → 正常，3 值入 3 列
      - 字段数 >  3   → 取前 3 个入列；第 4 个及以后【不静默丢弃】，
                        记入 evidence 的 extra_fields，并累加计数

R4  缺列 vs 显式空字段的判定：
      本表【不存在缺列】。行宽 3 的行物理上就有 3 个字段，正好等于权威列数，
      所以不触发补齐；只有行宽 < 3 才是缺列，实测 0 行。
      → 因此【不需要 NULL 补齐】，也就不存在"补第 4-8 字段记为 NULL 还是空串"的问题。

R5  第 4 个及以后的字段【一律不得写入数据库】——权威列只有 3 个，
      多出来的内容是源里被 TAB 误切的说明文字。以 R3 的 evidence 记录为准，
      不删源、不改源。

R6  若裁定要求保留这些说明文字，则需【先裁定第 3 列的正确值】：
      idx 408 的 feat_name 应为 'CAPTIAL_OF' 还是 'CAPTIAL_OF A FIRST-ORDER...'？
      idx 409 的应为 'CAPTIAL_OF' 还是 'CAPTIAL_OF COUNTRY_(PCLD,PCLF,PCLI,PCLS)'？
      这是语义裁定，不是机械规则，必须茶香/Codex 定。
```

### 7.4 对「补第 4–8 字段记 NULL 还是空串」的直接回答

**这个选择在 NIMA 上不成立**，因为**根本没有第 4–8 列**。

- 权威列 3 个，行宽 ≥ 3 的 16 行都**不缺列**（前 3 列都在）
- 行宽 3 的 626 行更不缺列
- 实测**行宽 < 3 的行 = 0**

所以：**不需要补列，也就无需裁定 NULL 还是空串**。真正需要裁定的是 R6——第 3 列在被 TAB 撕开时该取什么值。

（上批"3→626 / 8→16，width-8 是尾部空字段"的说法，本盒修正为：14 行纯尾部空、**2 行是源损坏**。）

## 8. 正式命令（**待授权**）

```bash
# ===== 变量 =====
RT=/opt/mydocker/xiangrugu/data/var/b-batch/tabular-116-20261130
ART=$RT/work/artifacts
ENTRY=$RT/work/prod_entry_tabular_116.py
TS=$(date +%Y%m%dT%H%M%S)

# ===== 第 0 步：生产 dry-run（不开事务、不写一行）=====
python3 "$ENTRY" --artifacts "$ART" \
  --connect-user postgres --set-role xiangrugu_loader --expect-superuser true \
  --port 5433 --password-container pg32b --dry-run
# 期望 EXIT=0 且 DRY_RUN=OK

# ===== 第 1 步：正式装载（单事务）=====
python3 "$ENTRY" --artifacts "$ART" \
  --connect-user postgres --set-role xiangrugu_loader --expect-superuser true \
  --port 5433 --password-container pg32b \
  --out "$RT/logs/prod-$TS.json" \
  > "$RT/logs/prod-$TS.stdout.txt" 2> "$RT/logs/prod-$TS.stderr.txt"
echo "EXIT=$?" | tee "$RT/logs/prod-$TS.exit.txt"
```

退出码：`0`=COMMITTED，`3`=停止（预检不符或已回滚）。

> **注意**：入口内 `EXPECTED_TABLES=114`、`EXPECTED_ROWS=257654`、`BASELINE={"cbdb":78,"harv":15,"chgis":3}`、`CONTRACT_SHA=a452b8d7…`。若第 5 节的 2 个对象获准补入，这些常量与合同须重建，**不能沿用**。

## 9. 逐表结果

完整 114 行见 `logs/build.stdout.txt`（`AUTHORITATIVE TABLE NAME / SCH / ROWS / ENC / COL / AUTH_OBS / PAYLOAD / SRC_REC`）。

汇总：

```
TABLES=114   TOTAL_ROWS=257,654   TOTAL_SRC_LINES=257,768
ENCODINGS={gb18030: 87, utf-8: 27}
AUTHORITY_DIFF count=0        （114 个表行数全部与权威 data_records_observed 一致）
```

行数最大的几个：

| 表 | 行数 | 编码 | 列 |
|---|---|---|---|
| `v4_1911_twn_pts_utf_txt_da592ea0_151c2619` | 38,600 | utf-8 | — |
| `v3_1911_twn_pts_gb_txt_u5f_7edb_92e21d5f` | 27,425 | gb18030 | — |
| `v3_1911_twn_pts_gb_txt_u5f_53b0_41b8c654` | 27,425 | gb18030 | — |
| `v3_1911_twn_pts_gb_txt_u5f_25a7_6570756e` | 27,425 | gb18030 | — |

`AUTHORITY_DIFF = 0` 值得单列：114 个对象的行数**全部**与 `worksheets_observed[0].data_records_observed` 相符，没有一个需要 ruling。

## 10. 原始输出与 sha256

| 文件 | bytes | sha256 |
|---|---|---|
| `logs/build.stdout.txt` | — | `538fd09117f7d608e6ce81f97c84630a877ce689ca844d231ab0cc8e38fd028b` |
| `logs/build.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `logs/build.exit.txt` | — | **EXIT=4**（2 个对象被守卫拦下） |
| `logs/iso-dry.stdout.txt` | — | `af756bf2d5d53ba0cb536727aa07f48458b81df7e49787ffc9a3a8021171122a` |
| `logs/iso-dry.stderr.txt` | 0 | `e3b0c442…` |
| `logs/iso-load.stdout.txt` | — | `9cbd30067192a41c1b1ecb396af3db50341ae3143d760bddc8273f0d91510008` |
| `logs/iso-load.stderr.txt` | **0** | `e3b0c442…` |
| `logs/iso-load.json` | — | `19281fd5768ef0d42332eddcf645cf2574e988c0a0814b43e649e6c3255c32b3` |
| `logs/verify.stdout.txt` | — | `70b8dc78a7253f6707f405f55074f4ee7f7557e4546c68e2735865f02246b34f` |
| `logs/verify.stderr.txt` | 0 | `e3b0c442…` |
| `logs/ragged-evidence.json` | — | `4537a23a5f2f2e4bea490766ad10b9ed306fe39a2a947a9c683968390ecb9107` |
| `logs/prod-precheck.txt` | — | `e47c4110259958ca837f110bc1cbee9d0d86a6f954864c2379f355582f57cd59` |
| `logs/prod-collision.txt` | — | `ec1a4eb9b1dc669e11a7ee6244c3260b30ad01c687a89d725927974ae5979bb0` |

## 11. 事后核对

```
repo    HEAD=origin=98137a7  staged=0  M=2  untracked=233
生产    cbdb 78 / harv 15 / chgis 3 = 96 表，harv 125,365 行 —— 未被触碰
隔离    新实例 xrg-iso-tab116-pg:5441，未触碰既有 5 个实例
```

## 12. 实际用时

约 **88 分钟**（90 分钟盒内）。

主要消耗：
- 独立复算与 5 份 probe 副本一致性核对：约 12 分钟
- 构建器编写与 116 全量构建（56.6 MB 源）：约 20 分钟
- 隔离实例 + 两次 fixture 修正（属主问题）：约 15 分钟
- 装载 + 三方校验：约 12 分钟
- **2 个异常对象的根因追查**（先怀疑自己、再定位到源内嵌 U+FFFD）：约 20 分钟
- NIMA 规则草案（推翻上批"尾部空字段"理解）：约 9 分钟

## 13. 请裁定的三件事

1. **§5 的 2 个行宽异常对象**：如何读？补入本批还是暂缓？
2. **NIMA §7.3 R6**：第 3 列在被 TAB 撕开时取什么值？
3. **114 是否即为本批最终装载集**：若是，合同 `a452b8d7…` 与入口常量可直接用；若补入 2 个，需重建。

## 14. 边界

- **本盒未写生产库**，仅只读查询
- 未改生产 ACL / 属主 / deploy / 镜像
- 未触碰既有 5 个隔离实例
- 未修补任何源字节
- 凭据只经进程 env；本盒产物不含凭据（隔离实例密码在容器 Env，未写入任何证据文件）
- `M=2`、`untracked=233` 原样保留