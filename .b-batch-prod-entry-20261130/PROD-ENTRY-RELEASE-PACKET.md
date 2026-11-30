# 普通表格首批 · 生产入口与放行包（11 个对象）

- 基线：`7f797ac66f89819b4019e8545113af1ed07fcdd0`
- 分支：`dsh/p01-real-prep-20261113`
- **本盒不写生产库。** 生产仅只读查询。入口在隔离实例上完整验证。

## 0. 结论：入口已定型并验证，但生产写入仍待授权

```
正常路径     11 表 / 81,147 行 / COMMITTED / 9 项 gate 全过 / stderr 0 B   EXIT=0
注入失败     ROLLED_BACK / 无残留表 / harv 回到 4 表                       EXIT=3
名冲突停报   GATE4 拦截 / sentinel 未被覆盖 / 无 DROP                     EXIT=3
```

**本盒交的是"入口代码 + 隔离证据 + 只读预检 + 放行包"，不是生产写入。**

## 1. 阻断调查：首批七表用的是什么角色

### 1.1 结论

```
连接角色   postgres（superuser）
切换       SET ROLE "xiangrugu_loader"，同一会话、同一连接
凭据路径   docker inspect pg32b → .Config.Env → POSTGRES_PASSWORD
           → 进程 env → docker run -e PGPASSWORD（无值形式）→ scram-sha-256 认证
可复用     formal_first_batch.py + first_batch_loader.PsqlSession / run_production_load
```

证据（三处独立互证）：

| 来源 | 内容 |
|---|---|
| `.task6-formal-first-batch-20261125/formal_first_batch.py:234` | `["docker","run","--rm","-i","--network","host","-e","PGPASSWORD",IMAGE,"psql","-h","127.0.0.1","-p",port,"-U","postgres","-d",db]` |
| `datamgmt/src/xiangrugu_datamgmt/first_batch_loader.py:265` | `self.execute(f'SET ROLE "{role}"')` |
| `.task6-production-entry-20261125/formal-execution-runbook.md:47` | 「NOLOGIN 不可直连……实际路径=postgres（或成员）连接后 `SET ROLE xiangrugu_loader`」 |
| `.task6-formal-first-batch-20261125/r57-pass.json` | `"role":"xiangrugu_loader"`, `"same_session_current_user":"xiangrugu_loader"`, `"credentials_in_argv_or_evidence":false` |

### 1.2 为什么必须 superuser：没有最小授权路径

```
pg_auth_members 全表 = 3 行（全是 pg_monitor 的内建关系）
postgres → xiangrugu_loader 的显式成员记录 = 0
pg_has_role('postgres','xiangrugu_loader','MEMBER') = true   ← superuser 特权，非成员关系
xrg_loader 是 xiangrugu_loader 的成员？ = false
xrg_loader 对 harv USAGE/CREATE = false/false
```

**若是成员关系**，可以 GRANT 给一个受限角色解决，存在最小授权路径。
**实为 superuser 特权**，则不存在——只能给 superuser，或改生产 ACL / 新增角色（两者本盒均禁止）。

### 1.3 隔离装载新入口连 `harv` 都能进——但凭据进不去

```
xiangrugu_loader: rolsuper=f  rolcanlogin=FALSE
harv ACL:        postgres=UC/postgres, xiangrugu_loader=UC/postgres
has_schema_privilege('xiangrugu_loader','harv','CREATE') = true
```
角色权限本身充足，**唯一障碍是它不能登录**。

## 2. 正式入口：写前核验 9 项

入口文件 `.b-batch-prod-entry-20261130/prod_entry_tabular_11.py`
sha256 `17748313e53cb339366abcadda6895b23227f43d4e43b51dafb16600e7929dbb`

