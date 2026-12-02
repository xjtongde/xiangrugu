# 72 表入口修复与隔离演练

基线 `bc1b56b393797ffd626ec693238c71f9c8426405`。

## 零、先说三句

```
① 入口三个阻断已修复，隔离演练正例 + 两反例全部通过。
② chgis 现为 3 张表（OID 490079/490088/490112，行数 59/59/3389）。上一盒误建的 2 张
   已由 lead 依茶香授权于 2026-12-02 19:25 删除，单事务 + RESTRICT，退出码 0。
   库内实体已不存在；取证材料仍在，未受影响。
③ 本盒对生产库 pg32b 只做只读查询，零写入。
```

---

## 一、三个阻断的修复

### 阻断①：入口直接执行含 DROP 的 ddl.sql

**修前：**
```python
lines.append("\\i /tmp/e_%s_ddl.sql" % suf)      # 执行工件里的 DROP
```

**修后：**
```python
lines.append(create_table_sql(suf))              # 内联提取的 CREATE
```

新增两个函数：

```python
def create_table_sql(suf):
    """读 ddl.sql → 定位 "CREATE TABLE" → 只取该段 → 返回"""
    text = open(os.path.join(w, "ddl.sql")).read()
    start = text.upper().index("CREATE TABLE")
    return text[start:].strip()

def assert_no_forbidden(text, where):
    """检查【即将发给 psql 的完整脚本文本】，不是入口源码"""
```

**同时把 `\i post.sql` 也改成内联**，现在生成的脚本里 `\i` 出现 **0 次** ——
执行的每一个字节都在发送前自检的覆盖范围内。

**实证（P1，用具体的 011afb6c 证明）：**
```
源文件 work/p72/011afb6c/ddl.sql 前 3 行:
  行1: DROP TABLE IF EXISTS harvard_..._011afb6c;     ← 有 DROP
  行2: CREATE TABLE harvard_..._011afb6c (
  行3:   sg_row integer PRIMARY KEY,

create_table_sql('011afb6c') 返回的前 3 行:
  行1: CREATE TABLE harvard_..._011afb6c (            ← DROP 被丢掉了
  行2:   sg_row integer PRIMARY KEY,
  行3:   sg_wkt text,

断言:
  源文件首行含 DROP:              True
  create_table_sql 首行含 DROP:   False
  create_table_sql 全文含 DROP:   False

生成的完整脚本里 011afb6c 段的定位:
  脚本第 5 行: CREATE TABLE harvard_..._011afb6c (
  脚本第 4 行: DO $$ ... ROLE_MISMATCH ...             ← 上一行是角色校验，没有 DROP

脚本里 'DROP' 出现的行数: 0
```

### 阻断②：完全没有角色切换

**修后，`build_script` 生成的第 3、4 行：**
```sql
BEGIN;                                                                    -- 行 2
SET LOCAL ROLE xiangrugu_loader;                                          -- 行 3
DO $$ BEGIN IF current_user <> 'xiangrugu_loader' THEN
    RAISE EXCEPTION 'ROLE_MISMATCH current_user=%', current_user; END IF; END $$;   -- 行 4
```

**位置在 `BEGIN` 之后。`SET LOCAL` 随事务结束自动失效。**

**实证（演练建表后的实际属主）：**
```
r72c 72 张表，属主集合 = {xiangrugu_loader}
```
**不是 postgres。**

### 阻断③：校验全部移到 COMMIT 之前

**代码位置：`build_script` 末尾，`lines.append("COMMIT;")` 之前。**

| 校验 | 条数 | 内容 |
|---|---|---|
| BATCH_COUNT | 1 | 批次表数 ≥ 72 |
| PROTECTED_ROWS | 3 | 受保护三表行数 59/59/3389 |
| OWNER | 72 | 每表属主 == xiangrugu_loader |
| GEOMTYPE | 72 | `postgis_typmod_type` == 目标类型 |
| DIMS | 72 | `postgis_typmod_dims` == 2 或 3 |
| NULLGEOM | 72 | 每表空几何数 == 0 |
| ROWMISMATCH | 144 | 每表行数 == 合同 records（拷贝后 + COMMIT 前） |
| **DO 块合计** | **149** | |
| **COMMIT 次数** | **1** | |

**ROWMISMATCH 144 = 72 × 2，不是重复 bug**：一条在 `\copy` 之后立即校验（拷贝完就查），
一条在 COMMIT 前的综合校验块里（连同属主/类型/维度/空几何一起）。

