# 回退清单：116 批 114 张表

- 基线 `ba04f6fdd0275bedd2abaf0d7ccdb12c9fb9c17c`（HEAD == origin）
- 合同 `contract-tabular-116.json` sha256 `a452b8d7275f21ad7f0a5ca99722f3037f7a4f0a020c3317e01e672186d1a513`
- **本批尚未执行生产装载。** 本清单是申请授权的必要附件。
- 裁定 3 已确认：**114 即本批最终装载集**，合同与入口常量不重建。

## 1. 预期终态

```
harv   15 + 114 = 129 表
行数   125,365 + 257,654 = 383,019
cbdb   78 不变
chgis   3 不变
```

## 2. 114 张表精确清单

schema 全部为 `harv`，表名全部由权威 `naming-draft.json` 的
`candidate_table_name_draft` 固定，非本盒自拟。

| # | schema | 表名 | 行数 | 列 | 编码 |
|---|---|---|---|---|---|
| 1 | `harv` | `ts_pref_pgn_gb_txt_f22fb0fb_3bf34f18` | 1,989 | 23 | gb18030 |
| 2 | `harv` | `ts_pref_pgn_gb_txt_f56a2ae5_db277a2d` | 1,989 | 23 | gb18030 |
| 3 | `harv` | `ts_pref_pgn_gb_txt_u5f_00b5_b74ced0b` | 1,989 | 23 | gb18030 |
| 4 | `harv` | `ts_pref_pgn_gb_txt_u5f_65c6_1f6b5c4c` | 1,989 | 23 | gb18030 |
| 5 | `harv` | `ts_pref_pgn_utf_txt_u5f_1e15_e8d4425b` | 1,989 | 23 | utf-8 |
| 6 | `harv` | `v3_1911_cnty_pgn_txt_u5f_2841_e25690ed` | 1,191 | 24 | gb18030 |
| 7 | `harv` | `v3_1911_cnty_pgn_txt_u5f_8e03_9272b6b1` | 1,191 | 24 | gb18030 |
| 8 | `harv` | `v3_1911_cnty_pts_draft_feb05_txt_bc61af48_934f82a8` | 1,136 | 23 | gb18030 |
| 9 | `harv` | `v3_1911_cnty_pts_draft_feb05_txt_u5f_7f1a_a461a730` | 1,136 | 23 | gb18030 |
| 10 | `harv` | `v3_1911_pref_pgn_gb_txt_e3de6967_5a455f8c` | 202 | 25 | gb18030 |
| 11 | `harv` | `v3_1911_pref_pgn_txt_bdaee3bc_3a433232` | 202 | 25 | gb18030 |
| 12 | `harv` | `v3_1911_pref_pts_gb_txt_b474fc0f_b5b6970a` | 212 | 29 | gb18030 |
| 13 | `harv` | `v3_1911_pref_pts_gb_txt_e89b1092_18aeb7fb` | 212 | 29 | gb18030 |
| 14 | `harv` | `v3_1911_pref_pts_gb_txt_u5f_10d1_062d9a1e` | 212 | 29 | gb18030 |
| 15 | `harv` | `v3_1911_pref_pts_utf_txt_f6701468_869aa63c` | 212 | 29 | utf-8 |
| 16 | `harv` | `v3_1911_prov_pgn_txt_e1105e86_a64743e9` | 13 | 18 | gb18030 |
| 17 | `harv` | `v3_1911_prov_pgn_txt_u5f_3611_e7e6138d` | 13 | 18 | gb18030 |
| 18 | `harv` | `v3_1911_prov_pts_txt_u5f_1b10_fd460485` | 14 | 23 | gb18030 |
| 19 | `harv` | `v3_1911_prov_pts_txt_u5f_6755_8d89fdf3` | 14 | 23 | gb18030 |
| 20 | `harv` | `v3_1911_twn_pts_gb_txt_u5f_25a7_6570756e` | 27,424 | 29 | gb18030 |
| 21 | `harv` | `v3_1911_twn_pts_gb_txt_u5f_53b0_41b8c654` | 27,424 | 29 | gb18030 |
| 22 | `harv` | `v3_1911_twn_pts_gb_txt_u5f_7edb_92e21d5f` | 27,424 | 29 | gb18030 |
| 23 | `harv` | `v3_1911_twn_pts_utf_txt_u5f_616d_de07b493` | 27,424 | 29 | utf-8 |
| 24 | `harv` | `v3_time_prov_pts_gb_txt_ca02613c_8160ec63` | 312 | 23 | gb18030 |
| 25 | `harv` | `v3_time_prov_pts_utf_txt_bd183b5c_8ec361b8` | 312 | 23 | utf-8 |
| 26 | `harv` | `v3_ts_pref_pt_gb_txt_d9aad104_f3de525d` | 1,223 | 24 | gb18030 |
| 27 | `harv` | `v3_ts_pref_pt_gb_txt_de4d41a9_3a669982` | 1,223 | 24 | gb18030 |
| 28 | `harv` | `v3_ts_pref_pt_gb_txt_u5f_8639_3b74a7c5` | 1,223 | 24 | gb18030 |
| 29 | `harv` | `v3_ts_pref_pt_utf_txt_ba479bee_45e352d2` | 1,223 | 24 | utf-8 |
| 30 | `harv` | `v4_1820_cnty_pts_gbk_txt_e633cf3c_2b996cc0` | 1,859 | 29 | gb18030 |
| 31 | `harv` | `v4_1820_cnty_pts_txt_bcc0bff5_0b0bf58a` | 1,859 | 28 | gb18030 |
| 32 | `harv` | `v4_1820_cnty_pts_txt_ceb53ef7_f006b71a` | 1,859 | 28 | gb18030 |
| 33 | `harv` | `v4_1820_cnty_pts_utf_txt_b556a225_bb6b4cb8` | 1,859 | 29 | utf-8 |
| 34 | `harv` | `v4_1820_lks_pgn_gbk_txt_ed7141f8_0a07aa94` | 370 | 8 | gb18030 |
| 35 | `harv` | `v4_1820_lks_pgn_txt_u5f_1fe8_ff90cb6d` | 357 | 6 | gb18030 |
| 36 | `harv` | `v4_1820_lks_pgn_txt_u5f_3fc0_e69eb49d` | 357 | 6 | gb18030 |
| 37 | `harv` | `v4_1820_lks_pgn_utf_txt_u5f_5939_5133186e` | 370 | 8 | utf-8 |
| 38 | `harv` | `v4_1820_pref_pgn_gbk_txt_bdf96c01_46ceb5bd` | 320 | 27 | gb18030 |
| 39 | `harv` | `v4_1820_pref_pgn_txt_a4c3580a_65fd66da` | 320 | 30 | gb18030 |
| 40 | `harv` | `v4_1820_pref_pgn_txt_a6d94d4c_79d3f117` | 320 | 30 | gb18030 |
| 41 | `harv` | `v4_1820_pref_pgn_utf_txt_u5f_1801_6cf098ba` | 320 | 27 | utf-8 |
| 42 | `harv` | `v4_1820_pref_pts_gbk_txt_u5f_76cb_beee44f9` | 301 | 29 | gb18030 |
| 43 | `harv` | `v4_1820_pref_pts_txt_u5f_2c7a_5970c4cd` | 301 | 28 | gb18030 |
| 44 | `harv` | `v4_1820_pref_pts_txt_u5f_76b4_5c60f2fc` | 301 | 28 | gb18030 |
| 45 | `harv` | `v4_1820_pref_pts_utf_txt_u5f_0255_06f6fb1d` | 301 | 29 | utf-8 |
| 46 | `harv` | `v4_1820_prov_pgn_gbk_txt_u5f_1a0a_463b07b7` | 32 | 17 | gb18030 |
| 47 | `harv` | `v4_1820_prov_pgn_txt_d3ad10b2_9bba7c63` | 32 | 30 | gb18030 |
| 48 | `harv` | `v4_1820_prov_pgn_txt_u5f_4651_41f58890` | 32 | 30 | gb18030 |
| 49 | `harv` | `v4_1820_prov_pgn_utf_txt_u5f_43df_03c9f625` | 32 | 15 | utf-8 |
| 50 | `harv` | `v4_1820_prov_pts_gbk_txt_u5f_81d5_d3361517` | 24 | 25 | gb18030 |
| 51 | `harv` | `v4_1820_prov_pts_txt_b79c6c59_1cea592b` | 24 | 28 | gb18030 |
| 52 | `harv` | `v4_1820_prov_pts_txt_u5f_48b6_0e24a717` | 24 | 28 | gb18030 |
| 53 | `harv` | `v4_1820_prov_pts_utf_txt_u5f_6724_a351250f` | 24 | 25 | utf-8 |
| 54 | `harv` | `v4_1820_rvr_lin_gbk_txt_b944d9dc_aea1d01e` | 2,778 | 9 | gb18030 |
| 55 | `harv` | `v4_1820_rvr_lin_txt_u5f_2321_1530a62f` | 2,760 | 6 | gb18030 |
| 56 | `harv` | `v4_1820_rvr_lin_txt_u5f_8fa8_e4db8247` | 2,760 | 6 | gb18030 |
| 57 | `harv` | `v4_1820_rvr_lin_utf_txt_u5f_335c_11175e99` | 2,778 | 9 | utf-8 |
| 58 | `harv` | `v4_1820_twn_pts_gbk_txt_aba6d1ed_eee2b643` | 8,659 | 31 | gb18030 |
| 59 | `harv` | `v4_1820_twn_pts_txt_u5f_01fa_da9dcd8e` | 8,659 | 30 | gb18030 |
| 60 | `harv` | `v4_1820_twn_pts_txt_u5f_45c6_3e8b901b` | 8,659 | 30 | gb18030 |
| 61 | `harv` | `v4_1820_twn_pts_utf_txt_c04a432a_ffa8c915` | 8,659 | 31 | utf-8 |
| 62 | `harv` | `v4_1911_cnty_pgn_gbk_txt_u5f_83d8_a6e407f7` | 1,502 | 30 | gb18030 |
| 63 | `harv` | `v4_1911_cnty_pgn_txt_u5f_0954_b87a99fd` | 1,502 | 27 | gb18030 |
| 64 | `harv` | `v4_1911_cnty_pgn_txt_u5f_5528_7d5fcd0c` | 1,502 | 27 | gb18030 |
| 65 | `harv` | `v4_1911_cnty_pgn_utf_txt_ce9e1e1d_352f907e` | 1,502 | 30 | utf-8 |
| 66 | `harv` | `v4_1911_cnty_pts_gbk_txt_ecee7d08_62ad3241` | 1,426 | 30 | gb18030 |
| 67 | `harv` | `v4_1911_cnty_pts_txt_u5f_1479_2c930b3a` | 1,426 | 29 | gb18030 |
| 68 | `harv` | `v4_1911_cnty_pts_txt_u5f_165a_fbe8af06` | 1,426 | 29 | gb18030 |
| 69 | `harv` | `v4_1911_cnty_pts_utf_txt_u5f_8d24_b94c4298` | 1,426 | 30 | utf-8 |
| 70 | `harv` | `v4_1911_pref_pgn_gbk_txt_c5e71898_bb4a3cd6` | 267 | 30 | gb18030 |
| 71 | `harv` | `v4_1911_pref_pgn_txt_ea4643e1_3012d056` | 267 | 27 | gb18030 |
| 72 | `harv` | `v4_1911_pref_pgn_txt_u5f_997c_ebde6c94` | 267 | 27 | gb18030 |
| 73 | `harv` | `v4_1911_pref_pgn_utf_txt_d2508fb3_56fcedfe` | 267 | 30 | utf-8 |
| 74 | `harv` | `v4_1911_pref_pts_gbk_txt_u5f_6560_3aec21af` | 270 | 31 | gb18030 |
| 75 | `harv` | `v4_1911_pref_pts_txt_beeec2c1_3343f710` | 270 | 29 | gb18030 |
| 76 | `harv` | `v4_1911_pref_pts_txt_u5f_0661_0bc3384b` | 270 | 29 | gb18030 |
| 77 | `harv` | `v4_1911_pref_pts_utf_txt_u5f_0175_fdf37e60` | 270 | 31 | utf-8 |
| 78 | `harv` | `v4_1911_prov_pgn_gbk_txt_u5f_1ded_a92ea989` | 18 | 30 | gb18030 |
| 79 | `harv` | `v4_1911_prov_pgn_txt_u5f_2f0a_27d571b9` | 18 | 27 | gb18030 |
| 80 | `harv` | `v4_1911_prov_pgn_txt_u5f_572f_792fa8e9` | 18 | 27 | gb18030 |
| 81 | `harv` | `v4_1911_prov_pgn_utf_txt_u5f_436c_35cb346b` | 18 | 30 | utf-8 |
| 82 | `harv` | `v4_1911_prov_pts_gbk_txt_d114ad1c_52c0e926` | 17 | 29 | gb18030 |
| 83 | `harv` | `v4_1911_prov_pts_txt_af13f27d_ab768bc8` | 17 | 27 | gb18030 |
| 84 | `harv` | `v4_1911_prov_pts_txt_u5f_5b41_33937fec` | 17 | 27 | gb18030 |
| 85 | `harv` | `v4_1911_prov_pts_utf_txt_u5f_39cc_b27f50ec` | 17 | 29 | utf-8 |
| 86 | `harv` | `v4_1911_twn_pts_utf_txt_da592ea0_151c2619` | 38,599 | 30 | utf-8 |
| 87 | `harv` | `v4_1997_prov_pgn_gbk_txt_bf51e918_8c2b89a1` | 34 | 4 | gb18030 |
| 88 | `harv` | `v4_1997_prov_pgn_utf_txt_u5f_75b4_9cd27e03` | 34 | 4 | utf-8 |
| 89 | `harv` | `v4_time_fujian_cnty_pgn_txt_u5f_540f_32ab16b7` | 148 | 22 | gb18030 |
| 90 | `harv` | `v4_time_fujian_cnty_pgn_txt_u5f_9978_1d958a39` | 148 | 22 | gb18030 |
| 91 | `harv` | `v4_time_pref_pgn_gbk_txt_u5f_5c86_a8d49519` | 2,016 | 26 | gb18030 |
| 92 | `harv` | `v4_time_pref_pgn_txt_u5f_1206_ba9a8046` | 2,016 | 21 | gb18030 |
| 93 | `harv` | `v4_time_pref_pgn_txt_u5f_9623_2065f62d` | 2,016 | 21 | gb18030 |
| 94 | `harv` | `v4_time_pref_pgn_utf_txt_u5f_43c8_3fa5b16e` | 2,016 | 26 | utf-8 |
| 95 | `harv` | `v4_time_pref_pts_gbk_txt_u5f_7f14_b21770f6` | 1,232 | 25 | gb18030 |
| 96 | `harv` | `v4_time_pref_pts_txt_fab81584_b43aa837` | 1,232 | 23 | gb18030 |
| 97 | `harv` | `v4_time_pref_pts_txt_u5f_1e7a_c800faa5` | 1,232 | 23 | gb18030 |
| 98 | `harv` | `v4_time_pref_pts_utf_txt_f8eea570_9054d5ed` | 1,232 | 25 | utf-8 |
| 99 | `harv` | `v4_time_prov_pgn_gbk_txt_u5f_16de_1ac5bf69` | 489 | 26 | gb18030 |
| 100 | `harv` | `v4_time_prov_pgn_txt_u5f_6552_07d616b5` | 489 | 21 | gb18030 |
| 101 | `harv` | `v4_time_prov_pgn_txt_u5f_90bb_d1df66fa` | 489 | 21 | gb18030 |
| 102 | `harv` | `v4_time_prov_pgn_utf_txt_u5f_141d_e8278215` | 489 | 26 | utf-8 |
| 103 | `harv` | `v4_time_prov_pts_gbk_txt_u5f_6239_7ca371c8` | 312 | 25 | gb18030 |
| 104 | `harv` | `v4_time_prov_pts_txt_fc87837c_9f5cf3a3` | 312 | 23 | gb18030 |
| 105 | `harv` | `v4_time_prov_pts_txt_u5f_5241_d85be0d6` | 312 | 23 | gb18030 |
| 106 | `harv` | `v4_time_prov_pts_utf_txt_u5f_8e12_7af1b47f` | 312 | 25 | utf-8 |
| 107 | `harv` | `v4_time_reg_pgn_gbk_txt_e81177cc_449c0abb` | 11 | 24 | gb18030 |
| 108 | `harv` | `v4_time_reg_pgn_txt_u5f_1743_c13a40b8` | 11 | 19 | gb18030 |
| 109 | `harv` | `v4_time_reg_pgn_txt_u5f_8fed_488540ca` | 11 | 19 | gb18030 |
| 110 | `harv` | `v4_time_reg_pgn_utf_txt_ef4c4c55_46c41788` | 11 | 24 | utf-8 |
| 111 | `harv` | `v4_time_reg_pts_gbk_txt_u5f_1817_fbc33b89` | 6 | 23 | gb18030 |
| 112 | `harv` | `v4_time_reg_pts_txt_dbb842a2_5db21a1e` | 6 | 21 | gb18030 |
| 113 | `harv` | `v4_time_reg_pts_txt_u5f_8869_93df8c4d` | 6 | 21 | gb18030 |
| 114 | `harv` | `v4_time_reg_pts_utf_txt_u5f_19ad_1a72374d` | 6 | 23 | utf-8 |
| | | **合计 114 张** | **257,654** | | |

