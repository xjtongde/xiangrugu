# Codex 独立验收 —— 出处说明

## 1. 来源

- **来源：Codex 独立验收会话，经茶香转交。**
- **退出码：0**（来自 Codex 工具的进程退出状态）。
  该值**单列记录于本文件**，未写入 JSON，JSON 内不含任何退出码字段。
- 本 JSON 由 Codex 产生、经茶香转交；DSH 仅**原样落盘**，未做任何修改
  （未格式化、未重排键序、未增删任何字符）。

## 2. 落盘校验

| 项 | 值 |
|---|---|
| 文件 | `office-codes-34162/codex-acceptance.json` |
| 字节数 | **1364** |
| 结尾换行 | **有，且仅一个 LF** |
| 换行符总数 | **1** |
| sha256 | `699934c4cb83ab1bf07d608d9ae8ac3af2f2faf4cdaf06113d2bc9cc34a6df08` |

文件内容为一行 JSON + 一个换行符，无结尾空行。

## 3. 验收方式

- `read_mode` = `repeatable read read only` —— 只读事务、可重复读隔离。
- 以只读回读对照权威 SQLite 源件，未对生产库执行任何写操作。
- `git_commit` 固定为 `1ba31be4a43629408e4e42bd3802c2a522c512fd`，即本批装载所用的固定提交。
- 源件：`bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400`
  的 `harvard/cbdb/cbdb_20260919.sqlite3`。
- 目标：`db` = `pg32b:5433/xiangrugu`，表 `cbdb.cbdb__office_u5f_codes`，
  实例标记 `3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc`。
- 合同：`contract_file_sha256` = `c98a0b6dc8c9603a021af8a64f3c13b2f0f8dfa257ce7952cbc53007f2d14a22`。

## 4. 验收结论

| 项 | 结果 |
|---|---|
| 行数 | 库 34162 / 源 34162 |
| 列数 | 11，`column_metadata_match` 为真 |
| 缺行 / 多行 / 值差异 | 0 / 0 / 0 |
| 值摘要 | 源、库、期望三处同为 `b3b3b8a26932a3804b77ae2f5ff01bab45228cdb505a6b6da26835ddb0d2c415` |
| 主键 | `["c_u5f_office_u5f_id"]`，`pk_match` 为真 |
| NULL 与空串 | `null_empty_order` 为 `[source_null, db_null, source_empty, db_empty]`；11 列 `null_empty_by_column` 逐列源库全部一致（bigint 列空串记为 `null`，因该类型无空串概念） |
| **结论** | **PASS** |

NULL 与空串逐列数值（源 NULL / 库 NULL / 源空串 / 库空串）：

| 列 | 值 |
|---|---|
| `c_office_id` | [0, 0, null, null] |
| `c_dy` | [0, 0, null, null] |
| `c_office_pinyin` | [0, 0, 0, 0] |
| `c_office_chn` | [0, 0, 0, 0] |
| `c_office_pinyin_alt` | [27736, 27736, 1631, 1631] |
| `c_office_chn_alt` | [27634, 27634, 1630, 1630] |
| `c_office_trans` | [11550, 11550, 1659, 1659] |
| `c_office_trans_alt` | [30892, 30892, 1660, 1660] |
| `c_source` | [28268, 28268, null, null] |
| `c_pages` | [30187, 30187, 1660, 1660] |
| `c_notes` | [30436, 30436, 1, 1] |

## 5. 处理声明

- JSON 原文由 Codex 产生、经茶香转交，DSH 仅原样落盘，**未做任何修改**。
- 出处、退出码、验收方式等说明全部写在本文件，未混入 JSON；
  `codex-acceptance.json` 内只有那一行 JSON 本身加一个换行符。
- 本批其余证据：`formal-import-raw.log`（执行方 a02 证据）、`lead-boxcheck.md`
  （lead 只读实测），三方来源互相独立。