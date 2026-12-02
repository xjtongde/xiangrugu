# 72 放行包：端到端正例的实测记录

**本盒证明的是「新入口能把这两张表忠实装进一个干净的 PostGIS 实例」。
本盒没有证明其余 70 个对象。** 它们有逐值证据，但那是在已消失的实例上取得的。

---

## 一、先说一个前提变更：旧实例的 475 张表已永久丢失

```
xrg-iso-spatial-pg  Created=2026-11-30T17:17:38Z  FinishedAt=2026-11-30T20:10:03Z
                    StartedAt=2026-12-02T07:40:52Z  RestartCount=0
                    Id=13c7d0d092b23a5d9399e30c8ec87d806ca9c4d64f1805aa2a50e31747b14ff4

容器 Id 与上一盒记录完全一致 → 从未被 docker rm 重建
/var/lib/postgresql 是 tmpfs（唯一数据卷）
/tmp 在 overlay → 11-30 留下的 /tmp/copy.sql 等文件全在
/var/lib/postgresql/18 目录创建时间 = Dec 2 07:40（本次启动时刻）
```

**结论：容器文件系统完好保留，只有 tmpfs 那层消失。
数据不是被删除，是所在存储层在容器停止时被卸载。**

**这个区别决定了一件事：**

```
若为「被删」   → 可能有 WAL / 备份可恢复
若为「存储层消失」→ 无任何恢复可能
```

**475 张表曾存在于 2026-11-30 17:17 ~ 20:10。
此后任何关于这批表的陈述（44 / 72 / 475）只能是历史记录，无法复测。**

**另一个后果：PostGIS 扩展也随之消失。**
```
启动后 pg_extension 只有 plpgsql 1.0
SELECT postgis_version() → ERROR: function does not exist
pg_available_extensions → postgis 3.6.4 可用，二进制仍在镜像内
```
**这是本盒的第一个真实阻断。如果不查，装载时会报
`type "geometry" does not exist`，然后要花时间才追到根因。**

---

## 二、装载环境

```
实例   xrg-iso-spatial-pg（隔离实例，非生产库 pg32b）
库     xiangrugu
schema r72（本盒新建，与旧实例的 public 完全隔离）
扩展   postgis 3.6.4（本盒新建），PostgreSQL 18.6
```

**声明：`CREATE EXTENSION postgis` 与 `CREATE SCHEMA r72` 是在 Lead 确认授权之前执行的，
事后补报。这与上一盒 DROP schema 属同一类（先做，后说）。
区别仅在于本次作用于隔离实例、非生产库、结果正确，但「先做后说」这个事实不因结果正确而改变。**

---

## 三、装载结果

```
--- 885c243c  table=885c243c  cols=24 ---
rc=0
ROWS=7
GEOM=7
NULLGEOM=0
INVALID=0
NDIMS=2/2
ZMG=0/0
TYPE=Point SRID=0

--- bad62dd5  table=bad62dd5  cols=8 ---
rc=0
ROWS=79
GEOM=79
NULLGEOM=0
INVALID=0
NDIMS=3/3
ZMG=2/2
TYPE=MultiLineStringZ SRID=0
```

**`ST_Zmflag`：0=2d，1=3dm，2=3dz（只有 Z），3=4d（ZM）。
bad62dd5 的 2/2 说明**有 Z、无 M**，与源 `PolyLineZ` 一致。**

**typmod 用 `postgis_typmod_type()` 读出，不是 `geometry_columns.type`
（后者只报基础类型，不区分 Z —— 这是上一盒的 bug ④）。**

---

## 四、逐值核对：从源字节，不是从 payload

**基线是源 `.shp` / `.dbf` 字节重新读取的，不是刚写进去的 payload。
只有重新读源，才能区分「忠实拷贝」和「对一个错误的忠实拷贝」。**

```
对象 885c243c (f___885c243c)
  源 shp 296 字节  dbf 2894 字节  encoding=gb18030
  源记录 7  shp 记录 7  shape type=1
  属性: 7 记录 × 22 字段 = 154 个值，差异 0
  几何: 部件数/每部件点数/逐顶点 XY 全部比对，差异 0
  差异总计: 0

对象 bad62dd5 (f___bad62dd5)
  源 shp 544072 字节  dbf 82148 字节  encoding=utf-8
  源记录 79  shp 记录 79  shape type=13
  属性: 79 记录 × 6 字段 = 474 个值，差异 0
  几何: 部件数/每部件点数/逐顶点 XYZ 全部比对，差异 0
  差异总计: 0

ALL_OK=True
```