## 3. 与既有 15 张 harv 表如何区分

### 3.1 先排除一个不可用的判据

**`harvard_` 前缀不能用作判据。** 实测：

```
既有 15 张 harv 表中，只有 4 张以 harvard_ 开头：
   harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___1334a175
   harvard_u2f_tab__academy_u5f_data_u2e_tab
   harvard_u2f_tab__index_u5f_of_u5f_the_u5f_complete_u5__300c7027
   harvard_u2f_tab__writings_u20_of_u20_the_u20_19c_u20___7866bf2d
另外 11 张（上批入库）没有此前缀：
   china_chron_…  chinaw_master_beta_…  chinawbeta_…  hist_sites_…  majorchinaperiods_…
   minggarrisonssheet_…  ngia_dsg_codes_…  tan_gbk_names1_…  tan_gbk_names2_…
   tib19pdb_orig_…  tibet_twns_2009_…
```

本批 114 张**同样没有** `harvard_` 前缀，命名形态与上批那 11 张一致。
所以前缀不但区分不了本批与既有表，**连"上批 vs 本批"都分不开**。

实测辅助事实：
```
本批 114 × 既有 15 的交集       = 0
前缀包含冲突对（互相 startswith）= 0
本批首段分布                    = v4:85 / v3:24 / ts:5
```

