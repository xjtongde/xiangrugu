# 香如故第一阶段数据导入结项报告

2026-12-09，第一阶段数据导入结项。32 主机 `192.168.3.32:5433` 上的 `pg32b/xiangrugu` 生产基线为 **1,325 张表**，待入库对象 **0**。第二阶段开发使用这座已验收的数据库。

## 源数据及位置

唯一权威源为 32 主机上的 `/mnt/wd61workmetadata/usedata`，包括 `chgis-v6/`、`harvard/` 和 `harvard-full/`。导入范围包括 CHGIS、CBDB、其他表格、空间矢量、栅格及配套源成员。项目导入快照位于 32 的 `/opt/mydocker/xiangrugu/data/imports/usedata/2026-10-07-bootstrap/`。

## 导入成果与验收

- 空间和栅格已完成导入，CBDB **78 张生产表**已入库。
- CBDB 大表独立源值验收 **10/10**，覆盖 **235 列、5,252,592 行**。Codex 在 32 核对了 10 个唯一分区及 50 件底层证据的绝对路径、大小和 SHA-256。
- Bretschneider 栅格的两个归档来源登记为一个逻辑绑定 `casefold-peking-1875-bretschneider`，源原件、生产 CRS 和仿射参数保持原样。

## 导入档案位置

原存于 38 的正式证据归档位于 `lx03:/mnt/wd61workmetadata/xiangrugu-one-back/dsh-phase1-evidence-20261210-210257/evidence-batch-20261210-205701.tar.gz`。归档 SHA-256 为 `4fae991d2a9e0de575a545bb628419aad0b0b2ddda55dc16b6d0ea8b983bff6c`。同目录的 `EVIDENCE-ARCHIVE-INDEX.json` 记录原路径和恢复布局。下表的包内路径以归档根为基准。

| 档案 | 主机与位置 |
|---|---|
| CBDB 正式结项清单及底层证据路径 | NAS 归档内的 `.b-batch-spatial-657-20261203/report/round175/CBDB-FINAL-MANIFEST.json`。DSH 回报 SHA-256 为 `e085fddc43c13dda89fd54f9ca17d59ced2a797bdf74d19f69f32ac1e17d521b`。 |
| 空间合同、生产收据与验收对账 | 32，`/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203/`。批次结项报告为 `report/round88/LEAD-SPATIAL-BATCH-CLOSEOUT.md`。 |
| 栅格导入清单与原件来源映射 | 32，`/opt/mydocker/xiangrugu/data/imports/raster-pkg-20261207/manifest.json` 和 `/opt/mydocker/xiangrugu/data/imports/bytea-pkg-20261207/manifest.json`。 |
| 映射、验收及特殊处置的盘点索引 | NAS 归档内的 `.b-batch-spatial-657-20261203/report/round177/LONGTERM-RETENTION-INVENTORY.json`。casefold 正式处置件为包内的 `.b-batch-spatial-657-20261203/report/round171/casefold-DECISION-A.json`。 |

## 结项后第一次完整备份

2026-12-09 19:14（北京时间）开始备份。归档为 PostgreSQL 18.6 生成的单库自定义格式备份，文件大小 **3,368,589,875 字节（3.14 GiB）**。

```text
root@lx03:/mnt/wd61workmetadata/xiangrugu-pg-data/xiangrugu-pg32b-20261209T191416+0800/xiangrugu-pg32b-20261209T191416+0800.dump
```

- **SHA-256** `ba0770717e98287d7a232c9d859935f8a34f4decd04bfb509aa50ae34d6d08af`
- **验证** `pg_restore` 离线完整读回通过，归档目录含 **1,325 项表数据**，目标位置的 `sha256sum -c` 校验通过。同目录保存同名 `.dump.sha256` 和 `.toc` 文件。

源件、快照、导入档案及备份文件保存在现场主机。Gitea 只保存本报告中的结项摘要和存放位置。
