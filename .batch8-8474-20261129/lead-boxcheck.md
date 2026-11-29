# lead-boxcheck.md —— lead 只读核对

来源：lead (a01) 会话内 bash 只读实测

本文件记录 lead 在归档会话中对基线、入口与导入结果的独立实测结果，均为只读命令输出。

## 1. 基线提交与 origin 同步状态

```
HEAD = f1e93749d4953568625cbad916441a120b274b50
origin/dsh/p01-real-prep-20261113 = f1e93749d4953568625cbad916441a120b274b50
git rev-list --left-right --count origin/dsh/p01-real-prep-20261113...HEAD  →  0	0
```

本地 HEAD 与 origin 目标分支完全一致（领先 0、落后 0）。

## 2. 工作树状态

```
staged = 0
M      = 2    （docs/superpowers/evidence/2026-11-13-p01-real-prep/ 下两个证据文件未提交）
untracked：227 → 230（a02 新增三个只读核对脚本，保持未跟踪）
```

M=2 的两个文件：

- `docs/superpowers/evidence/2026-11-13-p01-real-prep/p01-entry/xrg_p01_entry.py`
- `docs/superpowers/evidence/2026-11-13-p01-real-prep/rehearsal-evidence.json`

## 3. 固定正式入口

```
sha256 = 2395d8519283de83f0f1ea4d30bc853d27c54ef429669fcae9d03ecb563f1b18
bytes  = 12129
来源    = 从 f1e93749d4953568625cbad916441a120b274b50 直取
```

## 4. 导入结果行数

| 表 | 行数 |
|---|---|
| EVENTS_DATA | 427 |
| ASSOC_CODE_TYPE_REL | 463 |
| KINSHIP_CODES | 488 |
| ETHNICITY_TRIBE_CODES | 498 |
| BIOG_INST_DATA | 571 |
| NIAN_HAO | 682 |
| SOCIAL_INSTITUTION_NAME_CODES | 2603 |
| OFFICE_TYPE_TREE | 2742 |
| **合计** | **8474** |

## 5. 合同文件摘要

```
contract-eight-tables.json sha256 = d3462969ba1e5c1b1c6f2f50cad4421f5e03e76b3657dc18704c564fa0935a27
```