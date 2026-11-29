来源：lead (a01) 会话内 bash 只读实测
说明：本文件只记录只读实测结果，不构成对生产库的任何写入。固定提交 3082bd82d7e40405eb89c72f509709ba1d368b7b。

## 1. 基线

```
HEAD   = 3082bd82d7e40405eb89c72f509709ba1d368b7b
origin = 3082bd82d7e40405eb89c72f509709ba1d368b7b
git rev-list --left-right --count origin/dsh/p01-real-prep-20261113...HEAD
0	0
```

## 2. 从固定提交直取的三个工件摘要

从 3082bd8 直取（非工作树、非手抄）：

| 工件 | sha256 | 字节数 |
|---|---|---|
| `load-addr-codes-formal.py` | `53d6718ea8c165ef21cfea5bb093475325880e7e34a3c86bf82aaae8095be3e8` | 13320 |
| `ADDR_CODES.payload.tsv` | `e2861888937f14522ab9813ca583eea6df8beb7b35b57b4e43850cb8c2a02f85` | 2991717（30157 行） |
| `contract-addr-codes.json` | `7e493bac4aab8d71e98c8680496c3174a0c4ec31fe9cb7655f61101293d650d9` | 6879 |

三项与 32 主机实际参与导入的工件逐一相符，故"执行的就是固定提交里的那份"成立。

## 3. lead 独立复现 COPY 转换

不调用正式入口的代码，从原载荷本地按同一语义独立重算：

```
raw_sha256              = e2861888937f14522ab9813ca583eea6df8beb7b35b57b4e43850cb8c2a02f85
copy_sha256             = 75d8b8583d6b31b3f89e2f38f08862da3bfd05492c92ecae2462d3aece1a64d7
doubles_converted       = 31110
doubles_null            = 29204
bit_roundtrip_mismatches = 0
other_column_byte_diffs  = 0
```

与生产导入报出的 `copy_bytes.ADDR_CODES` 逐值一致：

| 项 | 本地独立复算 | 生产导入报出 | 一致 |
|---|---|---|---|
| `copy_sha256` | `75d8b8583d6b31b3f89e2f38f08862da3bfd05492c92ecae2462d3aece1a64d7` | 同 | 是 |
| `raw_sha256` | `e2861888…a02f85` | 同 | 是 |
| `doubles_converted` | 31110 | 31110 | 是 |
| `doubles_null` | 29204 | 29204 | 是 |
| 位级往返不匹配 | 0 | — | — |
| 其余 14 列逐字节差异 | 0 | — | — |

结论：正式导入实际送入 COPY 的字节，可由原载荷在库外独立重算得到同一摘要。

## 4. 收盒实测

```
staged    = 0
M         = 2      （docs/superpowers 两个文件保持未提交）
untracked = 230    （原地保留）
HEAD      = 3082bd82d7e40405eb89c72f509709ba1d368b7b  （本盒前未产生新提交）
```

README 未被改动的实证：`addr-codes-30157/README.md` 中正式入口一节仍记录旧 sha
`ecea8e63…`，与"本盒不处理 README"的指示一致，未被人为同步为新值。

## 5. 说明

- 本文件所有数字均为只读实测所得，未对生产库执行任何写操作。
- 与 `formal-import-raw.log`（执行方证据）互为独立来源：该文件来自执行会话，本文件来自 lead 会话的独立复算。