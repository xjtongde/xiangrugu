# 验证器的假失败：五个 bug 及其共同信号

本盒核验过程中，验证器自己先后五次把**正确的数据报成坏的**。
每一条都是在结果"看起来不合理"时往回查工具才发现的，没有一条是被"跑通"发现的。

这份文件存在的理由：下盒若重写 `verify.py`，最容易再犯的就是这五条。

---

## 共同信号（比五个具体 bug 更可复用）

**任意一个统计量出现下列形态时，先怀疑工具，再怀疑数据：**

```
· 全表同一个异常值        —— 顶点数恒为 0、部件数列表长度离谱地整齐
· 同一字段在 >50% 表上报差异 —— 一个真实的数据问题很少这样分布
· 某个量恰好等于 0        —— 尤其是"应当大于 0"的量
· 某个量恰好等于记录数    —— 尤其是"应当小于记录数"的量
· 一个数字在所有对象上完全相同，而对象之间的规模差异很大
```

**五次全部命中其中之一。**

---

## bug ①：ST_Dump 与 ST_DumpPoints 的 path 交叉

**写法：**
```sql
FROM t, ST_Dump(sg_geom) d, ST_DumpPoints(d.geom) p
GROUP BY sg_row
```

**现象：** 单部件记录被算成几百个部件，每个部件点数相同。

```
record 36  src=[45]  db=[45,45,45,... 共 100 项]
```

**原因：** `ST_DumpPoints` 作为独立表函数与 `d` 做笛卡尔积，`p.path` 而不是 `d.path`
决定分组点；聚合时 `d.path` 重复出现，点数被按错误的键重复统计。

**修法：** 嵌套子查询 —— 先 dump 部件，再在子查询里 dump 每个部件的点。

**信号类型：** 部件数列表长度离谱地整齐。

---

## bug ②：Point 几何套用部件比较

**现象：** 65 个 Point / MultiPoint 对象全部报 `parts` 差异。

```
{'record': 1, 'kind': 'parts', 'src': [0], 'db': []}
```

**原因：** `ST_Dump` 对裸 `POINT` 返回空 `path`，`ST_Dump` 的部件列表必然与源不符。
点对象没有"部件"这个概念，对它做部件比较本身就不成立。

**修法：** Point / MultiPoint 分支单独处理，只比坐标，不比部件。

**信号类型：** 同一字段在 65 个表上报同一个差异。

---

## bug ③：日期用字符串比较

**现象：** 20+ 张表在 `ent_date` 字段上报差异。

```
{'record': 1, 'field': 'ent_date', 'src': '20030310', 'db': '2003-03-10'}
```

**原因：** DBF 存日期为 `YYYYMMDD`，PostgreSQL `date` 列读出来是 `YYYY-MM-DD`。
同一个日历日，两种格式。

**修法：** `date` 类型比较时两边都去掉分隔符再比。

**信号类型：** 同一字段在多张表上报差异，且 src/db 只差分隔符。

---

## bug ④：geometry_columns.type 不区分 Z

**现象：** 475 张表里报出 2 张类型不符，其中 `bad62dd5` 是误报。

```
bad62dd5  want=geometry(MultiLineStringZ)  got=MULTILINESTRING   ← 假
e575b8df  want=geometry(MultiLineString)   got=LINESTRING        ← 真
```

**原因：** `geometry_columns.type` 只报基础类型，Z 体现在 `coord_dimension` 列。
`bad62dd5` 的 `coord_dimension=3`，typmod 是 `MultiLineStringZ`，完全正确。

**修法：** 用 `postgis_typmod_type(atttypmod)` 判列声明 —— typmod 才是列真正声明的东西。

```
MultiPolygon|2       402
Point|2               56
MultiPoint|2           9
MultiLineString|2      6
LineString|2           1    ← 全库只有这一张，是真的不符
MultiLineStringZ|3     1
──────────────────────────
                     475
```

**信号类型：** 误报与真实不符混在一起，需要用全库普查分辨。

---

## bug ⑤：ST_NumPoints 对 Polygon 静默返回 NULL

**这是五个里最危险的一个。**