```
① 目标实例    published port 属于 --password-container 指定的容器
② 身份声明    session_user == --connect-user，且 is_superuser 与 --expect-superuser 一致
              （不做猜测：现实与声明不符即停）
③ 工件        contract sha256 == 34e8dd2d…，11 份 payload sha256 逐表匹配
④ 名冲突      11 个权威名在 harv 中必须全部不存在 → 否则停报，不 DROP、不覆盖
⑤ 既有表      cbdb 78 / harv 4 / chgis 3 且行数 44,218 / 3,507 不变
⑥ NIMA 排除   nima_feat_desig 不在本批
⑦ 角色切换    current_user == xiangrugu_loader 且 session_user == postgres（两者同时打印）
⑧ schema 权限 has_schema_privilege(current_user,'harv','CREATE') == true
⑨ 表属主      建表后逐表 tableowner == xiangrugu_loader（提交前检查）
```

**约束落实**：

| 约束 | 落实 |
|---|---|
| 1 `SET ROLE` 在 `BEGIN` 之前、同一连接 | `Psql.__init__` 里执行，`BEGIN` 在其后；⑦ 实测回读两个身份 |
| 2 事务内不得再用 superuser 特权 | 无 `RESET ROLE`；提交前回读 `current_user_at_commit == xiangrugu_loader` |
| 3 凭据通道不放宽 | 走 env，不入 argv/日志/证据；证据只记 `password_committed:false`、`password_in_argv:false` |
| 4 含角色正确性三项 | ⑦⑧⑨ |
| 5 失败即回滚、无补救 DDL、无重试 | `ROLLBACK` 后直接退出码 3；无 `DROP IF EXISTS` |

## 3. 隔离验证（生产形态 fixture）

fixture 脚本 `mkfix-fixture.sh`（仓库外），构造与生产一致的结构：

```
角色      postgres(super,login) / xiangrugu_loader(NOLOGIN)
schema    harv / chgis / cbdb，owner=postgres，ACL 与生产逐字一致
harv      4 表 / 44,218 行，owner=xiangrugu_loader
chgis     3 表 / 3,507 行，owner=xiangrugu_loader
cbdb      78 表
实例      xrg-entry-prodtest-pg，127.0.0.1:5439 → 5432
```

### 3.1 正常路径

```
EXIT=0   STATUS=COMMITTED   TABLES=11   ROWS=81,147
harv: 4 → 15 表            cbdb_unchanged: true
current_user_at_commit: xiangrugu_loader
row_mismatches: []
set_local_readback: lock_timeout=5s, statement_timeout=2min
stderr: 0 字节
```

九项 gate 全部留下记录：

```json
"4_no_name_conflict": {"checked": 11, "existing": [], "count": 0}
"7_role_switch": {"current_user": "xiangrugu_loader", "session_user": "postgres",
                  "current_user_is_superuser": "false"}
"9_table_owner": {"expected": "xiangrugu_loader", "all_match": true,
                  "sample": {"china_chron_txt_u5f_4a53_2b3476b9": "xiangrugu_loader", ...}}
```

sha256 `logs/normal.json` = `38b893df1237c8e291eeb511fd86dadcf143aead562ce0932df0348f5654deaf`

### 3.2 注入失败 → 回滚

注入方式：把 `tan_gbk_names2` 的 payload 截成 1 行，使行数核对必然失败。

```
EXIT=3
status       : ROLLED_BACK
rollback     : issued
injected     : tan_gbk_names2_txt_u5f_2610_c8c3d5c1
stop_reason  : WRITE: row mismatch [{'table': 'tan_gbk_names2_txt_u5f_2610_c8c3d5c1',
                                     'got': 1, 'expected': 38500}]
gates        : 9 项全部通过后才进入写阶段
```

事后核实：**`harv` 回到 4 表，无一张目标表残留**（`like '%tan_gbk%'` 计数 0）。

sha256 `logs/fail.json` = `5a4f10569e17cd881109eee53bc1b7ebbd299d38e3d272dc7dc42b68e5f90b5b`

### 3.3 名冲突 → 停报不覆盖

预先建 `harv.hist_sites_csv_u5f_8acc_7e325813` 并写入哨兵值。

