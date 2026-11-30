# 生产只读预检报告 · 待 Codex 放行

- 基线：`ed6b1c2296cbaba005c393c189491c4ff658f467`（HEAD == origin，left-right `0 0`，`staged=0`、`M=2`、`untracked=233`）
- 授权分两段：**第 1 段「执行只读预检」**（本盒执行），**第 2 段「Codex 放行后……单事务新建并装载」**（未到时点）
- **本盒未写生产库。** 仅 `--dry-run`，不开事务、不写一行

## 1. 结论：9 项 gate 全部通过，与 lead 独立交叉验证 12/12 一致

```
DRY_RUN=OK  GATES=8_PREWRITE_PASSED(+9 在提交前)
EXIT=0
stdout  3,585 B  sha256 dcb903ff77b50da3ae8d0f6bc90fb0aa4245a27ef16b1f6d8214fa604d464fb9
stderr      0 B  sha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
```

## 2. 九项 gate 逐项实测值

### ① 目标实例

```json
"1_target_instance": {
  "container_id": "3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc",
  "host_port": 5433,
  "mapping": "0.0.0.0:5433",
  "password_container": "pg32b",
  "port_served_by_this_container": true
}
```
`5433` 确由 `pg32b` 发布，容器 Id `3d93fc77…`。

### ② 身份声明

```json
"2_identity": {
  "current_user": "postgres", "session_user": "postgres",
  "dbname": "xiangrugu", "internal_port": "5432",
  "server_addr": "172.29.0.2/32", "is_superuser": "true",
  "declared_connect_user": "postgres", "declared_expect_superuser": "true"
}
```
`is_superuser` 与声明一致；不一致入口即停。

### ③ 工件

```
contract_sha256 = 34e8dd2dd4b989f8b17ae92015b4ffa5deb574cb4d87f8a0f0999e8521967969   ✅
payload match   = 11 / 11    mismatch = 0
```

| 表 | payload sha256 |
|---|---|
| `china_chron_txt_u5f_4a53_2b3476b9` | `f601beb812e48d8ab601e6f3d551e2b5d7cc2a0e82f7c139a8742d355714b620` |
| `chinaw_master_beta_csv_u5f_60ca_35f67948` | `d5341e9abfc4fc8bee576e792a04109bf7d7dd5033077deca10df8aa657fd8ed` |
| `chinawbeta_field_definitions_txt_b4292093_94e271ce` | `aab51d2049aeadfecee328e25453b5888ecfbd02d07eeecfdbd115772108c905` |
| `hist_sites_csv_u5f_8acc_7e325813` | `00a8bc9208f20f33a2b2b5b66c28ca2160cd57e945bb8edd9a6325998ee0f3a8` |
| `majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de` | `608612c725aeb69b2d17478f5bb64ada4a2153b8915d40f76c10fff9f90d6fa9` |
| `minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1` | `c33d5a45c11dfe7512568e3854e8abb4fc5125e0ca8c6222544f8a67c46b2d90` |
| `ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7` | `807ffb4f21b0c5c8861271a80d337c573af2b1bc7661b89a35e864fefea5d94f` |
| `tan_gbk_names1_txt_u5f_0667_e9d10fad` | `f293c3eef2ac14827d6b7bac29bdbb9573d46abe0f11a2a24e4d2be9d582bce3` |
| `tan_gbk_names2_txt_u5f_2610_c8c3d5c1` | `c15ccc98c9437bac9872258174adf2f009d20437df9d73aeb4f6d77c813dc030` |
| `tib19pdb_orig_txt_u5f_4c59_9491c652` | `d994e26cf1945fa2eabf5483ce69d00e024f5086c30d7926c147e56289b6b7e4` |
| `tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff` | `18d5cecadbac0452b84b5cddc37e05869b7d49bdea2be6ebf3316d23d53a032e` |

### ④ 名冲突

```json
"4_no_name_conflict": { "checked": 11, "existing": [], "count": 0 }
```

### ⑤ 既有表（**cbdb=78 由 `pg_class` 查出，非 `information_schema`**）

```json
"5_existing_untouched": {
  "schema_tables": { "cbdb": 78, "chgis": 3, "harv": 4, "public": 2 },
  "harv_rows": 44218, "chgis_rows": 3507,
  "baseline_tables": { "cbdb": 78, "chgis": 3, "harv": 4 },
  "baseline_rows": { "harv": 44218, "chgis": 3507 }
}
```