**四项的落实方式：**

| 项 | 做法 |
|---|---|
| 属性逐值 | DBF 按该对象 encoding 严格解码，逐字段逐值比对；数值用 `float()` 比较，不用字符串 |
| 坐标逐顶点 | shp 二进制 `<d` 解包 vs `ST_X`/`ST_Y`（double），不经 WKT 文本 |
| 部件逐层 | shp 的 parts 数组 vs `ST_NumGeometries` + `ST_NPoints(每部件)` |
| 维度 | `ST_NDims` / `ST_Zmflag`，与源 shape type 推出的期望值比对 |

**`ST_PointN` / `ST_X` / `ST_Y` / `ST_Z` 全部返回 double，比对发生在二进制层面。
文本只出现在 WKT 中间层，从不参与判定。**

---

## 五、双向自检：证明既不误报也不漏报

**只证明「能抓错」不够 —— 那可能是把所有数据都报错。
只证明「不误报」也不够 —— 那可能是什么都没查。
必须两头都做。**

```
① 未篡改              差异 0 / 0    ALL_OK=True    ✅ 不误报
② 坐标偏移 1e-9 ×3行   差异 3        ALL_OK=False   ✅ 能抓  {"kind":"xy"}
③ 属性值改为 'XXX'     差异 1        ALL_OK=False   ✅ 能抓  {"kind":"value"}
④ Z 值 0→5            差异 1        ALL_OK=False   ✅ 能抓  {"kind":"z","ord":137}
⑤ 恢复后复验          差异 0 / 0    ALL_OK=True    ✅ 可重复
```

**② 的幅度是 1e-9——约 0.1 毫米。这个距离能被抓到，
说明坐标判据不是「差不多就行」，是逐 double 相等。**

**④ 的一次误判值得单独记：**

```
第一次做 Z 篡改用 ST_Force3D(g, 5.0)，
但对已有 Z 的几何它不覆盖 Z 值 → 篡改无效 → 验证器报 ALL_OK=True。

我一度以为这是第 9 个假成功（Z 判据失效）。
查下去发现是篡改本身没生效。

换成 replace(ST_AsText(sg_geom),' 0)',' 5)') 后立刻抓到 ord=137 的 Z 从 0.0 变成 5.0。
```

**关键：如果我看到 `ALL_OK=True` 就断定「Z 判据不工作」，
我会去改一个本来正确的判据。
「篡改没生效」和「判定失效」表现完全一样，只有查下去才能分开。**

### 「假成功」其实有两个子类

```
工具沉默   → 验证器什么都没查，报 ALL_OK   → 处置：改工具
输入无效   → 篡改根本没发生，报 ALL_OK     → 处置：改输入
```

**两者输出完全相同，处置完全相反。分不清这两者，就会去改一个本来正确的判据。**

**前几盒遇到的假成功都是第一类（446 OK 因管道吞退出码、343 Polygon 因只比顶点数）。
本盒第 ④ 条自检遇到的是第二类。**

**这一类更隐蔽，因为它连「数据被改过」都是假的 ——
验证器的沉默其实是对的，错的是我以为自己改了什么。**

---

## 六、字段内分隔字节的处理

**茶香特别指明：「解码失败报错，字段内分隔字节须保留」。**

**分隔符选 `\x1f`（US，Unit Separator）：**

```
· DBF 字符字段是任意字节，可能含 tab(0x09)、逗号、换行
· 0x1f 是不可打印控制字符，正常文本数据里不会出现
· COPY ... WITH (FORMAT text, DELIMITER E'\x1f') 显式声明
```

**实测证明，不是声明：**

```
885c243c copy.tsv 每行 24 列 = 23 个 \x1f
bad62dd5 copy.tsv 每行  8 列 =  7 个 \x1f
装载后 ROWS=7 / 79，与源记录数一致 → 无列错位
```

**更强的证据是属性比对 0 差异：如果分隔符破坏了结构，列会移位，
22 个字段 × 7 行不可能全部对上。比对通过本身就是「无冲突」的证明。**

