# 72 对象放行包准备

**本盒不写生产库。** 全部动作为只读查询与文件生成。
基线 `17ed9eee50d4f7f6b9c6f58ec5d20cb3a4de3e5f`。

---

## 首要结论

**本盒交付的是「放行包的准备工作」，不是「可以放行的包」。**

**72 个对象可以放行，但装载路径是新建的，不是变更的。**

两个正式入口（27 表 / 114 表）**都不包含任何几何处理**：
`geometry` / `ST_BuildArea` / `ST_GeomFromText` / `srid` / `sg_geom` / `prj`
在每个文件里出现次数均为 **0**。

所以茶香说的「若装载入口发生变更，只验证变更路径，复用现有逐值证据」
在本批不适用 —— 没有可变更的几何路径，只有需要新建的几何路径。
**72 个对象的装载路径需要全量验证，不能按「复用」处理。**

### 关于隔离实例的一个前提，必须先说

```
xrg-iso-spatial-pg    Exited (0)   35 hours ago
docker exec → container ... is not running
```

**本盒所有涉及该实例的陈述（72 个对象的 PASS_CATALOG 状态、475 张旧表的存在性）
均来自 `_in/classify.json` 这一份快照，时间戳 2026-12-01 02:48:07。
本盒没有、也无法连上该实例复测。**

**任何需要该实例现状的判断，必须重新启动实例后复核。
不得把快照当作实测。**

---

## 一、白名单

`_in/release-72-whitelist.json`

```
count         : 72
records       : 11,970
geom types    : geometry(Point) 56 / MultiPoint 9 / MultiLineString 6 / MultiLineStringZ 1
srid          : [0]
name lengths  : [63]
has e575b8df  : False
```

**生成方式：从证据文件派生，不是手写。**

```
来源：_in/verify-raw-73.txt:1-7  +  _in/verify-raw-points.txt:1-65
校验：每行必须 ok=true 且 differences=[]，否则 SystemExit
去重：同一表出现两次即 SystemExit（会改变记录总数）
对照：合同 records 与证据 records 逐条比对，不一致即 SystemExit
```

**编码字段保留合同的判定结论，不写解码器名：**

```
contract.encoding = ASCII_ONLY    ← 合同原值，「该对象全部字节为 ASCII」的判定结论
decoder_used      = ascii         ← verify.py 实际使用的解码器
```

两者含义不同，放行包里都记。写成 `ascii` 会让下一个人以为那是合同里的真实编码名。

---

## 二、放行包合同

`_in/release-72-contract.json`

```
sha256  : 5057b0dabf58e2f2f65cfd1f8853f38d374ec5468befbf0241b3e7b866000586
bytes   : 245,221
cut_count   : 72
cut_records : 11,970
```

**裁剪可验证性：** 从 `contract-657.json` 按引用裁剪，未手工重写任何字段；
裁剪后对每条与原件做 JSON 全字段逐字节比对 → **0 differences over 72 objects**。

---

## 三、生产只读冲突检查

**实例 `pg32b` / 数据库 `xiangrugu`。全部 SELECT，未写任何东西。**

**注意：这一节查的是生产库，不是隔离实例。**
**隔离实例已停 35 小时，本节的 397 relations / 243 tables 等数字与它无关。**

```
schemas: cbdb / chgis / harv / public

catalog 基线（装载后对比用）:
  relations(any kind)=397  tables=243  views=67  matviews=0  sequences=0

各 schema 表数（装载前基线）:
  cbdb   78
  chgis   3
  harv  156      ← 目标 schema，装载后应为 228
  public  2
  ────────────
        239
```

**72 个目标名冲突检查：**

```
pg_class 全库范围、不限 schema、不限 relkind:
  72 target names already present : 0
  relations that are a prefix of a target name : 0
  names with more than one existing object     : 0
```

**结论：72 个目标名在生产库完全空闲。**

**这个结论只说明「生产库现在没有同名对象」，不说明「隔离实例里的那 72 张表还在」。
后者无法核实（实例已停）。**

**已存在的 `harv` 156 张表命名风格与本批不同**（如
`chgis_tmpl_28apr_xls_e255f902_fa4c1c4d`，46 字符），不存在与 63 字符名的冲突。

---

## 四、源 CRS 声明

```
prj_sha256 分组: 6 组，无 UNRESOLVED

621c031446c37312…   31 个   4,662 记录   Point 29 / MultiLineString 2
6a189a7542f5fd9c…   26 个   4,380 记录   MultiPoint 9 / Point 15 / MultiLineString 2
98aaf3d1c0ecadf1…   11 个   2,560 记录   Point 10 / MultiLineStringZ 1
ce820bf291c63f45…    2 个      42 记录   MultiLineString 2
0e729c79c00ff470…    1 个     114 记录   Point 1
d58575d0be2c284d…    1 个     212 记录   Point 1
────────────────────────────────────────────
                    72 个  11,970 记录
```