**关于 cbdb 的取证路径——这是上一盒踩过的坑，本节给出四路对照实证。**

| 路径 | 身份 | cbdb | harv | chgis | public |
|---|---|---|---|---|---|
| **A `pg_class`** | superuser | **78** | 4 | 3 | 2 |
| B `information_schema` | superuser | 78 | 4 | 3 | 2 |
| **C `pg_class`** | **`SET ROLE xiangrugu_loader`** | **78** | 4 | 3 | 2 |
| **D `information_schema`** | **`SET ROLE xiangrugu_loader`** | **（整行缺失）** | 4 | 3 | 2 |

原因：
```
has_schema_privilege(current_user,'cbdb','USAGE') = f     ← 切到 loader 后无 cbdb 使用权限
has_schema_privilege(current_user,'harv','USAGE') = t
current_user = xiangrugu_loader
```

**A 与 D 的对比就是证据**：同一时刻、同一实例，`information_schema` 在 `SET ROLE` 后**静默返回 3 行、cbdb 整行消失**（不是 0，是没有这一行），而 `pg_class` 仍是 78。

入口 gate ⑤ 因此查 `pg_class`。**若当初沿用 `information_schema`，`counts.get('cbdb')` 会是 `None`，"既有 85 表不被触碰"这条检查会拿一个不可能包含 cbdb 的列表去比对——看起来通过，实际完全没检查 cbdb。**

（此实证输出：`logs/gate5-9-proof.stdout.txt`，sha256 `5fca9f941c7debb0b8f9ff0a884fe01457ebbf358afdc52fc04d87cec636ef5f`）

### ⑥ NIMA 排除

```json
"6_nima_excluded": { "forbidden_substring": "nima_feat_desig", "in_batch": 0 }
```

### ⑦ 角色切换

```json
"7_role_switch": {
  "current_user": "xiangrugu_loader",
  "session_user": "postgres",
  "current_user_is_superuser": "false",
  "required_current_user": "xiangrugu_loader",
  "required_session_user": "postgres"
}
```
**两个身份同时打印**：证明 `SET ROLE` 真实生效，且写阶段运行在非 superuser 角色下。

### ⑧ schema 权限

```json
"8_schema_privilege": { "current_user": "xiangrugu_loader", "harv_CREATE": "true", "harv_USAGE": "true" }
```

### ⑨ 表属主（既有 harv 4 表）

```
 harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___1334a175 | xiangrugu_loader
 harvard_u2f_tab__academy_u5f_data_u2e_tab                       | xiangrugu_loader
 harvard_u2f_tab__index_u5f_of_u5f_the_u5f_complete_u5__300c7027 | xiangrugu_loader
 harvard_u2f_tab__writings_u20_of_u20_the_u20_19c_u20___7866bf2d | xiangrugu_loader
```
4/4 均为 `xiangrugu_loader`，唯一。另核 `chgis` 3 张亦均为 `xiangrugu_loader`。

## 3. 与 lead 独立交叉验证的对照（12/12 一致）

| 项目 | A02 入口实测 | lead 独立 SQL | |
|---|---|---|---|
| `g7_current_user` | `xiangrugu_loader` | `xiangrugu_loader` | ✅ |
| `g7_session_user` | `postgres` | `postgres` | ✅ |
| `g7_current_user_is_super` | `false` | `false` | ✅ |
| `g8_harv_create` | `true` | `true` | ✅ |
| `g5_cbdb`（pg_class） | 78 | 78 | ✅ |
| `g5_harv` | 4 | 4 | ✅ |
| `g5_chgis` | 3 | 3 | ✅ |
| `g4_name_conflicts` | 0 | 0 | ✅ |
| `g6_nima_hits` | 0 | 0 | ✅ |
| `g5_harv_rows` | 44,218 | 44,218 | ✅ |
| `g5_chgis_rows` | 3,507 | 3,507 | ✅ |
| `g3_payload_ok` | 11/11 | 11/11 | ✅ |
| `contract_sha256` | `34e8dd2d…` | `34e8dd2d…` | ✅ |

**MISMATCHES = 0**，无首个差异可报。

## 4. 零写入证明

`--dry-run` 路径在 `a.dry_run` 分支即返回，**不进入 `BEGIN`**：

```python
if a.dry_run:
    ev["phase"] = "dry-run-complete"
    print(json.dumps(ev, ...))
    return 0
```

事后实测（只读）：

```
harv 表数 = 4        （未变）
cbdb 表数 = 78       （未变）
chgis 表数 = 3       （未变）
pg32b 容器日志 20 分钟内：无 CREATE TABLE / COPY / INSERT INTO harv 记录
```

