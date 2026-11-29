# addr-codes-30157 —— ADDR_CODES 装载准备与隔离实跑

本盒**未写生产库**、**未重建镜像**。正式写入需 Codex 审议放行。

## 1. 固定规格

| 项 | 值 |
|---|---|
| 源成员 | m007906 = `harvard/cbdb/cbdb_20260919.sqlite3` |
| 源文件 sha256 | `bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400` |
| 源表 | `ADDR_CODES` |
| 目标 | `pg32b:5433/xiangrugu` 的 `cbdb.cbdb__addr_u5f_codes` |
| 行 × 列 | 30157 × 16 |
| 主键 | `c_addr_id` → `c_u5f_addr_u5f_id`（单列） |
| 值摘要（ADJUDICATED） | `dfa619a7c3ca6cb04763abfe0867a538dba6474cd88244bdfcbcffddc9d8027b` |
| source_object_id | `0992f307045129342f689403a33e68a26340a30fae5bd859a35f5d726289e312`（脚本从 mapping 直读） |

## 2. 目录内文件

| 文件 | 作用 |
|---|---|
| `build-artifacts.py` | 从源 SQLite + 权威 mapping 构建合同与载荷；构建期断言列数/可空性/列序/主键位次/行数/摘要，并拒绝非有限 double |
| `contract-addr-codes.json` | 冻结合同，sha256 `7e493bac4aab8d71e98c8680496c3174a0c4ec31fe9cb7655f61101293d650d9` |
| `ADDR_CODES.payload.tsv` | COPY 载荷，30157 行 × 16 字段，sha256 `e2861888937f14522ab9813ca583eea6df8beb7b35b57b4e43850cb8c2a02f85` |
| `load-addr-codes.py` | 隔离入口：`--selftest` 五值验证、`A` 装载+全量回读、`B` 真实数据库错误回滚 |
| `derive-entry.py` | 从母本派生正式入口（`open(...,"xb")` 独占创建，防覆盖），派生后打印 sha256 |
| `iso-bootstrap.sh` | 隔离网络与替身 PostgreSQL 的建立/销毁（`up`/`down`） |
| `run-raw.log` | 三次运行的原始 stdout/stderr 与实际退出码，逐字落盘 |
| `iso-independent-check.py` | （沿用上一批）只读独立核对脚本 |

## 3. 16 列完整性与来源（断言，非声明）

`build-artifacts.py` 在写出任何东西之前逐列断言，任一不符即中止：

- **列数**：mapping 16、源 `PRAGMA table_info` 16；合同内再核 16。
- **列序**：`sorted(columns, key=source_ordinal)`，并断言 `source_ordinal == 数组下标`，再与源 `cid` 逐列比对。
- **主键序**：**独立**取 `sorted([c for c in cols if source_pk_ordinal], key=source_pk_ordinal)`，与列序分开计算；并断言 `source_pk_ordinal` 等于源 `PRAGMA` 的 `pk` 位次。本表主键为单列 `c_addr_id`（pk=1），合同 `primary_key.columns_in_order = ["c_u5f_addr_u5f_id"]`。
- **可空性**：断言 `target_nullable_candidate == (not source notnull)`。
- 本次构建无中止，16/16 列三项全通过。

### 两列 double precision

| 源列 | 目标列 | 源 ordinal | 类型 | 可空 |
|---|---|---|---|---|
| `x_coord` | `x_u5f_coord` | 7 | `double precision` | 是 |
| `y_coord` | `y_u5f_coord` | 8 | `double precision` | 是 |

实测：两列各 15555 个非空值、14602 个 NULL，**无 NaN、无 Infinity**，最小值/最大值分别为
`x: 64.43 / 140.413776`、`y: 18.305557 / 53.480232239`。

## 4. double precision 回读方案与实测证据

编码器（`unordered_values.py`）对 `double precision` 要求 `type(v) is float and math.isfinite(v)`，并按
`struct.pack(">d", v)` 取**精确 IEEE-754 位**。因此摘要定义在二进制位上，任何十进制来回都可能改位。

- **载荷侧**：double 以 `float.hex()` 精确表示，加 `f:` 前缀（如 `f:0x1.ecc0d801b4352p+6`）。
  实测 31110 个 double 单元 hex→float→hex **全部无损往返**。