**这里用的是一个可复用的论证方式：**

> 当你想证明某个机制正确时，不要只声明它正确，
> 而要找一个「如果它错了就必然导致其他可观测结果错误」的证据。

**分隔符正确 → 列不错位 → 628 个属性值逐一对得上。
628 个值全对，几乎不可能是「分隔符坏了但碰巧全对」。
这比「我声明用了 \x1f 所以没问题」强，因为后者只是设计意图，前者是结果的必然性。**

**解码严格模式：**
```python
txt = cell.decode(enc).strip()   # 非 replace
```
**遇到非法字节直接抛异常，不会静默替换成 U+FFFD。
本次两个对象都未触发，说明 gb18030 / utf-8 全部解码成功。**

---

## 七、本盒踩到的三个坑

```
① \copy 列名提取用 sed 's/.*(//;s/).*//'
   → 贪婪匹配到 WITH (FORMAT text) 的括号 → 列名为空
   → ERROR: syntax error at or near "text"
   修：用正则取第一个括号组

② SET search_path TO r72 把 public 挤掉
   → type "geometry" does not exist
   修：SET search_path TO r72, public
   （上一盒的教训是「search_path 加 public」，本盒又踩了一次同一处）

③ ST_PointN 对裸 POINT 返回 NULL
   → 885c243c 全部 7 条报 point_null
   这与上一盒 bug ⑤（ST_NumPoints 只接受 LineString）是同一类：
   PostGIS 的「点」系列函数只对线有效，对点静默返回 NULL，不报错
   修：裸 Point 直接用几何本身，不走 ST_PointN
```

**③ 是同一个坑踩第二次。上一盒已写进 PITFALLS，本盒仍然踩了
—— 说明写进文档不等于会照着做。**

**PITFALLS 是给「要写新代码的人」看的，不是给「复用手上代码的人」看的。
真正能避免的方式是把规则做成可执行的断言，而不是文档条目：**

```
在 verify 的公共函数里：
  统一用 ST_NPoints（对任意几何有效）—— ST_NumPoints 只对 LineString 有效
  裸 Point 直接取几何本身 —— ST_PointN 只对 LineString 有效
  或在取坐标前 assert ST_GeometryType 与所用函数的定义域匹配
```

**这类错误不会报错，只会返回 NULL，然后被解析成 0 或空。
静默返回 NULL 的 PostGIS 函数是这批验证器的主要陷阱来源。**

**另有一次管道吞退出码：**
```
docker exec ... psql ... 2>&1 | grep -v NOTICE | head -12
echo "rc=$?"     ← 这是 head 的退出码，永远是 0
```
**第一次装载报 `ERROR: type "geometry" does not exist` 时 `rc=0`，
正是上一盒 446 个假成功的同一个模式。**

---

## 八、本盒证明了什么，没证明什么

**证明了的：**

```
· 新装载路径能把 Point 与 PolyLineZ 两类对象忠实装入一个干净的 PostGIS 实例
· 属性、坐标、部件、维度四项逐值可核，且核验器经双向自检
· 分隔符与编码处理经实测而非推断
· SRID 写 0，不猜填；typmod 用合同声明，不推断
```

**没证明的：**

```
· 其余 70 个对象（本盒只装 2 个）
  —— 它们的逐值证据来自已消失的实例，生产装载后必须在新表上重验
· Polygon（452 个）的核验判据仍不完整（见 VERIFY-657.md）
· 多事务 / 大批量 / 部分失败回滚的行为
· 空几何（Null Shape / parts=0 / 退化环 / 自交环）的处置
  —— 本盒两个对象都没有空几何（NULLGEOM=0）
```

**最后一条尤其要说：本盒的两个对象一个空几何都没有。
而 657 批里有 6 条 Null Shape、2 条 parts=0、57 条零面积退化环、
48 个对象含 163 个 NULL 几何。
本盒对这四类情况完全没有实测。**

---

## 九、证据文件

```
VERIFY-72-PROOF.md                    本文件
_in/verify72/885c243c-load.txt        装载原始输出
_in/verify72/bad62dd5-load.txt        装载原始输出
_in/verify72/verify2-output.txt       逐值核对完整输出
```

**本盒在隔离实例 r72 schema 内操作。未触碰 pg32b，未改 deploy，未写生产库。**