**步骤 5 已改名：**
```
修前  "步骤 5/5  提交前核对"          ← 实际在 COMMIT 之后，名不副实
修后  "步骤 5/5  提交后审计（事务已 COMMIT，以下为事后核对，不是提交前校验）"
```

---

## 二、入口摘要

```
文件   .b-batch-spatial-657-20261203/tools/prod_entry_72.py
行数   506（修前 327）
sha256 ddb013e247b15830b47eec573835f5478bf66e5c076f8f284771c82c998e96df
       修前 9c8d31f2a719b3fd391cf4237ab5ba9be82862b7184fcd6f62245df9241cd684
```

**入口源码里禁用词出现 7 次，全部是自检机制本身，不是可执行语句：**
```
197  FORBIDDEN = ("DROP", "TRUNCATE", "DELETE", "CASCADE", "IF EXISTS")   ← 检查清单
201-204  docstring 说明为什么要剥掉 DROP
225      注释：how a DROP reached production before
258      注释：ddl.sql 首行是 DROP
445      print("发送前自检: ... 出现 0 次")                                ← 提示文案
```

**真正的判据是「即将发送的脚本文本」：**
```
发送前自检: 脚本文本 165604 字节，DROP/TRUNCATE/DELETE/CASCADE/IF EXISTS 出现 0 次
\i 外部引入: 0 次
```

---

## 三、所用工件清单

```
_in/release-72-contract.json         5057b0dabf58e2f2f65cfd1f8853f38d374ec5468befbf0241b3e7b866000586
_in/release-72-artifacts.json        f91da7a9f982ee5a80a6034af89635feb3352d5e2f057e88d68a0868331d70c2
_in/release-72-empty-baseline.json   836144a64e1f3bd657807fb7bbd5326c55854ef20ed0a3bf640f6d059f2e40c3
_in/release-72-whitelist.json        c35b457cfbfa7bedb184d98d3cf91dd9238018664039259f2b7005c6949e928b
```

工件目录 `work/p72/<suffix>/` 共 72 份，每份 `copy.tsv` + `ddl.sql` + `post.sql` + `copy.sql`
（+ 16 份 `undecodable.json`）。入口逐个比对 `copy.tsv` 的 sha256 与行数：

```
OK  72 份 payload 摘要与行数全部相符
```

**ddl.sql 仍留在工件目录里（未修改、未删除），但入口不再执行它 —— 只从中提取 CREATE 段。**

---

## 四、隔离目标

```
实例    xrg-iso-spatial-pg（容器，宿主 127.0.0.1:5443 → 容器 5432）
数据库  xiangrugu_drill          ← 专用演练库，不是生产的 xiangrugu
schema  r72c                     ← 专用演练 schema
角色    xiangrugu_loader
扩展    postgis 3.6.4
```

### 与生产的差异（逐项列清）

| 项 | 生产 pg32b / xiangrugu / chgis | 演练 xrg-iso-spatial-pg / xiangrugu_drill / r72c |
|---|---|---|
| 实例可达性 | 宿主网络，pg32 同机 | 本地容器，单机 |
| 数据库 | xiangrugu（含 cbdb/chgis/harv 等） | xiangrugu_drill（空库，只有 public + spatial_ref_sys） |
| 受保护三表 | rzh_1251 / rzh_utf8 / 9784b044 存在 | **不存在** → 锚点改用「schema 存在」 |
| schema owner | postgres | postgres（相同） |
| schema ACL | `{postgres=UC/postgres, xiangrugu_loader=UC/postgres}` | `{postgres=UC/postgres, xiangrugu_loader=UC/postgres}`（**相同**） |
| 角色属性 | `rolsuper=f rolcanlogin=f rolcreatedb=f rolcreaterole=f rolinherit=t rolreplication=f rolbypassrls=f` | **逐位相同** |

### 本盒对隔离实例的改动（全部列明）

```
① CREATE ROLE xiangrugu_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
                                   NOREPLICATION NOBYPASSRLS
   随后 ALTER ROLE xiangrugu_loader INHERIT  ← 首次建时漏了，生产是 t，已对齐

   两侧最终属性逐位对比:
     隔离 xiangrugu_loader|f|f|f|f|t|f|f
     生产 xiangrugu_loader|f|f|f|f|t|f|f     ← 完全相同

② CREATE DATABASE xiangrugu_drill ...
③ CREATE SCHEMA r72c
④ GRANT USAGE, CREATE ON SCHEMA r72c TO xiangrugu_loader
   （与生产 chgis 的 ACL 完全一致）
```