- **写库侧**：COPY 需要十进制，用 `repr(float)`（最短可往返表示）由 `copy_bytes_for()` 转换。
- **回读侧**：**不用** `col::text`、**不用** JSON number。改为
  `encode(float8send(col),'hex')` 取 8 字节大端二进制，客户端 `struct.unpack(">d", bytes.fromhex(x))`。
  每行一个值、按主键排序；NULL 用 `coalesce(...,'-')` 单行单值表示，避免 `string_agg` 跳过 NULL 造成行错位。
- **实测字节**（自检 `double_bytes_from_float8send_hex`）：
  - `-10000.5` → `c0c3884000000000`，还原 `-10000.5`，位级一致
  - `0.1+0.2` → `3fd3333333333334`，还原 `0.30000000000000004`，位级一致
- 自检对 double 额外做 `struct.pack(">d", got) == struct.pack(">d", want)` **位级比对**，不只比十进制值。

## 5. 五值（实为七项）自检

| 项 | 期望 | 实得 | 结论 |
|---|---|---|---|
| 文本含 `\t\r\n` | `'\t\r\n'` | `'\t\r\n'` | OK |
| NULL | `None` | `None` | OK |
| 空串 | `''` | `''` | OK |
| 字面量 `\N` | `'\\N'` | `'\\N'` | OK |
| bigint | `-10000` | `-10000` | OK |
| double 负数带小数 | `-10000.5` | `-10000.5` | OK（位级） |
| double 长尾数 | `0.30000000000000004` | `0.30000000000000004` | OK（位级） |

库内实际字节长度：`3,NULL,0,2,6,8,19`。

## 6. 摘要口径

`sorted(frames)` 按**完整编码行帧字节**排序（非按主键排序），摘要 =
`header_bytes + Σ帧 + trailer_bytes(count)`。三处独立同值：源侧复算、构建期断言、隔离库回读。

## 7. 隔离实跑（各一次）

| 运行 | 内容 | 结论 | 退出码 |
|---|---|---|---|
| RUN 1 | 五值自检 | PASS | 0 |
| RUN 2 | 装载 + 全量回读 | COMMITTED / PASS | 0 |
| RUN 3 | 真实数据库错误触发回滚 | ROLLED_BACK / 回滚后表不存在 | 0 |

RUN 3 的错误由**数据库自身**抛出（向已装载表插入重复主键，连带 NOT NULL 约束违反）：

```
ERROR:  null value in column "c_u5f_admin_u5f_cat_u5f_code" of relation "cbdb__addr_u5f_codes" violates not-null constraint
```

回滚后 `to_regclass(...) = ABSENT`。

## 8. 正式入口

由 `derive-entry.py` 从母本 `.batch8-8474-20261129/load-batch8-8474-formal.py`
（sha256 `2395d8519283de83f0f1ea4d30bc853d27c54ef429669fcae9d03ecb563f1b18`）派生，仅替换
`ART_DIR / CONTRACT_SHA / ALLOWED / ORDER / ADJUDICATED` 块：

- sha256 `53d6718ea8c165ef21cfea5bb093475325880e7e34a3c86bf82aaae8095be3e8`，13320 字节
- 固定实例标记 `3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc`，不接受 host/dbname/port 参数
- 支持 `--preflight-only`（输出 `NO_WRITE_PREFLIGHT_OK`），单表单事务，提交前核对 30157 行

正式入口**已正式导入生产库**：`cbdb.cbdb__addr_u5f_codes` 已装载 30157 行（`COMMITTED`，退出码 0）。证据见
`formal-import-raw.log`（执行方原始输出与退出码）、`lead-boxcheck.md`（lead 只读实测与独立复算）、
`codex-acceptance.json`（Codex 独立验收，`verdict: PASS`）。

## 9. 隔离与清理

- 网络 `xrg-iso-a02-ac`（`--internal`）、替身容器 `xrg-iso-pg-a02-ac`。
- 用后销毁证据：`NO_ISO_CONTAINERS` / `NO_ISO_NETWORKS` / `PW_REMOVED`。
- 凭据走 `/opt/mydocker/xiangrugu/secrets/xrg_loader_password`，未使用 `/run/secrets`，未出现在 argv 或证据文件中。
- 生产侧：`pg32`、`pg32b`、`xiangrugu-dev` 全程 `Up`，未重启、未改动。

## 10. 待办（不在本盒范围）

- 正式导入待 Codex 审议放行。
- `dict10-1283` builder 弱断言、PITFALLS、`iso-bootstrap.sh` 的 heredoc 改造，本盒未触碰。