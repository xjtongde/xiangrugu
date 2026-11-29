# text-instance-9817 —— TEXT_INSTANCE_DATA 装载准备与隔离实跑

本盒**未写生产库**、**未重建镜像**。正式写入需 Codex 审议放行。

## 1. 固定规格

| 项 | 值 |
|---|---|
| 源成员 | m007906 = `harvard/cbdb/cbdb_20260919.sqlite3` |
| 源文件 sha256 | `bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400` |
| 源文件大小 | 586485760 字节 |
| 源表 | `TEXT_INSTANCE_DATA` |
| 目标 | `pg32b:5433/xiangrugu` 的 `cbdb.cbdb__text_u5f_instance_u5f_data` |
| 行 × 列 | 9817 × 31 |
| 主键序 | `c_textid, c_text_edition_id, c_text_instance_id` |
| 值摘要（ADJUDICATED） | `8d0d31e5c3a228bdf01d39a4366154060f30dae79e672ca494278d4339dbc79e` |

## 2. 目录内文件

| 文件 | 作用 |
|---|---|
| `build-artifacts.py` | 从源 SQLite + 权威 mapping 构建合同与载荷；构建期即断言列数、可空性、列序、主键位置、行数与摘要 |
| `contract-text-instance.json` | 冻结合同（sha256 `67409ac66d74244b6b49cfce7de8c5ae4c35a7c18eab3a38ead6a92000a2e1c3`） |
| `TEXT_INSTANCE_DATA.payload.tsv` | COPY 载荷，9817 行 × 31 字段（sha256 `0be73b0122a52e34206f61ec2a2feb6c1651ea262b7e3d557cb691eed8f19f2b`） |
| `load-text-instance.py` | 隔离入口：`--selftest` 四值验证、`A` 装载+全量回读、`B` 真实数据库错误回滚 |
| `iso-bootstrap.sh` | 隔离网络与替身 PostgreSQL 的建立/销毁（`up`/`down`） |
| `iso-independent-check.py` | 只读独立核对：行数、列数、列序、列类型、NULL 与空串总数 |
| `run-raw.log` | 三次运行的原始 stdout/stderr 与实际退出码，逐字落盘 |

## 3. 列序与主键序来源（断言，非声明）

- **列序**：`build-artifacts.py` 取 `sorted(e["columns"], key=source_ordinal)`，并逐个断言 `source_ordinal == 数组下标`；再与源 `PRAGMA table_info` 的 `cid` 逐列比对（`source ordinal drift` 即中止）。合同内 `columns` 按此序输出，数组位置即 source ordinal。
- **主键序**：独立取 `sorted([c for c in cols if source_pk_ordinal], key=source_pk_ordinal)`，与列序**分开计算**，不共用同一排序键。并断言 mapping 的 `source_pk_ordinal` 等于源 `PRAGMA table_info` 的 `pk` 位次。
- 可空性：断言 `target_nullable_candidate == (not source notnull)`。
- 上述断言在本次构建中**全部通过**，无中止；31/31 列三项（ordinal/nullability/pk）均与源一致。
- `source_object_id` = `2397e261469baf0ec4ad0d8c66a115db836b5ac87237f1d318ad84da3f4d508d`，**由脚本从 mapping 文件直读**，未手抄。

## 4. 控制字符处理

- **源侧实测**：本表 `TEXT_INSTANCE_DATA` 全部 9817 行 × 31 列中，含 TAB / CR / LF 的值为 **0 个**，字面量 `\N` 为 **0 个**；NULL 174860 个、空串 227 个。
- **载荷表示**：即便当前无控制字符，构建脚本仍保留转义——`\t`、`\r`、`\n` 逐一转义写入 TSV；NULL 写 COPY 空标记 `\N`；**值本身恰为两字符 `\N` 时写 `\\N`**，以免与 NULL 混淆。
- **回读还原**：`decode_payload_value()` 反向还原三种转义；全量回读走 `json_agg(json_build_array(...))` → 库内 base64 → 剥 CSV 引号/拼软换行 → `json.loads`。
- **四值自检**（RUN 1）逐值验证：`\t\r\n` 文本、NULL、空串、字面量 `\N`、bigint `-10000` 全部精确还原，库内真实字节长度为 `3,NULL,0,2,6`。
- **库内实测**：独立核对得 NULL=174860、空串(text 列)=227，与源侧统计**完全一致**，证明二者在库中未被混淆。

## 5. 摘要口径

`sorted(frames)` 按**完整行帧字节**排序（非按主键排序），摘要 = `header_bytes + Σ帧 + trailer_bytes(count)`。
- 源侧复算（直接读 SQLite，INTEGER 保持 int）：`8d0d31e5…` 与规格一致。
- 构建期再次断言一致后才写出合同。
- 隔离回读侧复算：`8d0d31e5…`，`matches_adjudicated: true`。

## 6. 隔离实跑（各一次）

| 运行 | 内容 | 结论 | 退出码 |
|---|---|---|---|
| RUN 1 | 四值自检 | PASS | 0 |
| RUN 2 | 装载 + 全量回读 | COMMITTED / PASS | 0 |
| RUN 3 | 真实数据库错误触发回滚 | ROLLED_BACK / 回滚后表不存在 | 0 |

RUN 3 的错误由**数据库自身**抛出（向已装载表插入重复主键，连带 NOT NULL 约束违反），不是注入开关伪造：

```
ERROR:  null value in column "c_u5f_text_u5f_edition_u5f_id" of relation "cbdb__text_u5f_instance_u5f_data" violates not-null constraint
```

回滚后 `to_regclass(...) = ABSENT`，`absent_after_rollback: true`。

## 7. 隔离与清理

- 网络 `xrg-iso-a02-ti`（`--internal`，容器不可达外部）、替身容器 `xrg-iso-pg-a02-ti`。
- 用后销毁证据：`NO_ISO_CONTAINERS` / `NO_ISO_NETWORKS` / `PW_REMOVED`。
- 凭据走持久路径 `/opt/mydocker/xiangrugu/secrets/xrg_loader_password`，未使用 `/run/secrets`；未出现在任何命令行 argv 或证据文件中。
- 生产侧：`pg32`、`pg32b`、`xiangrugu-dev` 全程 `Up`，未重启、未改动。**未向 pg32b:5433/xiangrugu 写入任何数据。**

## 8. 待办（不在本盒范围）

- 正式写入待 Codex 审议放行。
- `dict10-1283` builder 弱断言仍待修，本盒未触碰。