```
EXIT=3
status       : STOPPED
stop_reason  : GATE4: target tables already exist: ['hist_sites_csv_u5f_8acc_7e325813']
               -- no DROP, no overwrite
gate4        : {"checked": 11, "existing": [...], "count": 1}
```

事后核实：**哨兵值 `SENTINEL_DO_NOT_OVERWRITE` 原样保留**，`harv` 表数 4 + 1 = 5（只有预建的那张）。

sha256 `logs/conflict.json` = `95cffc7026e991b3ed5a528f1c42119f9a7e2a709b3fdcf67c354505507e869c`

## 4. payload 摘要核验（11/11）

沿用上一盒产物，未重建。逐表 sha256 与契约一致：

```
f601beb8… china_chron_txt_u5f_4a53_2b3476b9
d5341e9a… chinaw_master_beta_csv_u5f_60ca_35f67948
aab51d20… chinawbeta_field_definitions_txt_b4292093_94e271ce
00a8bc92… hist_sites_csv_u5f_8acc_7e325813
608612c7… majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de
c33d5a45… minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1
807ffb4f… ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7
f293c3ee… tan_gbk_names1_txt_u5f_0667_e9d10fad
c15ccc98… tan_gbk_names2_txt_u5f_2610_c8c3d5c1
d994e26c… tib19pdb_orig_txt_u5f_4c59_9491c652
18d5ceca… tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff
```

`payload_ok: 11`（入口 gate ③ 每次运行都重算并断言）。

## 5. 生产只读预检

```
=== (1) 目标实例 ===
db=xiangrugu  internal_port=5432  server_addr=<pg32b>  current_user=postgres  is_super=true

=== (2) 现有表数 ===        === (4) 11 个权威名在 harv ===
 cbdb | 78                   relname
 chgis|  3                   ---------
 harv |  4                   (0 rows)   ← 均不存在，真新增
 public| 2

=== (3) 行数 ===            === (9) NIMA ===
 chgis | 3 表 | 3,507        nima_hits = 0
 harv  | 4 表 | 44,218

=== (6) 角色 ===
 postgres          rolsuper=t rolcanlogin=t
 xiangrugu_loader  rolsuper=f rolcanlogin=f
 xrg_loader        rolsuper=f rolcanlogin=t

=== (7) schema ACL ===
 cbdb  | postgres | {postgres=UC/postgres,xrg_loader=UC/postgres}
 chgis | postgres | {postgres=UC/postgres,xiangrugu_loader=UC/postgres}
 harv  | postgres | {postgres=UC/postgres,xiangrugu_loader=UC/postgres}

=== (8) 表属主 ===
 cbdb  | xrg_loader       | 78
 chgis | xiangrugu_loader |  3
 harv  | xiangrugu_loader |  4
PSQL_EXIT=0
```

## 6. 本盒修掉的三个入口缺陷（都是隔离验证逼出来的）

### 6.1 `information_schema.tables` 在 `SET ROLE` 后看不见 `cbdb`

```
STOP: GATE5: schema cbdb has None tables, baseline 78
```
`xiangrugu_loader` 对 `cbdb` schema 无 USAGE，`information_schema.tables` **按 ACL 过滤**，静默漏掉整个 `cbdb`。若不修，"既有 85 表不被触碰"这条检查会拿一个**不可能包含 cbdb 的列表**去比对——看起来通过，实际没检查。

改为查 `pg_class`（不受 schema ACL 影响）。

### 6.2 psql `--csv` 的布尔值是 `true` 不是 `t`

GATE8 误报 `lacks CREATE on harv`，实际 `has_schema_privilege` 返回 `true`。SQL 文本格式是 `t`，`--csv` 输出是 `true`。比较需同时接受两者。

### 6.3 服务端 `COPY ... FROM STDIN` 无法经管道驱动

