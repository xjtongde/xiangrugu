# office-codes-34162 —— OFFICE_CODES 装载准备与隔离实跑

本盒**未写生产库**、**未重建镜像**。正式写入待 Codex 放行。

## 1. 固定规格

| 项 | 值 |
|---|---|
| 源成员 | m007906 = `harvard/cbdb/cbdb_20260919.sqlite3` |
| 源文件 sha256 | `bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400` |
| 源表 | `OFFICE_CODES` |
| 源对象 id | `d01c8719c90d340e418b405b057f160eabfa2989f21fb23e32447433c0ba814e`（脚本从 mapping 直读） |
| 目标 | `pg32b:5433/xiangrugu` 的 `cbdb.cbdb__office_u5f_codes` |
| 行 × 列 | 34162 × 11 |
| 主键 | `c_office_id` → `c_u5f_office_u5f_id`（单列） |
| 值摘要（ADJUDICATED） | `b3b3b8a26932a3804b77ae2f5ff01bab45228cdb505a6b6da26835ddb0d2c415` |
| 角色 | `xrg_loader`（非 superuser） |
| 实例标记 | `3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc` |

## 2. 目录内文件

| 文件 | 作用 | sha256 | 字节 |
|---|---|---|---|
| `build-artifacts.py` | 从源 SQLite + 权威 mapping 构建合同与载荷；构建期断言 | `4823c8e7ec0bca2228f3d7710a3a99da809ae4eaa76c0cbc02c4d48d87dc854b` | 8295 |
| `contract-office-codes.json` | 冻结合同 | `c98a0b6dc8c9603a021af8a64f3c13b2f0f8dfa257ce7952cbc53007f2d14a22` | 5042 |
| `OFFICE_CODES.payload.tsv` | COPY 载荷，34162 行 × 11 字段 | `28ac7137915e681899ee0b4e6215e9e614e1b949951932be61d7cabe011b29ec` | 3213760 |
| `load-office-codes.py` | 隔离入口：`--selftest` / `A` 装载+全量回读 / `B` 真实错误回滚 | `88c668c4ef88289147497438d5cc618be0c3b1dc09dbe7dc257eefc1ef9c2392` | 23279 |
| `derive-entry.py` | 从母本派生正式入口（`open("xb")` 独占创建防覆盖） | `947d33b5201895f6f99b9b7fb476b2b6451cfc80a7e52e7839e1499a4bab68e7` | 2924 |
| `load-office-codes-formal.py` | **正式入口（派生产物，已入库）** | `5f30c03c636edd76ec89fef7cfe1d62b6337db2e3bbfb09826cc9f48abd07dd3` | 10016 |
| `iso-bootstrap.sh` | 隔离网络与替身 PG 的 `up`/`down` | `ff61b86729c4259b0fad39cb8dd903871ef6b0e2fa8196dbd6b54a4bce3dccd2` | 2060 |
| `run-raw.log` | 三次运行原始 stdout/stderr + 实际退出码 | `5bf15edb6d6d5a3a377dbe7f68a4d3947280f07e7dcb70f347ccb01b1f0b5407` | 4588 |
| `README.md` | 本文件 | — | — |

## 3. 正式入口的派生来源

| 项 | 值 |
|---|---|
| **模板提交号** | `a8d31a5742c9b154c233dc4b0b8d1a3193efd65a` |
| **模板摘要** | `2395d8519283de83f0f1ea4d30bc853d27c54ef429669fcae9d03ecb563f1b18`（`.batch8-8474-20261129/load-batch8-8474-formal.py`，12129 字节） |
| **生成后摘要** | `5f30c03c636edd76ec89fef7cfe1d62b6337db2e3bbfb09826cc9f48abd07dd3`（10016 字节） |

派生时**只替换**这六项：`ART_DIR`、`CONTRACT`、`CONTRACT_SHA`、`ALLOWED`、`ORDER`、`ADJUDICATED`。
`class Refused(` 之后的全部逻辑保持母本原样——含实例标记校验、角色校验、
固定 host/port/dbname、`--preflight-only` 路径、单表单事务、提交前 34162 行检查。

**刻意不从** `addr-codes-30157/load-addr-codes-formal.py` 派生：那个版本带
`f:`/`float.hex()` → `repr()` 的 COPY 转换，是 ADDR_CODES 两列 double 专用；
本表无 double，抄来只是死代码和多一处待验点。

`derive-entry.py` 用 `open("xb")` 独占创建，目标已存在即报错，防止静默覆盖在用入口。

## 4. 11 列完整性与来源（断言，非声明）

`build-artifacts.py` 在写出任何文件之前逐列断言，任一不符即中止；本次**无中止**：

- **列数**：mapping 11、源 `PRAGMA table_info` 11、合同 11、库内 information_schema 11
- **列序**：`sorted(columns, key=source_ordinal)`，并断言 `source_ordinal == 数组下标`，再与源 `cid` 逐列比对
- **主键序**：**独立**按 `source_pk_ordinal` 排序（与列序分开计算），并断言等于源 `PRAGMA` 的 `pk` 位次
- **可空性**：断言 `target_nullable_candidate == (not source notnull)`