**复现（真实输出）：**
```sql
SELECT ST_NumPoints(ST_GeomFromText('POLYGON((0 0,10 0,10 10,0 10,0 0))'));      -- NULL
SELECT ST_NPoints (ST_GeomFromText('POLYGON((0 0,10 0,10 10,0 10,0 0))'));      -- 5
SELECT ST_NumPoints(ST_GeomFromText('MULTIPOLYGON(((0 0,10 0,10 10,0 10,0 0)))')); -- NULL
SELECT ST_NPoints (ST_GeomFromText('MULTIPOLYGON(((0 0,10 0,10 10,0 10,0 0)))')); -- 5
SELECT ST_NumPoints(ST_GeomFromText('LINESTRING(0 0,10 0,10 10)'));              -- 3
SELECT ST_NPoints (ST_GeomFromText('LINESTRING(0 0,10 0,10 10)'));              -- 3
```

```
ST_NumPoints(POLYGON)=NULL
ST_NPoints(POLYGON)=5
ST_NumPoints(MULTIPOLYGON)=NULL
ST_NPoints(MULTIPOLYGON)=5
ST_NumPoints(LINESTRING)=3
ST_NPoints(LINESTRING)=3
```

**原因：** `ST_NumPoints` 只接受 `LineString`，对其他几何**静默返回 NULL，不报错**。
`string_agg` 跳过 NULL，聚合结果为空字符串，解析成 0。

**影响：** 343 个 Polygon 全部误报 `vertex_total`，库里顶点数被读成 0。

**原始输出片段：**
```
f___5c598532 rec=1 attr=1 geom=1 parts=1 verts=0 diffs=1 ok=False rc=1
     {'record': 1, 'kind': 'vertex_total', 'src': 5086, 'db': 0}
f___00a0ccea rec=1 ... parts=48  verts=0 diffs=1 ok=False
     {'record': 1, 'kind': 'vertex_total', 'src': 10800, 'db': 0}
f___9b7fb5e2 rec=1 ... parts=273 verts=0 diffs=1 ok=False
     {'record': 1, 'kind': 'vertex_total', 'src': 11401, 'db': 0}
```

**修法：** `ST_NumPoints` → `ST_NPoints`（接受任意几何）。

修复后同一对象：
```json
{"table":"...5c598532","records_live":1,"differences":[],
 "attr_rows_checked":1,"geom_rows_checked":1,
 "vertices_checked":5086,"parts_checked":1,"fields_compared":36,"ok":true}
```

**为什么它最危险：**

```
① 静默返回 NULL，不报错 —— 前四个至少数值离谱或抛错
② 在 452 个 Polygon 对象上错、在 205 个 LineString/Point 对象上对
   → 先跑哪类决定了它会不会被发现
③ 后果方向最坏：报"全部损坏"
   → 会触发重装全部 Polygon（数小时），而数据其实是对的
④ 失败信号被"稀释"
   → 部分对象通过会变成误判的掩护：
     先做"整体健康检查"会看到 205 个全过，从而认为验证器是好的
```

**一般教训：**
> 一个验证器如果对不同对象类型产出不同质量的判断，
> 那么"部分对象通过"会变成误判的掩护。

---

## 双向自检：证明验证器既不漏报也不误报

**只证明"能抓错"是不够的** —— 一个把所有数据都报成错的验证器也能通过这个测试。
**只证明"不误报"也不够** —— 一个什么都不检查的验证器也能通过这个测试。

**本盒做的双向自检：**

```
坐标偏移 1e-9  → 5 条记录全部报 xy 差异     ✅ 能抓
属性值篡改     → 报 value 差异              ✅ 能抓
不做任何篡改   → 0 差异                     ✅ 不误报
```

**具体：**
```python
# 把源坐标记录 1 的 X 加 1e-9，看验证器是否报差异
def bad(b):
    for rec in orig(b):
        rec['xs'] = list(rec['xs']); rec['xs'][0] = rec['xs'][0] + 1e-9
        yield rec
shpdb.iter_records = bad

# 输出：坐标偏移 1e-9 后 diffs: 5（记录 1..5 全部报 xy）
# 属性篡改后 diffs: 1  {'record':1,'field':'orig_id','src':'1X','db':'1'}
# 不篡改时 diffs: 0
```

---

## 本盒发现的五个 bug 里，没有一个是被"跑通"发现的

```
① record 36  src=[45]  db=[45×100]      —— 数值明显不对
② 65 个表同时报同一个差异                —— 分布不合理
③ 同一字段 20% 表报差异，且只差分隔符     —— 太规律
④ 2 张不符 vs 全库普查对不上              —— 需要交叉验证
⑤ 顶点数归零                             —— 应当大于 0 的量等于 0
```

**五个都符合"共同信号"里的某一条。**
**判据是可执行的：不要相信一个数字，直到它和另一条独立途径算出来的对得上。**