```
STOP: session died: invalid command \.
```
psql 在非交互 stdin 上不区分语句文本与 COPY 数据，payload 被当 SQL 解析。改用 psql 元命令 `\copy`（客户端侧分流），与首批 `PsqlSession.copy_from` 一致。

### 6.4 失败时证据不落盘

`--out` 原本只在成功路径写文件，**恰好丢掉了最需要留证的失败运行**。改为 `Stop` 携带实时证据字典，顶部 handler 在失败时也落盘。

## 7. 正式命令

### 7.1 生产执行（**需茶香授权 + Codex 放行后才可运行**）

```bash
# 在 32 上执行
RT=/opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130
ART=/opt/mydocker/xiangrugu/data/var/b-batch/tabular-11-20261130/artifacts

# 0) 先跑 dry-run：只做 8 项写前核验，不开事务、不写一行
python3 "$RT/prod_entry_tabular_11.py" \
  --artifacts "$ART" \
  --connect-user postgres \
  --set-role xiangrugu_loader \
  --expect-superuser true \
  --port 5433 \
  --password-container pg32b \
  --dry-run

# 1) 正式执行（单事务）
python3 "$RT/prod_entry_tabular_11.py" \
  --artifacts "$ART" \
  --connect-user postgres \
  --set-role xiangrugu_loader \
  --expect-superuser true \
  --port 5433 \
  --password-container pg32b \
  --out "$RT/logs/prod-$(date +%Y%m%dT%H%M%S).json"
```

退出码：`0` = COMMITTED；`3` = 停止（未提交或已回滚），`stop_reason` 写明原因。

### 7.2 隔离复现

```bash
bash /opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130/mkfix-fixture.sh 5439 xrg-entry-prodtest-pg
cd /opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130
python3 prod_entry_tabular_11.py --artifacts ./artifacts \
  --connect-user postgres --set-role xiangrugu_loader --expect-superuser true \
  --port 5439 --password-container xrg-entry-prodtest-pg
```

## 8. 放行包：提请裁定的事项

**本盒不申请生产写入授权**，只提请以下确认：

1. **连接方式**：`postgres` superuser 连接 + `SET ROLE xiangrugu_loader`。理由与风险已列 §1.2。风险等级高于普通角色连接——虽然写权限按 `xiangrugu_loader` 校验，但**连接本身是 superuser**。
2. **执行时机**：建议 dry-run 与正式执行分两次、有人在场，dry-run 输出先审。
3. **回滚方式**：入口失败自动 ROLLBACK，不留残留。但**COMMIT 之后**若发现问题的回退需要人工 `DROP` 11 张表——该动作**不在入口内**，需另行授权。
4. **产物留存**：`--out` 的 JSON 每次运行落盘，含 9 项 gate 的实测值。

## 9. 产物清单（仓库外）

`/opt/mydocker/xiangrugu/data/var/b-batch/prod-entry-20261130/`

| 文件 | sha256 |
|---|---|
| `prod_entry_tabular_11.py` | `17748313e53cb339366abcadda6895b23227f43d4e43b51dafb16600e7929dbb` |
| `logs/normal.json` | `38b893df1237c8e291eeb511fd86dadcf143aead562ce0932df0348f5654deaf` |
| `logs/fail.json` | `5a4f10569e17cd881109eee53bc1b7ebbd299d38e3d272dc7dc42b68e5f90b5b` |
| `logs/conflict.json` | `95cffc7026e991b3ed5a528f1c42119f9a7e2a709b3fdcf67c354505507e869c` |
| `mkfix-fixture.sh` | 隔离 fixture 构造脚本 |
| `artifacts/` | 11 payload + contract（自上一盒复制，未重建） |

## 10. 边界

- **未写生产库**（仅只读查询）
- 未重建 payload、未改生产 ACL、未更新 deploy、未重建镜像
- 未碰 `xrg-iso-tab17-pg` / `xrg-iso-b3-pg` / `xrg-entry28-pg`
- 凭据只经 env，未入 argv/日志/证据；报告中只出现路径
- `M=2`、`untracked=233` 原样保留