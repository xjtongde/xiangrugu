# lead-boxcheck.md —— lead 只读核对

来源：lead (a01) 会话内 bash 只读实测

本文件记录 lead 在归档会话中对基线、固定入口与交付三态的独立实测结果，均为只读命令输出。

## 1. 基线提交与 origin 同步状态

```
HEAD = f8f75fb86ee0e4620cb3e8a98141be4b88bd4c32
origin/dsh/p01-real-prep-20261113 = f8f75fb86ee0e4620cb3e8a98141be4b88bd4c32
git rev-list --left-right --count origin/dsh/p01-real-prep-20261113...HEAD  →  0	0
```

本地 HEAD 与 origin 目标分支完全一致（领先 0、落后 0）。

## 2. 派生正式入口

```
path   = text-instance-9817/load-text-instance-formal.py
sha256 = aa2387c6c3ecd0b36efb704eef2feb9d7d8f78db1c31f79e569b36dfc5d0f909
bytes  = 10044
```

lead 派工前在本地预演生成同一入口，得到相同 sha256 与字节数；32 主机实测同值。

## 3. 冻结合同与载荷

```
contract-text-instance.json       sha256 = 67409ac66d74244b6b49cfce7de8c5ae4c35a7c18eab3a38ead6a92000a2e1c3
TEXT_INSTANCE_DATA.payload.tsv    sha256 = 0be73b0122a52e34206f61ec2a2feb6c1651ea262b7e3d557cb691eed8f19f2b
TEXT_INSTANCE_DATA.payload.tsv    行数   = 9817
```

## 4. 收盒实测（工作树状态）

```
staged    = 0
M         = 2    （docs/superpowers/evidence/2026-11-13-p01-real-prep/ 下两个证据文件未提交）
untracked = 230  （原地保留）
```

`text-instance-9817/iso-independent-check.py` 与 HEAD 逐字节一致：

```
worktree sha256 = 33db4746ad51e551fd43ba67f659d91ca0ae67b8772ce4947e504fbe1e9d5682
HEAD     sha256 = 33db4746ad51e551fd43ba67f659d91ca0ae67b8772ce4947e504fbe1e9d5682
```

（该文件曾在本盒执行期被临时改动端口、随即还原；上列两值同值即为还原后状态。）

## 5. 交付三态

| 侧面 | 状态 |
|---|---|
| Gitea `dsh/p01-real-prep-20261113` | `f8f75fb`，本盒归档提交前未产生新提交 |
| Codex 独立验收 | 待回读（结论经茶香转交，见 `codex-acceptance.json`） |
| 32 生产库 `pg32b:5433/xiangrugu` | `cbdb.cbdb__text_u5f_instance_u5f_data` 已装载 9817 行 |