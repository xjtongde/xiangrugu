# codex-acceptance-provenance.md —— Codex 独立验收出处说明

本文件说明同目录 `codex-acceptance.json` 的来源与处理方式。出处信息刻意不写入该 JSON，以保证 JSON 为单一、稳定、可解析的验收结论文档。

## 内容来源

`codex-acceptance.json` 的内容来源：Codex 独立验收会话，经茶香转交。

## 进程退出码

EXIT_CODE=0

该退出码来自 Codex 工具的进程退出状态，单独记录于此，不写入 JSON 文件。

## 验收方式

- 只读 PostgreSQL JSON 回读对照权威 SQLite
- 9817 行、31 列
- 缺行 0、多行 0
- 值差异 0
- SQLite 与库内值摘要均为 `8d0d31e5c3a228bdf01d39a4366154060f30dae79e672ca494278d4339dbc79e`
- NULL 174860 与空串 227 源库一致
- 三列主键顺序匹配（源名 ↔ 目标列名）
- 结论 PASS

## 处理声明

该 JSON 由 Codex 产生、经茶香转交，DSH 仅原样落盘，未做任何修改。落盘时保持单行、未格式化、未重排键序、未增删换行。

## 归档时核验

- `python3 -m json.tool codex-acceptance.json` 通过
- `target_rows` = 9817、`columns` = 31、`verdict` = PASS
- JSON 内 `contract_file_sha256` 与同目录合同文件实测摘要一致：
  `67409ac66d74244b6b49cfce7de8c5ae4c35a7c18eab3a38ead6a92000a2e1c3`
- JSON 内 `source_file_sha256` = `bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400`（与源成员 m007906 订正件一致）
- 落盘文件 sha256：`93784bd836349270f8d2e6b43235a60071f01472842bd864a01d5847260052ab`（1192 字节，无结尾换行）