### 3.2 判据一：oid 区间（辅助判据）

```
实测既有 15 张 harv 表的 oid：
   490097 … 490202   （最初 4 张 harvard_*）
   492330 … 492380   （上批 11 张，步长 5）

本批 114 张装载时 oid 必然 > 492380（同库 oid 单调递增）
```

**判据**：`pg_class.oid > 492380 AND nspname='harv' AND relkind='r'` → 本批。

**这是必要不充分条件**：若将来另有批次在此之后装载，该判据会把它们一并框进来。
所以必须配合判据二。

### 3.3 判据二：执行前表名快照 ＋ 差集（主判据，最可靠）

```sql
-- 执行前
CREATE TABLE xrg_harv_pre AS
SELECT c.oid, c.relname FROM pg_class c
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='harv' AND c.relkind='r';

-- 执行后取差集，期望恰好 114 行且与 §2 清单逐一相同
SELECT c.relname, c.oid FROM pg_class c
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='harv' AND c.relkind='r'
  AND c.oid NOT IN (SELECT oid FROM xrg_harv_pre)
ORDER BY c.oid;
```

### 3.4 判据三：白名单精确列举（回退实际使用）

回退时**不用 LIKE、不用区间、不用模式匹配**，按 §2 的 114 个全名逐条 `DROP`。
理由：`v4_` 开头 85 张、`v3_` 24 张、`ts_` 5 张——**模式匹配极易误伤**。