`phase` 字段为 `"dry-run-complete"`，**无 `write` 段、无 `status` 段**，说明写阶段从未进入。

## 5. 回退清单（COMMIT 后如需回退）

11 张表全部在 **`harv`** schema，全部为**本次新建**（gate ④ 已证 0 命中）。

| # | schema | 表名 | 行数 | 列数 |
|---|---|---|---|---|
| 1 | `harv` | `china_chron_txt_u5f_4a53_2b3476b9` | 677 | 20 |
| 2 | `harv` | `chinaw_master_beta_csv_u5f_60ca_35f67948` | 2,403 | 159 |
| 3 | `harv` | `chinawbeta_field_definitions_txt_b4292093_94e271ce` | 159 | 7 |
| 4 | `harv` | `hist_sites_csv_u5f_8acc_7e325813` | 82 | 5 |
| 5 | `harv` | `majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de` | 52 | 13 |
| 6 | `harv` | `minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1` | 375 | 11 |
| 7 | `harv` | `ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7` | 631 | 6 |
| 8 | `harv` | `tan_gbk_names1_txt_u5f_0667_e9d10fad` | 36,780 | 5 |
| 9 | `harv` | `tan_gbk_names2_txt_u5f_2610_c8c3d5c1` | 38,500 | 5 |
| 10 | `harv` | `tib19pdb_orig_txt_u5f_4c59_9491c652` | 555 | 20 |
| 11 | `harv` | `tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff` | 933 | 13 |
| | | **合计** | **81,147** | |

### 5.1 如何与既有 4 张 harv 表区分

**三重区分，任一即可识别**：

1. **命名空间前缀**：既有 4 张全部以 `harvard_` 开头；新建 11 张**无一**以 `harvard_` 开头
   ```
   既有   harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___1334a175
          harvard_u2f_tab__academy_u5f_data_u2e_tab
          harvard_u2f_tab__index_u5f_of_u5f_the_u5f_complete_u5__300c7027
          harvard_u2f_tab__writings_u20_of_u20_the_u20_19c_u20___7866bf2d
   新建   china_chron_txt_u5f_…   chinaw_master_beta_csv_u5f_…   …（11 个，均非 harvard_）
   ```
   > 注：`chgis` 里有第三张 `harvard_u2d_full_…_9784b044`，但它**在 chgis 不在 harv**，回退清单不涉及。

2. **`pg_class.oid` / `relfilenode` 区间**：新建 11 张 oid 必然大于既有 4 张（同一库单调递增）。执行前后各取一次即可界定。

3. **白名单精确列举**：回退时**不用 `LIKE`**，按上表 11 个全名逐条 `DROP`。`LIKE 'china_chron%'` 之类的模式匹配风险是将来同名前缀表被误删。

### 5.2 回退 SQL（**不在入口内，须另行授权**）

```sql
-- 逐条精确 DROP，全部限定 harv schema，不用模式匹配
DROP TABLE IF EXISTS "harv"."china_chron_txt_u5f_4a53_2b3476b9";
DROP TABLE IF EXISTS "harv"."chinaw_master_beta_csv_u5f_60ca_35f67948";
DROP TABLE IF EXISTS "harv"."chinawbeta_field_definitions_txt_b4292093_94e271ce";
DROP TABLE IF EXISTS "harv"."hist_sites_csv_u5f_8acc_7e325813";
DROP TABLE IF EXISTS "harv"."majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de";
DROP TABLE IF EXISTS "harv"."minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1";
DROP TABLE IF EXISTS "harv"."ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7";
DROP TABLE IF EXISTS "harv"."tan_gbk_names1_txt_u5f_0667_e9d10fad";
DROP TABLE IF EXISTS "harv"."tan_gbk_names2_txt_u5f_2610_c8c3d5c1";
DROP TABLE IF EXISTS "harv"."tib19pdb_orig_txt_u5f_4c59_9491c652";
DROP TABLE IF EXISTS "harv"."tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff";
```

**不提供 `DROP SCHEMA harv CASCADE`**——那会连既有 4 张一起删掉。

回退后校验：`harv` 应回到 **4 表 / 44,218 行**。

## 6. COMMITTED 后验收查询（供 Codex 独立回读）

文件：`/opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130/verify-acceptance.sql`
sha256 `02e675ca411678d138cb1a5973e170a49fa40b7df5b6a1bb361ff45824e18691`