**SRID：全部 72 个对象 `srid = 0`（未裁定），取值集合 `[0]`。
未按 `.prj` 推断任何 authority code —— 投影文本不足以确定 EPSG 代码，
猜一个等于往库里写一个没有证据支持的值。**

---

## 五、入口判断：不是变更，是从未覆盖

### 证据

```
27 表入口   .b-batch-tabular-45-20261201/prod_entry_tabular_27.py
            483 行, 22,932 B
            sha256 dc50d9db29614c5ef672fc14bb315ad509ab93cde25b5f1f626821350ea4eb1c

114 表入口  .b-batch-tabular-116-20261130/prod_entry_tabular_116.py
            455 行, 21,093 B
            sha256 610816789f0d92a9205b0da642b8c241bb7a5872340dfc52b7ca032b73dc7f97

结构相似度 0.8351（同一模板的两次实例化）
```

### 几何关键词出现次数

```
         geometry  ST_BuildArea  ST_GeomFromText  srid  sg_geom  ST_AsBinary  prj
27 表       0          0              0            0      0          0        0
114 表      0          0              0            0      0          0        0
```

**两个入口做的是 `CREATE TABLE` + `COPY` 纯文本列。与几何无关。**

### 两者的差异只是常量

```
         EXPECTED_TABLES  EXPECTED_ROWS  BASELINE(harv)  BASELINE_ROWS(harv)
27 表          27           103,998          129              383,019
114 表        114           257,654           15              125,365
```

**主干逻辑（九道门禁、单事务、ROLLBACK、COMMIT 前校验 owner）完全一致。**

### 27 入口有两个 114 入口已移除的参数

```
仅 27 有: --baseline-tables / --baseline-rows
仅 114 有: 无
```

**这两个参数供测试实例改写基线，且使用时会记录 `overridden: true`。
茶香要求「不许有 --baseline-* 覆盖参数的默认值歧义」——
114 入口已经把这两个参数删掉了，这正是入口演进的方向。**

**72 版入口应当以 114 入口为基准（已无覆盖参数），不应当从 27 入口派生。**

### 结论

```
这不是「入口变更」，是「入口从未覆盖几何对象」。
72 个对象的装载路径是新建的。

→ 茶香「只验证变更路径」在本批不适用
→ 72 个对象的装载路径需要全量验证
→ 现有 72 个对象的逐值证据（verify-raw-*.txt）继续有效，
   因为它验的是「源 → 正确几何」这个结果，与装载入口无关
```

**这是本盒最重要的一条判断。如果按「入口未变更、直接复用」处理，
交付里会写「复用已验证路径」，而那条路径根本不处理几何。**

### 逐值证据为什么不能转移到生产

**茶香的要求是「若装载入口发生变更，只验证变更路径，复用现有逐值证据」。
这个要求在两条上都不成立。**

```
现有 verify-raw 的生成路径:
  源 .shp/.dbf 字节 → load.py 生成 payload → 隔离实例装载
  →  verify.py 重新读源字节，与隔离实例里的表逐值比对 → 0 差异

生产装载路径:
  源 .shp/.dbf 字节 → 新入口生成 payload → 生产装载
  →  ??? 无人验证
```

**关键点：`verify.py` 的基线始终是「重新读取源字节」，
不是「上一次生成的 payload」。** 这意味着一件事好、一件事坏：

```
好: 只要对新装的表再跑一次 verify.py，证据就是独立有效的，与装载路径无关
坏: 现有 verify-raw 验的是隔离实例里的物理行，生产表是另外的行
    复用它等于用 A 的证据去证明 B
```

**所以正确答案不是「如何保证生产表和隔离表是同一份数据」，而是：**

> 生产装载后必须对生产表重跑 `verify.py`。
> 「复用现有逐值证据」在本批不是省步骤的手段，它不成立。

**这也是「入口从未覆盖几何」的第二个后果：
不只是装载代码要新写，验证也必须在新表上重跑。**

---

## 六、工件摘要：给不出，原因是缺件

**72 个对象需要 72 个独立 payload。现有 2 个，缺 70 个。**

```
work/run/06bdb077/copy.tsv    存在
work/run/467d9024/copy.tsv    存在
其余 70 个                      不存在
```

**且这 2 个是隔离实例装载过程的中间产物，不是为本批准备的独立工件。**

**所以：**

```
payload sha256 : 无法给出（70/72 不存在）
```

**这一条必须写进放行包，不能留空让下一个人以为已备齐。**

**补齐需要的动作（本盒未做）：**
```
对 72 个对象各运行一次 load.py，生成 72 份独立 payload
（位于各自独立目录，互不覆盖 —— 上一盒修复③）
然后逐一计算 sha256 写入合同
```

