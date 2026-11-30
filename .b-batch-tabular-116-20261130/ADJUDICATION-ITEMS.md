# 待裁条目（2 项）

- 基线 `ba04f6fdd0275bedd2abaf0d7ccdb12c9fb9c17c`
- 本盒三项裁定已收：裁定 1（2 对象暂缓）、裁定 2（NIMA R6 报裁）、裁定 3（114 为最终装载集）
- **两项均不阻断 116 批。** 116 批的 114 张按裁定 3 推进。

---

# 待裁项 1：`v3_ts_cnty_pts_utf` / `v4_time_cnty_pts_utf` 各 2 行源损坏

## 1.1 事实

| 对象 | 源链 | bytes | sha256 | 物理行 | 权威列 | 异常行 |
|---|---|---|---|---|---|---|
| `v3_ts_cnty_pts_utf_txt_a829f952_7b3cf198` | `harvard-full/doi_10_7910/DVN/HIMIVE/V3_Data_Archive.zip!shapefiles/v3_time_cnty_pts_utf.ZIP/v3_ts_cnty_pts_utf.txt` | 616,621 | `e7b3ad6b304ef2d17dc4de8164c5e3011e20e1a2a450babe1b715fbadf090aac` | 2,814 | 24 | **580, 581** |
| `v4_time_cnty_pts_utf_txt_u5f_75a6_f52848b7` | `harvard-full/doi_10_7910/DVN/PDGOZ0/V4_Data_Archive.zip!shapefiles/v4_time_cnty_pts_utf.zip/v4_time_cnty_pts_utf.txt` | 926,638 | `0bbca55fd2359ce3779e87a56e1369a09245796ced4c5d3f93ebea82f2402a70` | 4,893 | 25 | **1319, 1320** |

```
行宽分布
  v3_ts_cnty_pts_utf : {23: 2, 24: 2810}
  v4_time_cnty_pts_utf: {26: 3, 25: 4889}
```

## 1.2 根因（已双向独立复现）

**源字段值内含 U+FFFD 替换字符，其后紧跟未加引号的逗号，导致该行多切一列。**

`v3_ts_cnty_pts_utf` 第 580 行字节上下文：

```
...(前略)县驻地城关镇东北9公里土地乡南武\xef\xbf\xbd,"Xian","县","6",-202,"",13,...
                                        ^^^^^^^^^^ U+FFFD，紧跟 " 与 ,
```

`v4_time_cnty_pts_utf` 第 1319 行：

```
...(前略)县驻地城关镇东北9公里土地乡南武\xef\xbf\xbd,Xian,县,6,-202, ,13, ,41827,...
```

### 决定性判据

```
strict utf-8 decode = OK      ← 两个文件都能严格解码
U+FFFD = EF BF BD            ← 合法 UTF-8 字符，不是解码失败产生的
```

**所以这不是编码错误，是源作者在字段值里留了一个替换字符 + 裸逗号。**
「能解码 ≠ 数据正确」——与「能解码 ≠ 是那个编码」是同一类陷阱的两面。

### 同一批样本在两个文件里都坏

| 文件 | 异常行 | 异常行内容前段 | U+FFFD 后字节 |
|---|---|---|---|
| `v3_ts_cnty_pts_utf` | 580 | `Linwu Xian / 临武县 / 臨武縣` | `,\"Xian\",` |
| `v3_ts_cnty_pts_utf` | 581 | `Dawu Xian / 大武县 / 大武縣` | `,\"Xian\",` |
| `v4_time_cnty_pts_utf` | 1319 | 同上（临武县） | `,Xian,` |
| `v4_time_cnty_pts_utf` | 1320 | 同上（大武县） | `,Xian,` |

**两道记录的字段值互相复制**（580/581 的字段 5 内容完全相同），说明源数据在生成时就带了同一个损坏。

## 1.3 候选处置

| 方案 | 做法 | 优点 | 风险 |
|---|---|---|---|
| **(a)** 排除这 4 行，装载其余 | 每表跳过 2 行，其余 2,810 / 4,889 行正常装载 | 不篡改源、不丢表 | 每表少 2 行，需记 `AUTHORITY_DIFF(ruling)` |
| **(b)** 整表暂缓 | 两表都不装 | 零风险 | 两张 38,600 行级的表拿不到 |
| **(c)** 按 24/25 列硬对齐并标注 | 把 U+FFFD 后的字段合并回前一字段 | 行数完整 | **需人工决定合并边界 = 篡改源** |