### 3.5 执行前快照（本盒已固定）

```
文件    logs/harv-snapshot-pre.txt
sha256  fe159eee88f7c02ff9302f95f6f8facae7ac02a82a53ef538d512eecb31e9525
内容    既有 15 张的 relname / oid / relfilenode / rows / owner
      既有 oid 范围 490097 .. 492380
```

## 4. 回退 SQL（**不在入口内，须另行授权**）

逐条精确 `DROP`，全部限定 `harv` schema。

```sql
DROP TABLE IF EXISTS "harv"."ts_pref_pgn_gb_txt_f22fb0fb_3bf34f18";
DROP TABLE IF EXISTS "harv"."ts_pref_pgn_gb_txt_f56a2ae5_db277a2d";
DROP TABLE IF EXISTS "harv"."ts_pref_pgn_gb_txt_u5f_00b5_b74ced0b";
DROP TABLE IF EXISTS "harv"."ts_pref_pgn_gb_txt_u5f_65c6_1f6b5c4c";
DROP TABLE IF EXISTS "harv"."ts_pref_pgn_utf_txt_u5f_1e15_e8d4425b";
DROP TABLE IF EXISTS "harv"."v3_1911_cnty_pgn_txt_u5f_2841_e25690ed";
DROP TABLE IF EXISTS "harv"."v3_1911_cnty_pgn_txt_u5f_8e03_9272b6b1";
DROP TABLE IF EXISTS "harv"."v3_1911_cnty_pts_draft_feb05_txt_bc61af48_934f82a8";
DROP TABLE IF EXISTS "harv"."v3_1911_cnty_pts_draft_feb05_txt_u5f_7f1a_a461a730";
DROP TABLE IF EXISTS "harv"."v3_1911_pref_pgn_gb_txt_e3de6967_5a455f8c";
DROP TABLE IF EXISTS "harv"."v3_1911_pref_pgn_txt_bdaee3bc_3a433232";
DROP TABLE IF EXISTS "harv"."v3_1911_pref_pts_gb_txt_b474fc0f_b5b6970a";
DROP TABLE IF EXISTS "harv"."v3_1911_pref_pts_gb_txt_e89b1092_18aeb7fb";
DROP TABLE IF EXISTS "harv"."v3_1911_pref_pts_gb_txt_u5f_10d1_062d9a1e";
DROP TABLE IF EXISTS "harv"."v3_1911_pref_pts_utf_txt_f6701468_869aa63c";
DROP TABLE IF EXISTS "harv"."v3_1911_prov_pgn_txt_e1105e86_a64743e9";
DROP TABLE IF EXISTS "harv"."v3_1911_prov_pgn_txt_u5f_3611_e7e6138d";
DROP TABLE IF EXISTS "harv"."v3_1911_prov_pts_txt_u5f_1b10_fd460485";
DROP TABLE IF EXISTS "harv"."v3_1911_prov_pts_txt_u5f_6755_8d89fdf3";
DROP TABLE IF EXISTS "harv"."v3_1911_twn_pts_gb_txt_u5f_25a7_6570756e";
DROP TABLE IF EXISTS "harv"."v3_1911_twn_pts_gb_txt_u5f_53b0_41b8c654";
DROP TABLE IF EXISTS "harv"."v3_1911_twn_pts_gb_txt_u5f_7edb_92e21d5f";
DROP TABLE IF EXISTS "harv"."v3_1911_twn_pts_utf_txt_u5f_616d_de07b493";
DROP TABLE IF EXISTS "harv"."v3_time_prov_pts_gb_txt_ca02613c_8160ec63";
DROP TABLE IF EXISTS "harv"."v3_time_prov_pts_utf_txt_bd183b5c_8ec361b8";
DROP TABLE IF EXISTS "harv"."v3_ts_pref_pt_gb_txt_d9aad104_f3de525d";
DROP TABLE IF EXISTS "harv"."v3_ts_pref_pt_gb_txt_de4d41a9_3a669982";
DROP TABLE IF EXISTS "harv"."v3_ts_pref_pt_gb_txt_u5f_8639_3b74a7c5";
DROP TABLE IF EXISTS "harv"."v3_ts_pref_pt_utf_txt_ba479bee_45e352d2";
DROP TABLE IF EXISTS "harv"."v4_1820_cnty_pts_gbk_txt_e633cf3c_2b996cc0";
DROP TABLE IF EXISTS "harv"."v4_1820_cnty_pts_txt_bcc0bff5_0b0bf58a";
DROP TABLE IF EXISTS "harv"."v4_1820_cnty_pts_txt_ceb53ef7_f006b71a";
DROP TABLE IF EXISTS "harv"."v4_1820_cnty_pts_utf_txt_b556a225_bb6b4cb8";
DROP TABLE IF EXISTS "harv"."v4_1820_lks_pgn_gbk_txt_ed7141f8_0a07aa94";
DROP TABLE IF EXISTS "harv"."v4_1820_lks_pgn_txt_u5f_1fe8_ff90cb6d";
DROP TABLE IF EXISTS "harv"."v4_1820_lks_pgn_txt_u5f_3fc0_e69eb49d";
DROP TABLE IF EXISTS "harv"."v4_1820_lks_pgn_utf_txt_u5f_5939_5133186e";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pgn_gbk_txt_bdf96c01_46ceb5bd";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pgn_txt_a4c3580a_65fd66da";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pgn_txt_a6d94d4c_79d3f117";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pgn_utf_txt_u5f_1801_6cf098ba";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pts_gbk_txt_u5f_76cb_beee44f9";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pts_txt_u5f_2c7a_5970c4cd";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pts_txt_u5f_76b4_5c60f2fc";
DROP TABLE IF EXISTS "harv"."v4_1820_pref_pts_utf_txt_u5f_0255_06f6fb1d";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pgn_gbk_txt_u5f_1a0a_463b07b7";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pgn_txt_d3ad10b2_9bba7c63";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pgn_txt_u5f_4651_41f58890";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pgn_utf_txt_u5f_43df_03c9f625";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pts_gbk_txt_u5f_81d5_d3361517";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pts_txt_b79c6c59_1cea592b";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pts_txt_u5f_48b6_0e24a717";
DROP TABLE IF EXISTS "harv"."v4_1820_prov_pts_utf_txt_u5f_6724_a351250f";
DROP TABLE IF EXISTS "harv"."v4_1820_rvr_lin_gbk_txt_b944d9dc_aea1d01e";
DROP TABLE IF EXISTS "harv"."v4_1820_rvr_lin_txt_u5f_2321_1530a62f";
DROP TABLE IF EXISTS "harv"."v4_1820_rvr_lin_txt_u5f_8fa8_e4db8247";
DROP TABLE IF EXISTS "harv"."v4_1820_rvr_lin_utf_txt_u5f_335c_11175e99";
DROP TABLE IF EXISTS "harv"."v4_1820_twn_pts_gbk_txt_aba6d1ed_eee2b643";
DROP TABLE IF EXISTS "harv"."v4_1820_twn_pts_txt_u5f_01fa_da9dcd8e";
DROP TABLE IF EXISTS "harv"."v4_1820_twn_pts_txt_u5f_45c6_3e8b901b";
DROP TABLE IF EXISTS "harv"."v4_1820_twn_pts_utf_txt_c04a432a_ffa8c915";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pgn_gbk_txt_u5f_83d8_a6e407f7";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pgn_txt_u5f_0954_b87a99fd";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pgn_txt_u5f_5528_7d5fcd0c";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pgn_utf_txt_ce9e1e1d_352f907e";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pts_gbk_txt_ecee7d08_62ad3241";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pts_txt_u5f_1479_2c930b3a";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pts_txt_u5f_165a_fbe8af06";
DROP TABLE IF EXISTS "harv"."v4_1911_cnty_pts_utf_txt_u5f_8d24_b94c4298";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pgn_gbk_txt_c5e71898_bb4a3cd6";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pgn_txt_ea4643e1_3012d056";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pgn_txt_u5f_997c_ebde6c94";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pgn_utf_txt_d2508fb3_56fcedfe";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pts_gbk_txt_u5f_6560_3aec21af";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pts_txt_beeec2c1_3343f710";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pts_txt_u5f_0661_0bc3384b";
DROP TABLE IF EXISTS "harv"."v4_1911_pref_pts_utf_txt_u5f_0175_fdf37e60";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pgn_gbk_txt_u5f_1ded_a92ea989";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pgn_txt_u5f_2f0a_27d571b9";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pgn_txt_u5f_572f_792fa8e9";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pgn_utf_txt_u5f_436c_35cb346b";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pts_gbk_txt_d114ad1c_52c0e926";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pts_txt_af13f27d_ab768bc8";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pts_txt_u5f_5b41_33937fec";
DROP TABLE IF EXISTS "harv"."v4_1911_prov_pts_utf_txt_u5f_39cc_b27f50ec";
DROP TABLE IF EXISTS "harv"."v4_1911_twn_pts_utf_txt_da592ea0_151c2619";
DROP TABLE IF EXISTS "harv"."v4_1997_prov_pgn_gbk_txt_bf51e918_8c2b89a1";
DROP TABLE IF EXISTS "harv"."v4_1997_prov_pgn_utf_txt_u5f_75b4_9cd27e03";
DROP TABLE IF EXISTS "harv"."v4_time_fujian_cnty_pgn_txt_u5f_540f_32ab16b7";
DROP TABLE IF EXISTS "harv"."v4_time_fujian_cnty_pgn_txt_u5f_9978_1d958a39";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pgn_gbk_txt_u5f_5c86_a8d49519";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pgn_txt_u5f_1206_ba9a8046";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pgn_txt_u5f_9623_2065f62d";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pgn_utf_txt_u5f_43c8_3fa5b16e";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pts_gbk_txt_u5f_7f14_b21770f6";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pts_txt_fab81584_b43aa837";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pts_txt_u5f_1e7a_c800faa5";
DROP TABLE IF EXISTS "harv"."v4_time_pref_pts_utf_txt_f8eea570_9054d5ed";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pgn_gbk_txt_u5f_16de_1ac5bf69";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pgn_txt_u5f_6552_07d616b5";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pgn_txt_u5f_90bb_d1df66fa";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pgn_utf_txt_u5f_141d_e8278215";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pts_gbk_txt_u5f_6239_7ca371c8";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pts_txt_fc87837c_9f5cf3a3";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pts_txt_u5f_5241_d85be0d6";
DROP TABLE IF EXISTS "harv"."v4_time_prov_pts_utf_txt_u5f_8e12_7af1b47f";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pgn_gbk_txt_e81177cc_449c0abb";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pgn_txt_u5f_1743_c13a40b8";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pgn_txt_u5f_8fed_488540ca";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pgn_utf_txt_ef4c4c55_46c41788";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pts_gbk_txt_u5f_1817_fbc33b89";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pts_txt_dbb842a2_5db21a1e";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pts_txt_u5f_8869_93df8c4d";
DROP TABLE IF EXISTS "harv"."v4_time_reg_pts_utf_txt_u5f_19ad_1a72374d";
```

**回退后校验**：

```
harv   剩 15 表 / 125,365 行   （= 执行前状态，见 harv-snapshot-pre.txt）
cbdb   78  不变
chgis  3 / 3,507 行  不变
```

**绝对禁止**：

- `DROP SCHEMA harv CASCADE` —— 会连既有 15 张一起删
- `DROP TABLE harv.v4_%` 或 `LIKE 'v4_%'` —— 85 张 v4 中可能有非本批表
- 按 oid 区间批量删 —— 除非同时核对 §3.3 差集

## 5. 回退触发条件

入口本身**不做回退**。入口失败自动 `ROLLBACK`，不产生任何残留表。
本清单只在 **COMMIT 之后**发现需撤销时使用，属**人工操作，须另行授权**。

## 6. 边界

- 本清单不构成任何执行授权
- 未修改生产 ACL / 属主 / deploy / 镜像
- 表名来自权威 `naming-draft.json`，非本盒自拟
