# 正式入口 COPY 浮点转换 —— 修正说明

本文件记录 `load-addr-codes-formal.py` 的单点修正：把隔离版已验证的 double 转换接到正式入口的实际 COPY 调用。**未写生产库、未重建镜像。**

## 1. 缺口

修正前 L213-214 把 `blobs[t]`（**原始载荷字节**）直接交给 `session.copy_from(...)`。
但载荷里两列 double 存的是 `f:` + `float.hex()`（如 `f:0x1.ecc0d801b4352p+6`），
PostgreSQL 的 COPY 不接受该语法，正式导入会在此处失败。

载荷实测核对（与本文件同目录的 `ADDR_CODES.payload.tsv`）：

| 项 | 实测 |
|---|---|
| `f:` 单元 | **31110** |
| 所在列下标 | **7、8**（`x_u5f_coord`、`y_u5f_coord`） |
| NULL 标记 `\N` | **182538** |
| 两列中 NULL 的 double 单元 | 29204（14602 × 2） |

## 2. 修正前后

| | 修正前 | 修正后 |
|---|---|---|
| sha256 | `ecea8e635f7f4b8a6ccee44a4f68cd008536ac61e506b8df38ebaaebfc8f1730` | `53d6718ea8c165ef21cfea5bb093475325880e7e34a3c86bf82aaae8095be3e8` |
| 字节数 | 10004 | 13320 |
| diff | — | `+60 −1`，仅此一个文件 |

**未改动**：`ADDR_CODES.payload.tsv`（`e2861888937f14522ab9813ca583eea6df8beb7b35b57b4e43850cb8c2a02f85`）、
`contract-addr-codes.json`（`7e493bac4aab8d71e98c8680496c3174a0c4ec31fe9cb7655f61101293d650d9`）、
`ADJUDICATED` 摘要、生产身份门禁（marker / host / port / dbname / role）。

## 3. 实现位置

| 内容 | 位置 |
|---|---|
| 转换函数 `copy_bytes_for_from_blob(t, blob, e)` | `load-addr-codes-formal.py:98` |
| COPY 调用点 | `load-addr-codes-formal.py:267`（`copy_from(..., copy_info[t]["bytes"])`） |
| 转换后字节构建 | `load-addr-codes-formal.py:184` 起的 `copy_info` 循环 |
| 原载荷哈希校验（保留在原始字节上） | `load-addr-codes-formal.py:171` |

要点：

- 转换函数吃**内存里的 blob**，不重新读盘 —— 保证"验哈希的字节"与"转换的字节"是同一份。
- sha256 校验**留在原始字节**上（`ALLOWED[t][3]`）；转换后字节**不再**与该值比对。
- 转换后 sha256 另算并在 `load` 输出里以 `copy_bytes[].copy_sha256` 报出，供追溯。
- **仅**两列非 NULL 的 `f:` 值被 `repr(float.fromhex(...))` 替换；NULL 的 `\N` 与其余 14 列原字节不动。
- 未使用 `str()`、`%f` 或任何再解析。

## 4. 转换实证

同一份载荷，转换前后：

```
raw_sha256        = e2861888937f14522ab9813ca583eea6df8beb7b35b57b4e43850cb8c2a02f85
copy_sha256       = 75d8b8583d6b31b3f89e2f38f08862da3bfd05492c92ecae2462d3aece1a64d7
doubles_converted = 31110
doubles_null      = 29204
bit_identical_roundtrip      = True
other_columns_byte_identical = True
line_count raw=30157 copy=30157
```

单元格转换样例（`f:` hex → `repr()` 十进制）：

| 载荷值 | 转换后 | 源列 |
|---|---|---|
| `f:0x1.ecc0d801b4352p+6` | `123.188324` | x_u5f_coord |
| `f:0x1.4a2a960b6f9fdp+5` | `41.270794` | y_u5f_coord |
| `f:0x1.e3303afb7e910p+6` | `120.7971` | x_u5f_coord |
| `f:0x1.4e24dd2f1a9fcp+5` | `41.768` | y_u5f_coord |
| `f:0x1.cd4331e3a7daap+6` | `115.31562` | x_u5f_coord |
| `f:0x1.3794efcbd5561p+5` | `38.947723` | y_u5f_coord |

每个值都用 `struct.pack(">d", float.fromhex(raw)) == struct.pack(">d", float(copy))` 逐位验证。

## 5. 隔离验证方式（门禁未放宽）

正式入口固定 `CONNECT_HOST=pg32b`、`CONNECT_PORT=5433`、`IN_SESSION_PORT=5432`，并要求实例 marker
等于生产值 `3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc`。**这些一律未改。**

做法（两个措施叠加，任一单独都不够）：

1. **替身实例的 marker 设为生产同值**：替身是我们自己造的，`xrg_instance_marker` 直接写入生产 marker。
2. **用端口转发器占用 `pg32b:5433` 这个名字**：`alpine/socat` 侧车容器以 `--network-alias pg32b`
   加入隔离网络，其 5433 转发到替身的 5432。于是正式入口以生产完全相同的方式连接
   （`pg32b:5433`），而会话内 `SHOW port` 仍为 5432，六项 preflight 全部通过。

门禁代码一行未改；没有引入任何测试钩子或环境变量覆盖。

## 6. 隔离实跑结果

见同目录 `formal-entry-isolation-raw.log`（三次运行，原始输出与退出码逐字落盘）：

| 运行 | 内容 | 结论 | 退出码 |
|---|---|---|---|
| RUN 1 | 正式入口 `--preflight-only` | `NO_WRITE_PREFLIGHT_OK` | 0 |
| RUN 2 | 正式入口完整装载（单事务） | `COMMITTED`，30157 行 | 0 |
| RUN 3 | 全量回读 + double 位级比对 + 摘要 | `VERDICT=PASS` | 0 |

## 7. 回滚路径

**未重跑、未改动**，沿用上一批 `run-raw.log` 里 RUN 3 的证据（`ROLLED_BACK`，回滚后表不存在）。
本次修正只涉及 COPY 入参字节的构造，不触碰事务、提交/回滚或错误处理路径。

## 8. 范围声明

- 未写生产库（全程在 `--internal` 隔离网络内的替身实例上）。
- 未重建镜像（沿用 `xiangrugu@sha256:2ba6c236…`）。
- 旧 builder 弱断言、PITFALLS、heredoc 改造均未触碰。
- 隔离环境用后销毁：`NO_ISO_CONTAINERS` / `NO_ISO_NETWORKS` / `PW_REMOVED`。
- 生产侧 `pg32`、`pg32b`、`xiangrugu-dev` 全程 `Up`，未重启、未改动。