**lead 倾向 (a)**，本盒同意 (a) 是不篡改源、不丢表的最优解，但**须由茶香/Codex 裁定**。

## 1.4 本批处置

**按裁定 1，两个对象整体排除，未装载任何行。** 114 张合计 257,654 行不含这两个对象。

## 1.5 需要裁定的具体问题

1. 采用 (a)/(b)/(c) 哪一个？
2. 若采用 (a)：`AUTHORITY_DIFF(ruling)` 的表述是否写为
   「权威记录 2,812 行，装载 2,810 行，2 行因源内 U+FFFD+裸逗号无法确定字段边界而排除」？
3. 若采用 (a)：这 4 行是否需要单独落盘留证（本盒已有 `logs/ragged-evidence.json`）？

---

# 待裁项 2：NIMA `nima_feat_desig` 的 R6 语义裁定

## 2.1 事实

```
表        nima_feat_desig_txt_b283b7f1_16d6ab6c
源链      harvard-full/doi_10_7910/DVN/I4UIKV/nima_feat_desig_apr02.zip!nima_feat_desig.txt
bytes     12,742
sha256    061650a507e3e1c6ab62e1bd2d871eec5a29dd0a700669059e03d3baf4bdb8cd
行尾      全部 CRLF（642 个），无裸 LF / 裸 CR
记录      642 含表头 → 数据 641
权威列    3：feat_u5f_code / feat_u5f_class / feat_u5f_name，全部 text
          null_policy = empty_string=preserve_not_null
表头      Feat_Code  Feat_Class  Feat_Name
行宽      {3: 626, 8: 16}
```

## 2.2 关键：**不存在缺列**

```
min row width        = 3
rows with width < 3  = 0        ← 决定性
authority columns    = 3
```

**行宽 < 3 的行数为 0，所以没有"缺列"这回事。**
上轮 lead 问的「行宽 3 的行补出的第 4–8 字段记为 NULL 还是空串」——**前提不成立，没有第 4–8 列可信补**。

## 2.3 全部 16 个行宽 8 的完整证据

| idx | 字段数 | f1 | f2 | f3 | f4 | f5 | f6 | f7 | f8 | 类别 |
|---|---|---|---|---|---|---|---|---|---|---|
| 400 | 8 | `PNDSI` | `H` | `INTERMITTENT_PONDS` | — | — | — | — | — | 纯空尾 |
| 401 | 8 | `PNDSN` | `H` | `SALT_PONDS` | — | — | — | — | — | 纯空尾 |
| 402 | 8 | `PNLU` | `U` | `PINNACLE` | — | — | — | — | — | 纯空尾 |
| 403 | 8 | `PO` | `S` | `POST_OFFICE` | — | — | — | — | — | 纯空尾 |
| 404 | 8 | `POOL` | `H` | `POOL(S)` | — | — | — | — | — | 纯空尾 |
| 405 | 8 | `POOLI` | `H` | `INTERMITTENT_POOL` | — | — | — | — | — | 纯空尾 |
| 406 | 8 | `PP` | `S` | `POLICE_POST` | — | — | — | — | — | 纯空尾 |
| 407 | 8 | `PPL` | `P` | `POPULATED_PLACE` | — | — | — | — | — | 纯空尾 |
| **408** | 8 | `PPLA` | `P` | **`CAPTIAL_OF`** | **`A`** | **`FIRST-ORDER_ADMINISTRATIVE_DIVISION`** | — | — | — | **源损坏** |
| **409** | 8 | `PPLC` | `P` | **`CAPTIAL_OF`** | **`A`** | **`COUNTRY_(PCLD`** | **`_PCLF`** | **`_PCLI`** | **`_PCLS)`** | **源损坏** |
| 410 | 8 | `PPLL` | `P` | `POPULATED_LOCALITY` | — | — | — | — | — | 纯空尾 |
| 411 | 8 | `PPLQ` | `P` | `ABANDONED_POPULATED_PLACE` | — | — | — | — | — | 纯空尾 |
| 412 | 8 | `PPLR` | `P` | `RELIGIOUS_POPULATED_PLACE` | — | — | — | — | — | 纯空尾 |
| 413 | 8 | `PPLS` | `P` | `POPULATED_PLACES` | — | — | — | — | — | 纯空尾 |
| 414 | 8 | `PPLW` | `P` | `DESTROYED_POPULATED_PLACE` | — | — | — | — | — | 纯空尾 |
| 415 | 8 | `PPLX` | `P` | `SECTION_OF_POPULATED_PLACE` | — | — | — | — | — | 纯空尾 |

