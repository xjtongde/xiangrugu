来源：lead (a01) 会话内 bash 只读实测
说明：本文件只记录只读实测结果，不构成对生产库的任何写入。固定提交 1ba31be4a43629408e4e42bd3802c2a522c512fd。

## 1. 基线

```
HEAD   = 1ba31be4a43629408e4e42bd3802c2a522c512fd
origin = 1ba31be4a43629408e4e42bd3802c2a522c512fd
git rev-list --left-right --count origin/dsh/p01-real-prep-20261113...HEAD
0	0
staged    = 0
M         = 2
untracked = 230
```

## 2. 从固定提交直取的三工件摘要

从 1ba31be 直取（非工作树、非手抄）：

| 工件 | sha256 | 字节数 |
|---|---|---|
| `load-office-codes-formal.py` | `5f30c03c636edd76ec89fef7cfe1d62b6337db2e3bbfb09826cc9f48abd07dd3` | 10016 |
| `contract-office-codes.json` | `c98a0b6dc8c9603a021af8a64f3c13b2f0f8dfa257ce7952cbc53007f2d14a22` | 5042 |
| `OFFICE_CODES.payload.tsv` | `28ac7137915e681899ee0b4e6215e9e614e1b949951932be61d7cabe011b29ec` | 3213760（34162 行） |

三项与执行侧 `sha256sum -c` 的三行「成功」逐一吻合，故"执行的就是固定提交里的那份"成立。

## 3. 写前核对：四条放行条件

| # | 条件 | 实测 | 满足 |
|---|---|---|---|
| 1 | 退出码 0 | `PREFLIGHT_EXIT=0` | 是 |
| 2 | 目标 `cbdb__office_u5f_codes` 为 ABSENT | `"absent:cbdb__office_u5f_codes": "ABSENT"` | 是 |
| 3 | 实例标记 = `3d93fc77…20c1fc` | `"instance_marker": "3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc"` | 是 |
| 4 | 含 `NO_WRITE_PREFLIGHT_OK` 且 `writes_performed=false` | `"writes_performed": false, "outcome": "NO_WRITE_PREFLIGHT_OK"` | 是 |

四条全部满足后才执行正式装载。

## 4. 装载结果

| 项 | 值 |
|---|---|
| outcome | `COMMITTED` |
| `pre_commit_counts` | `{"OFFICE_CODES": 34162}` |
| `statements_sent` | `1` |
| `create_schema_emitted` | `false`（`cbdb` schema 沿用既有，本表只发一条 CREATE TABLE） |
| `FORMAL_IMPORT_EXIT` | `0` |
| 正式入口执行次数 | **1** |
| 是否重试 | **否** |

## 5. 收盒实测

```
HEAD = 1ba31be4a43629408e4e42bd3802c2a522c512fd   （装载后未产生新提交）
staged = 0 / M = 2 / untracked = 230
```
装载后三工件摘要未漂移，仍等于第 2 节所列值。

## 6. Codex JSON 独立校验结论

| 项 | 实测 | 期望 | 一致 |
|---|---|---|---|
| 字节数 | **1364**（含末尾一个 LF） | 1364 | 是 |
| sha256 | `699934c4cb83ab1bf07d608d9ae8ac3af2f2faf4cdaf06113d2bc9cc34a6df08` | 同 | 是 |
| `git_commit` | `1ba31be4a43629408e4e42bd3802c2a522c512fd` | 固定提交 | 是 |
| `contract_file_sha256` | `c98a0b6dc8c9603a021af8a64f3c13b2f0f8dfa257ce7952cbc53007f2d14a22` | 磁盘合同 | 是 |
| 行数 | `rows` 34162 / `source_rows` 34162 | 34162 | 是 |
| 列数 | `cols` 11 | 11 | 是 |
| 主键 | `pk` `["c_u5f_office_u5f_id"]`、`pk_match` 为真 | 匹配 | 是 |
| 缺行 / 多行 / 值差异 | `missing_rows` 0 / `extra_rows` 0 / `value_diff_rows` 0 | 全 0 | 是 |
| 值摘要 | 源 / 库 / 期望三处同为 `b3b3b8a26932a3804b77ae2f5ff01bab45228cdb505a6b6da26835ddb0d2c415` | 同 | 是 |
| NULL 与空串 | 11 列 `null_empty_by_column` 源库逐列一致 | 全一致 | 是 |
| `verdict` | `PASS` | PASS | 是 |
| JSON 可解析 | `python3 -m json.tool` 通过 | 通过 | 是 |

## 7. 说明

- 本文件所有数字均为只读实测与本地复算所得，未对生产库执行任何写操作。
- 与 `formal-import-raw.log`（执行方 a02 证据）、`codex-acceptance.json`（Codex 独立验收）
  互为独立来源。