**隔离实例 xrg-iso-spatial-pg 新增了一个 NOLOGIN 角色 xiangrugu_loader，
属性与生产 pg32b 的同名角色逐位相同。这是演练所需的最小改动，
不影响 r72 / r72b 里的既有数据（复核：r72=2 张、r72b=72 张，未动）。**

---

## 五、演练结果

### 正例：完整整批

```
命令  python3 /tmp/prod_entry_72.py --rehearse iso
```

原始输出：
```
====================================================================
DIAGNOSTIC_ONLY  演练模式，不对生产做任何事
  目标: container=xrg-iso-spatial-pg db=xiangrugu_drill schema=r72c
  与生产的差异: 隔离实例 xrg-iso-spatial-pg(127.0.0.1:5443) 上的独立库 xiangrugu_drill,
  专用的空库(非生产的 xiangrugu 库, r72/r72b 不在其中); 已建 postgis 3.6.4、
  空 schema r72c、角色 xiangrugu_loader(属性与生产逐位相同)
步骤 1/5  目标核验
  OK  database=xiangrugu_drill schema=r72c role=postgres schema_owner=postgres
  当前 r72c 表数 = 0
步骤 2/5  工件摘要核验
  OK  contract  5057b0dabf58e2f2
  OK  artifacts f91da7a9f982ee5a
  OK  baseline  836144a64e1f3bd6
  OK  whitelist c35b457cfbfa7bed
  OK  72 份 payload 摘要与行数全部相符
步骤 3/5  冲突查询（全库所有 schema、所有 relkind，建表之前）
  OK  72 个目标名在全库 pg_class 中 0 命中
步骤 4/5  单事务装载（COMMIT 前含全量校验）
  发送前自检: 脚本文本 165604 字节，
              DROP/TRUNCATE/DELETE/CASCADE/IF EXISTS 出现 0 次
  psql rc=0
步骤 5/5  提交后审计（事务已 COMMIT，以下为事后核对，不是提交前校验）
  受保护表 rzh_1251... 存在=0
  受保护表 rzh_utf8... 存在=0
  受保护表 9784b044... 存在=0
  r72c 表数 0 → 72（新增 72）
  目标表已建 = 72 / 72
====================================================================
DIAGNOSTIC_ONLY COMMITTED
```

**退出码 RC=0。**

**独立复核（不依赖入口自己的报告）：**
```
tables   = 72
rows     = 11,970
owners   = xiangrugu_loader        ← 角色切换真的生效了
nullgeom = 0
```

**受保护表那三行 `存在=0` 是预期结果，不是失败：演练库本来就没有那三张表。
这也是我改成「演练模式跳过 PROTECTED_ROWS 校验」的原因 ——
若照生产逻辑校验，会因为「演练库没有生产表」而失败，那个失败说明不了装载的好坏。**

### 反例 a：目标同名冲突 → 拒绝，冲突表原样

```
前置:  r72c 现有 tables=72  before_rows=11970
跑入口: 步骤 3/5  冲突查询 → REFUSED
RC=3
复核:  after_rows=11970   tables=72
       OK 冲突表行数未变 11970
```

**退出码 RC=3。冲突表 72 张 / 11,970 行原样未变。**

### 反例 b：中途故障 → 零残留

```
重置 r72c 为 0 张
注入: --inject-fail-at 05959c2b --limit 3（第 2 个对象 payload 截断为 1 行）

发送前自检: 脚本文本 7501 字节，危险关键字 0 次
ERROR:  ROWMISMATCH 05959c2b expected 374 got 1
CONTEXT:  PL/pgSQL function inline_code_block line 1 at RAISE
psql rc=3
回滚后 r72c 表数 = 0（装载前 0）
残留目标表 = 0
ROLLBACK_VERIFIED
```

**退出码 RC=4。**

**受保护基线（生产 chgis）在演练前后一致：**
```
rzh_1251   59   xiangrugu_loader
rzh_utf8   59   xiangrugu_loader
9784b044 3389   xiangrugu_loader
```

---

## 六、退出码表