**汇总：14 行纯尾部空字段（idx 400–407, 410–415）+ 2 行源损坏（idx 408, 409）。**

### 源损坏细节

idx 409 的原始字节形态：

```
PPLC<TAB>P<TAB>CAPTIAL_OF<TAB>A<TAB>COUNTRY_(PCLD<TAB>_PCLF<TAB>_PCLI<TAB>_PCLS)
```

`COUNTRY_(PCLD,PCLF,PCLI,PCLS)` 中的逗号在源里被替换成了 **TAB**，于是被切成 4 段。
而 idx 408 的 `A FIRST-ORDER_ADMINISTRATIVE_DIVISION` 里的空格是**正常空格**，所以只切成 2 段。

**这两行的 f3 本应包含后续说明文字，是语义完整性问题。**

## 2.4 R1–R6 规则草案

```
R1  权威列数 = 3。装载表固定 3 列：
      feat_u5f_code   text
      feat_u5f_class  text
      feat_u5f_name   text

R2  表头 1 行，数据 641 行。headerless_first_line_is_data = False
    （权威已记 False，与实测一致）

R3  行尾统一按 CRLF 切分，再按 TAB 切字段。切分后：
      - 字段数 == 3  → 正常，3 值入 3 列
      - 字段数 >  3  → 取前 3 个入列；第 4 个及以后【不静默丢弃】，
                       记入 evidence 的 extra_fields，并累加计数

R4  缺列判定：
      实测行宽 < 3 的行 = 0，本表【不存在缺列】
      → 【不需要 NULL 补齐】，也就不存在"补第 4–8 字段"的问题

R5  第 4 个及以后的字段【一律不写入数据库】——权威列只有 3 个，
      多出来的内容是被 TAB 误切的说明文字。以 R3 的 evidence 记录为准，
      不删源、不改源

R6  【待裁定】当 f3 被 TAB 撕开时，feat_name 取什么值：
      idx 408：'CAPTIAL_OF'  还是  'CAPTIAL_OF A FIRST-ORDER_ADMINISTRATIVE_DIVISION'？
      idx 409：'CAPTIAL_OF'  还是  'CAPTIAL_OF COUNTRY_(PCLD,PCLF,PCLI,PCLS)'？
```

## 2.5 需要裁定的具体问题

**这是语义裁定，不是机械规则。lead 明确指出不擅自裁，本盒同意。**

核心问题：**`CAPTIAL_OF X` 里的 X 是不是 `feat_name` 的组成部分？**

- 若**是**：f3 应取拼接后的完整值，需要一条**明确的拼接规则**（含 idx 409 的 TAB→逗号还原）
- 若**否**：f3 取 `CAPTIAL_OF`，X 属于被丢弃的额外内容，按 R5 记录

附带问题：

1. `CAPTIAL_OF` 本身是 **`CAPITAL_OF` 的拼写错误**（源里如此）。是否原样保留？
   > 本盒倾向原样保留——忠实导入不修正拼写，但需确认。
2. idx 409 的 `COUNTRY_(PCLD,_PCLF,_PCLI,_PCLS)` 若还原，TAB 还原成逗号还是空格？
   > 源里是 TAB；还原成什么是**推断**，不是源事实。
3. 这两个条目是否值得为此单独开一条 ruling，还是整体按 R5 只取前 3 列？

## 2.6 本批处置

**按裁定 2，NIMA 不装，不阻断 116 批。** 114 张中不含 NIMA（gate ⑥ `in_batch=0`）。

---

# 附：两项的共同点

两个待裁项都源于**同一类源缺陷**：字段值里出现了分隔符（逗号/TAB）或替换字符，导致行的字段边界不确定。

| | 待裁 1 | 待裁 2 |
|---|---|---|
| 触发字符 | U+FFFD + 裸逗号 | 裸 TAB |
| 影响行 | 4 行 / 2 个对象 | 2 行 / 1 个对象 |
| 是否缺列 | 是（多切一列） | 否（行宽 ≥ 3） |
| 处置 | 整对象暂缓 | 本批不装 |
| 裁定要点 | 排除 or 硬对齐 | f3 取值语义 |

**建议**：两项一起报裁，因为它们指向同一条原则——**源里的分隔符歧义应如何被忠实记录而不是被修补**。单独裁容易得到互相矛盾的先例。