# Codex 独立验收 —— 出处说明

## 1. 来源

- **来源：Codex 独立验收会话，经茶香转交。**
- **`EXIT_CODE=0`**，来自 Codex 工具的进程退出状态。
  该值**单独记录于本文件**，未写入 JSON，JSON 内不含任何退出码字段。
- 本 JSON 由 Codex 产生、经茶香转交；DSH 仅**原样落盘**，未做任何修改
  （未格式化、未重排键序、未增删任何字符、未添加结尾换行）。

## 2. 落盘校验

| 项 | 值 |
|---|---|
| 文件 | `addr-codes-30157/codex-acceptance.json` |
| 字节数 | **1312** |
| 结尾换行 | **无** |
| sha256 | `102802e75de9c5a9dc984620d488886cbfd6e36ed2e81c16911e857c05508e73` |

## 3. 验收方式

- 只读 PostgreSQL JSON 回读，对照权威 SQLite 源件。
- `read_mode` = `repeatable read; read only; JSON rows with float8send hex`
  —— 即只读事务、可重复读隔离，数值行以 JSON 承载，浮点列以 `float8send` 取原始
  IEEE-754 十六进制位，不经十进制文本，避免舍入影响。
- 源件：`bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400`
  的 `harvard/cbdb/cbdb_20260919.sqlite3`。
- 目标：`cbdb.cbdb__addr_u5f_codes`，库 `xiangrugu`，实例标记
  `3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc`，
  以 `xrg_loader` 身份读取。

## 4. 验收结论

| 项 | 结果 |
|---|---|
| 行数 | 源 30157 / 库 30157 |
| 列数 | 16，`columns_match` 为真 |
| 缺行 / 多行 | 0 / 0 |
| 值摘要 | 源、库、期望三处同为 `dfa619a7c3ca6cb04763abfe0867a538dba6474cd88244bdfcbcffddc9d8027b` |
| NULL 单元 | 源 182538 / 库 182538，逐列 NULL 匹配为真 |
| 空串单元 | 源 39399 / 库 39399，逐列空串匹配为真 |
| 主键 | 源 `c_addr_id` ↔ 库 `c_u5f_addr_u5f_id`，`pk_match` 为真 |
| 两列 double | `x_u5f_coord`、`y_u5f_coord` 各 14602 个 NULL（源库一致），**位级差异均为 0** |
| 合同文件 | `7e493bac4aab8d71e98c8680496c3174a0c4ec31fe9cb7655f61101293d650d9` |
| **结论** | **PASS** |

## 5. 处理声明

- JSON 原文由 Codex 产生、经茶香转交，DSH 仅原样落盘，**未做任何修改**。
- 前述出处、`EXIT_CODE`、验收方式等说明全部写在本文件，未混入 JSON；
  `codex-acceptance.json` 内只有那一行 JSON 本身。
- 本批其余证据：`formal-import-raw.log`（执行方 a02 证据）、
  `lead-boxcheck.md`（lead 只读实测与独立复算），三方来源互相独立。