```
场景                                  退出码
--dry-run 三关全过                        0
正例演练 COMMITTED                        0
--schema 传非 chgis（生产模式）           2
--container 传非 pg32b（生产模式）        2
目标核验 / 摘要不符 / 冲突存在            3
事务失败且已确认回滚干净                  4
事务失败且残留了表                        5
提交后目标表数量不足                      6
```

**实测：正例 0 / 反例 a 3 / 反例 b 4。**

---

## 七、生产库状态

### 本盒对 pg32b 的操作

**全部是只读查询，零写入：**
```
· 角色属性查询        pg_roles
· chgis ACL 查询      pg_namespace
· 角色成员关系        pg_auth_members
· chgis 表清单与行数  pg_class / query_to_xml
· pg_stat_user_tables
· pg_stat_activity
```

### chgis 现状

```
relkind  relname(末8)   owner             行数
r        rzh_1251       xiangrugu_loader   59
r        rzh_utf8       xiangrugu_loader   59
r       9784b044        xiangrugu_loader 3389
i       251_pkey        xiangrugu_loader    -
i       tf8_pkey        xiangrugu_loader    -
i       978_pkey        xiangrugu_loader    -
```

**3 张表，OID 490079 / 490088 / 490112，行数 59 / 59 / 3389。**

**上一盒误建的 2 张（OID 493224 / 493232）已由 lead 依茶香授权于 `2026-12-02 19:25`
删除，单事务 + `RESTRICT`，退出码 0。库内实体已不存在。**

**取证材料不受影响：**
```
_in/incident-20261202/gen.sql.bak    sha256 0b848adad4603150...
PROD-ENTRY-RUN.md §一                完整命令 / SQL / 连接目标 / 时间 / stdout / stderr / 退出码
                                     以及当时的 oid 493224/493232、owner=postgres、
                                     n_tup_ins=312/374
```

### 一节关于我差点写错的交付

**我在收口前做最后一次只读核对时，发现那 2 张表不在了，于是停下来上报，
没有猜测归因，也没有「补建」证据。**

**如果我没做那次核对，我会在交付里写「chgis 5 张（3 既有 + 2 误建，证据保留）」——
那是错的。lead 执行删除后没有同步给我，这不是我的问题，但交付文档写错是我的问题。**
**核对一次的成本是几秒钟；写错一份交付文档的代价是别人按错误前提做事。**

---

## 八、正式命令

```bash
NT=/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203

# ---- 只核验，不写 ----
python3 /tmp/prod_entry_72.py --dry-run

# ---- 演练（隔离实例，输出带 DIAGNOSTIC_ONLY）----
python3 /tmp/prod_entry_72.py --rehearse iso

# ---- 演练反例 a：先让目标非空，再跑 ----
python3 /tmp/prod_entry_72.py --rehearse iso          # 直接跑 → rc=3 拒绝

# ---- 演练反例 b：中途注入 ----
python3 /tmp/prod_entry_72.py --rehearse iso --inject-fail-at 05959c2b --limit 3

# ---- 正式生产装载（本盒未执行；需茶香授权 + Codex 放行）----
python3 /tmp/prod_entry_72.py
```

---

## 九、本盒的教训

**上一盒我犯的错是「我在验语法 ≠ 我在执行装载」，错在「写」。**

**这一盒我做的三件事对应着同一个纠正：**

```
① 把「检查入口源码」改成「检查即将发送的文本」
   —— 判据必须覆盖真正被执行的东西，不是我以为会被执行的东西

② 发现 chgis 证据消失时，停止 + 上报 + 不补建
   —— 没弄明白就停手先说，而不是先想办法恢复

③ 收口前做一次独立只读核对，而不是相信记忆里的状态
   —— 交付文档里的每一句现状，都该有过一次查询支撑
```

**第②条是这两次之间的差别：上次是发现了才说，这次是没弄明白就停手先说。**

---

## 十、缺项

**P2（可选）属主校验反例：未做。**

```
lead 建议：故意跳过 SET LOCAL ROLE，确认 OWNER 校验真的报 OWNER_MISMATCH 并回滚
状态：未做
理由：时间用在了「正例 + 两反例」上（P0 优先）
现有证据：正例里 72 张表属主实测为 xiangrugu_loader，
         说明 SET LOCAL ROLE 生效且 OWNER 校验的期望值是真的；
         但没有「OWNER 校验真的能失败」的反侧证据
```

**其余 P0/P1 全部完成。**