列类型分布（断言得出）：**3 个 bigint + 8 个 text，无 double precision**。

| # | 源列 | 目标列 | 类型 | 源 NOT NULL |
|---|---|---|---|---|
| 0 | `c_office_id` | `c_u5f_office_u5f_id` | bigint | 是（PK） |
| 1 | `c_dy` | `c_u5f_dy` | bigint | 是 |
| 2 | `c_office_pinyin` | `c_u5f_office_u5f_pinyin` | text | 否 |
| 3 | `c_office_chn` | `c_u5f_office_u5f_chn` | text | 否 |
| 4 | `c_office_pinyin_alt` | `c_u5f_office_u5f_pinyin_u5f_alt` | text | 否 |
| 5 | `c_office_chn_alt` | `c_u5f_office_u5f_chn_u5f_alt` | text | 否 |
| 6 | `c_office_trans` | `c_u5f_office_u5f_trans` | text | 否 |
| 7 | `c_office_trans_alt` | `c_u5f_office_u5f_trans_u5f_alt` | text | 否 |
| 8 | `c_source` | `c_u5f_source` | bigint | 否 |
| 9 | `c_pages` | `c_u5f_pages` | text | 否 |
| 10 | `c_notes` | `c_u5f_notes` | text | 否 |

## 5. 载荷与回读

- **载荷**：TAB/CR/LF 分别转义为 `\t`/`\n`/`\r`；NULL 用 COPY 标记 `\N`；字面量反斜杠+N 写 `\\N`。
  本表无 double，故**载荷即 COPY 可接受文本**，`copy_bytes_for()` 原样返回并复核摘要
  ——同一份字节既是校验对象又是 COPY 输入。
- **回读**：`json_agg(json_build_array(<11 列> ORDER BY pk))` 在库内 base64 编码，
  客户端剥 CSV 引号、拼接 psql ~76 字符软换行后 `json.loads`。bigint 保持 int，
  NULL 保持 None，空串保持 `""`，字面量 `\N` 保持两字符——全由数据库判定。
- **摘要口径**：`sorted(编码行帧字节)` 排序后累加 `header_bytes + Σ帧 + trailer_bytes`，
  **不按主键排序**。

## 6. NULL 与空串分别核对（逐列，非总数）

`null_empty_census()` 分列统计，且**仅对 text 列统计空串**（bigint 列写 `= ''` 不合法）：

| 列 | 类型 | NULL 源/库 | 空串 源/库 |
|---|---|---|---|
| `c_u5f_office_u5f_id` | bigint | 0 / 0 | 不适用 |
| `c_u5f_dy` | bigint | 0 / 0 | 不适用 |
| `c_u5f_office_u5f_pinyin` | text | 0 / 0 | 0 / 0 |
| `c_u5f_office_u5f_chn` | text | 0 / 0 | 0 / 0 |
| `c_u5f_office_u5f_pinyin_u5f_alt` | text | 27736 / 27736 | 1631 / 1631 |
| `c_u5f_office_u5f_chn_u5f_alt` | text | 27634 / 27634 | 1630 / 1630 |
| `c_u5f_office_u5f_trans` | text | 11550 / 11550 | 1659 / 1659 |
| `c_u5f_office_u5f_trans_u5f_alt` | text | 30892 / 30892 | 1660 / 1660 |
| `c_u5f_source` | bigint | 28268 / 28268 | 不适用 |
| `c_u5f_pages` | text | 30187 / 30187 | 1660 / 1660 |
| `c_u5f_notes` | text | 30436 / 30436 | 1 / 1 |

`census_bad_columns = []`。

## 7. 隔离实跑（各一次）

| 运行 | 内容 | 结论 | 退出码 |
|---|---|---|---|
| RUN 1 | 五值自检（`\t\r\n` / NULL / 空串 / 字面量 `\N` / bigint） | PASS | 0 |
| RUN 2 | 装载 + 全量回读 | COMMITTED / PASS | 0 |
| RUN 3 | 真实数据库错误触发回滚 | ROLLED_BACK / 回滚后表不存在 | 0 |

RUN 3 的错误由**数据库自身**抛出（向已装载表插入空值违反对 NOT NULL 列）：

```
ERROR:  null value in column "c_u5f_dy" of relation "cbdb__office_u5f_codes" violates not-null constraint
```

回滚后 `to_regclass(...) = ABSENT`。

原始输出与退出码逐字见 `run-raw.log`。

## 8. 范围声明

- 未写生产库（全程在 `--internal` 隔离网络内的替身实例上）。
- 未重建镜像（沿用 `xiangrugu@sha256:2ba6c236…`）。
- 正式入口**已入库**，可从仓库直接复核 sha256（上一批 TEXT_INSTANCE 只生成未提交的问题本盒未重蹈）。
- 维护待办未触碰：`dict10-1283` builder 弱断言、PITFALLS 补录、`iso-bootstrap.sh` heredoc 改造、
  `addr-codes-30157/README.md` 过期 sha。
- 隔离环境用后销毁：`NO_ISO_CONTAINERS` / `NO_ISO_NETWORKS` / `PW_REMOVED`。
- 生产侧 `pg32`、`pg32b`、`xiangrugu-dev` 全程 `Up`，未重启、未改动。