**生成后又必须重新验证 payload 与当初核验通过的是同一份 —— 这正是茶香要求的
「证明装载用的 payload 与当初核验通过的是同一份」。**
**这道证明在 payload 生成之前无法给出。**

---

## 七、正式命令（不执行）

**因入口是新建而非变更，这里给的是「应当在新建入口上执行的命令形态」，
以及它依赖的九道门禁。命令中的脚本名对应一个尚不存在的文件，本盒未创建它。**

```
prod_entry_spatial_72.py \
  --artifacts /opt/mydocker/xiangrugu/prod-artefacts/spatial-72-20261204 \
  --contract  release-72-contract.json \
  --connect-user postgres \
  --set-role xiangrugu_loader \
  --expect-superuser true \
  --port 5433 \
  --db xiangrugu \
  --target-schema harv \
  --expected-contract-sha 5057b0dabf58e2f2f65cfd1f8853f38d374ec5468befbf0241b3e7b866000586 \
  --expected-tables 72 \
  --expected-rows 11970 \
  --dry-run
```

**去掉 `--dry-run` 即为正式执行。参数全部要求显式声明，不接受默认值兜底。**

**九道门禁（沿用 114 入口，全部在 `BEGIN` 之前，任一失败即非零退出、零写入）：**

```
1  目标实例：5433 端口确属 pg32b 容器
2  身份：session_user == --connect-user；superuser 实际值 == --expect-superuser
3  工件：合同 sha256 == --expected-contract-sha；每份 payload sha256 与合同一致
4  目标名：72 个名字在 pg_class 全库均不存在（不 DROP、不覆盖）
5  基线未动：cbdb 78 / harv 156 / chgis 3 / public 2；harv 行数与基线一致
6  禁用对象：nima_feat_desig 不在批次内
7  角色：current_user == xiangrugu_loader 且 session_user == postgres
8  权限：current_user 对 harv 有 CREATE
9  所有者：每张新建表的 owner 是 xiangrugu_loader（COMMIT 前检查）
```

**写阶段：**

```
SET ROLE xiangrugu_loader      ← 在 BEGIN 之前，全程不 RESET ROLE
BEGIN
  SET LOCAL lock_timeout = 5000
  SET LOCAL statement_timeout = 120000
  对 72 个对象逐个:
    CREATE TABLE harv."<63字符合同名>" (几何列 geometry(<合同类型>, 0), 属性列…)
    COPY 属性 payload
    UPDATE SET sg_geom = ST_BuildArea(ST_GeomFromText(sg_wkt))
  逐表校验:
    count(*) == 合同 records
    count(sg_geom) == records - 该对象应有空几何数
    ST_IsValid 全部 true
    postgis_typmod_type(sg_geom 列) == 合同 target_geom_type
    pg_get_userbyid(relowner) == xiangrugu_loader
  合计行数 == 11,970
COMMIT
```

**任一步失败 → `ROLLBACK`，退出非零，不留半装载。**

**全部 psql 调用带 `-v ON_ERROR_STOP=1`，无 `| tail`，无管道。**

**几何相关部分是相对现有入口新增的，也就是「变更路径」。**
**需要验证的正是这一段：**
```
· ST_BuildArea 的输入构造与现有 load.py 一致
· 空几何（Null Shape / parts=0 / 退化环 / 自交环）逐条落 NULL，不落错误几何
· typmod 用合同类型，不用推断
· SRID 写 0，不写推断值
```

**这一段无法靠「复用现有逐值证据」覆盖，因为现有证据验的是隔离实例的结果，
不是这段新代码。**

---

## 八、待办：放行前的三件事

```
1. 生成 72 份独立 payload，计算 sha256 写入合同
   → 之后才能给出工件摘要
   → 之后才能证明「装载用的 payload 与当初核验通过的是同一份」

2. 新建 prod_entry_spatial_72.py
   → 以 114 入口为基准（已无 --baseline-* 覆盖参数）
   → 几何部分为新增，需单独验证
   → 属性与几何的逐值判据复用本盒 verify.py

3. 72 个对象中 452 个 Polygon 不在本批 —— 本批只有 72 个点/线对象。
   Polygon 452 个仍无可信核验结果（见 VERIFY-657.md），不得进入放行包。
```

---

## 九、证据文件

```
RELEASE-72.md                      本文件
_in/release-72-whitelist.json      72 个对象白名单（含 verify 证据行号）
_in/release-72-contract.json       裁剪合同，sha256 5057b0da…
_in/prodcheck-summary.json         生产冲突检查结论
```

**本盒全部为只读查询与文件生成。未在 pg32b 上执行任何 CREATE / COPY / ALTER，
未改 xrg-iso-spatial-pg 里的 475 张旧表，未更新 deploy。**
