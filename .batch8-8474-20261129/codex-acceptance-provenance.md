# codex-acceptance-provenance.md —— Codex 独立验收出处说明

本文件说明同目录 `codex-acceptance.json` 的来源与处理方式。出处信息刻意不写入该 JSON，以保证 JSON 为单一、稳定、可解析的验收结论文档。

## 内容来源

`codex-acceptance.json` 的内容来源：Codex 独立验收会话，经茶香转交。

## 进程退出码

EXIT_CODE=0

该退出码来自 Codex 工具的进程退出状态，单独记录于此，不写入 JSON 文件。

## 验收方式

- 只读 PostgreSQL JSON 回读对照权威 SQLite
- 8 表 8474 行
- 缺行 0、多行 0、值差异 0
- 8 个值摘要全匹配
- 3 个复合主键顺序全匹配
- NULL 与空串逐列一致
- 三张含控制字符表逐字节一致
- 结论 PASS

## 处理声明

该 JSON 由 Codex 产生、经茶香转交，DSH 仅原样落盘，未做任何修改。落盘时保持单行、未格式化、未重排键序、未增删换行。

## 归档时核验

- `python3 -m json.tool codex-acceptance.json` 通过
- 八表 `rows_target` 求和 = 8474，顶层 `verdict` = PASS
- JSON 内 `contract_file_sha256` 与同目录合同文件实测摘要一致：
  `d3462969ba1e5c1b1c6f2f50cad4421f5e03e76b3657dc18704c564fa0935a27`
- 落盘文件 sha256：`224c6423cb4ed128c5edda359db43b8572f1360c8c327c92ba553ed3af355f84`（4532 字节，无结尾换行）