```bash
docker exec -i pg32b psql -U postgres -d xiangrugu -X -v ON_ERROR_STOP=1 \
  -f /dev/stdin < $RT/verify-acceptance.sql
```

五个查询块：

| 块 | 内容 | 期望 |
|---|---|---|
| V1 | 逐表 `count(*)` + 列数 + 属主，与期望值逐项 `rows_ok/cols_ok/owner_ok` | 11 行全 `true` |
| V2 | 11 张表总行数 | `81147` |
| V3 | `harv` 总额 | `15` 表 / `125365` 行（44,218 + 81,147） |
| V4 | 既有表未变 | `cbdb 78` / `chgis 3`；`harvard%` 4 张仍在 |
| V5 | 属主汇总 | `xiangrugu_loader` = 15 |

关键点：`count(*)` 经 `query_to_xml` 逐表实算，**不用 `reltuples`**。

## 7. 正式执行命令（**待 Codex 放行后执行**）

```bash
# ===== 变量定义 =====
RT=/opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130
ART=/opt/mydocker/xiangrugu/data/var/b-batch/tabular-11-20261130/artifacts
ENTRY="$RT/prod_entry_tabular_11.py"
TS=$(date +%Y%m%dT%H%M%S)

# ===== 第 0 步：再次 dry-run（放行后重跑一次，确认状态未漂移）=====
python3 "$ENTRY" --artifacts "$ART" \
  --connect-user postgres --set-role xiangrugu_loader --expect-superuser true \
  --port 5433 --password-container pg32b --dry-run
# 期望：EXIT=0 且 DRY_RUN=OK

# ===== 第 1 步：正式装载（单事务）=====
python3 "$ENTRY" --artifacts "$ART" \
  --connect-user postgres --set-role xiangrugu_loader --expect-superuser true \
  --port 5433 --password-container pg32b \
  --out "$RT/logs/prod-$TS.json" \
  > "$RT/logs/prod-$TS.stdout.txt" 2> "$RT/logs/prod-$TS.stderr.txt"
echo "EXIT=$?" | tee "$RT/logs/prod-$TS.exit.txt"

# ===== 第 2 步：验收回读 =====
docker exec -i pg32b psql -U postgres -d xiangrugu -X -v ON_ERROR_STOP=1 \
  -f /dev/stdin < "$RT/verify-acceptance.sql" > "$RT/logs/verify-$TS.stdout.txt" 2>&1
echo "VERIFY_EXIT=$?"
```

退出码语义：`0` = COMMITTED；`3` = 停止（预检不符或已回滚），`stop_reason` 写明原因。

**入口不做的事**：失败后不 `DROP` 清理、不重试、不改 ACL、不改属主。

## 8. 待 Codex 放行确认的事项

1. **连接方式**：`postgres` superuser 连接 + `SET ROLE xiangrugu_loader`。写权限按 `xiangrugu_loader` 校验、表属主也是它，但**连接本身是 superuser**。
2. **执行节奏**：dry-run 与正式执行分两次、有人在场；放行后先重跑 dry-run 确认未漂移。
3. **回退授权**：COMMIT 后如需回退，`DROP` 11 张表**不在入口内**，需另行授权（清单见 §5）。

## 9. 产物

`/opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130/`

| 文件 | bytes | sha256 |
|---|---|---|
| `logs/prod-precheck.stdout.txt` | 3,585 | `dcb903ff77b50da3ae8d0f6bc90fb0aa4245a27ef16b1f6d8214fa604d464fb9` |
| `logs/prod-precheck.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `logs/prod-precheck.exit.txt` | — | `EXIT=0` |
| `logs/gate5-9-proof.stdout.txt` | — | `5fca9f941c7debb0b8f9ff0a884fe01457ebbf358afdc52fc04d87cec636ef5f` |
| `verify-acceptance.sql` | — | `02e675ca411678d138cb1a5973e170a49fa40b7df5b6a1bb361ff45824e18691` |
| `prod_entry_tabular_11.py` | — | `17748313e53cb339366abcadda6895b23227f43d4e43b51dafb16600e7929dbb` |

## 10. 边界

- **本盒未写生产库**：只有 `--dry-run`，`harv` 仍 4 表、`cbdb` 78、`chgis` 3
- 未改生产 ACL、未更新 deploy、未重建镜像
- 未执行正式装载命令（授权第 2 段未到时点）
- 凭据只经进程 env，报告中只出现路径
- `M=2`、`untracked=233` 原样保留