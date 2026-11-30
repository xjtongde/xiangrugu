# 普通表格首批修正映射 · 11 个新增对象 · 隔离装载与四项回读

- 基线：`19b0b64c81abb25f0739821f01f9fe689603b0ca`（HEAD == origin，`M=2`、`untracked=233`、`staged=0`）
- 分支：`dsh/p01-real-prep-20261113`
- **本盒不写生产库。** 生产 `pg32b/xiangrugu` 仅只读查询（见 §7）

## 0. 本盒修正了什么

上一盒（`.b-batch-tabular-17-20261130`）用源文件名 slug 自造表名、用 `cN_<slug>` 自造列名，**全程未读 `naming-draft.json` 与 `object-mapping.json`**。本盒把两者读进构建器，并逐表打印"读到的权威名"，供核对"读到的"与"用的"一致。

| | 上一盒 | 本盒 |
|---|---|---|
| 表名来源 | `_slug(源文件名)` 截断 48 | `naming-draft.json` `candidate_table_name_draft` |
| schema 来源 | 硬编码 `harv` | `naming-draft.json` `schema_draft` |
| 列名来源 | `cN_<slug>` | `object-mapping.json` `fields[].target_name` |
| 类型 | 自动推断（全数字列 → bigint） | `fields[].target_type`，本批全 `text` |
| 空值 | 空串 → NULL（`\N`） | `empty_string=preserve_not_null`，空串保持空串 |
| 首行处理 | 无条件当表头 | 依 `headerless_first_line_is_data` |
| 源↔payload 校验 | **无** | 独立路径重算（§4 第 0 步） |

## 1. 权威文件绑定（sha256 与仓库原件一致）

```
naming-draft.json    962bca32c6564b05084c3a2631d674b6b19c59b122fa6533a40c68d7f43ef937
object-mapping.json  b7a30ea3f52c29100019277a435dde044f2421972ec9db7b63da8d5359d02b93
```

11 个权威名全部取自 `draft_entries[]`，`target_schema` 全部取自 `schema_draft`（本批 11 个均为 `harv`，但代码读值、不硬编码）。名称缺失或长度 > 63 直接停报，不静默截断。

## 2. 11 个对象逐表结果

```
AUTHORITATIVE TABLE NAME                               SCH   SRC_REC ROWS    ENC      COL  HDRLESS AUTH_OBS
china_chron_txt_u5f_4a53_2b3476b9                      harv  677     677     utf-8    20   True    676   ← AUTHORITY_DIFF
chinaw_master_beta_csv_u5f_60ca_35f67948               harv  2404    2403    gb18030  159  False   2403
chinawbeta_field_definitions_txt_b4292093_94e271ce     harv  160     159     utf-16   7    False   159
hist_sites_csv_u5f_8acc_7e325813                       harv  83      82      utf-8    5    False   82
majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de harv  53      52      utf-8    13   False   52
minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1       harv  376     375     utf-8    11   False   375
ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7        harv  632     631     utf-8    6    False   631
tan_gbk_names1_txt_u5f_0667_e9d10fad                   harv  36781   36780   gb18030  5    False   36780
tan_gbk_names2_txt_u5f_2610_c8c3d5c1                   harv  38501   38500   gb18030  5    False   38500
tib19pdb_orig_txt_u5f_4c59_9491c652                    harv  556     555     cp1251   20   False   555
tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff             harv  934     933     utf-8    13   False   933

TABLES=11  TOTAL_ROWS=81,147
```

`SRC_REC` 由**独立于解析器的路径**算出（§4 第 0 步），10 个满足 `SRC_REC − 1 == ROWS == AUTH_OBS`；`china_chron_txt` 为 `677 − 0 == 677`，权威记 676，见 §6 待裁 1。

**总行数 81,147 = 81,146（权威 11 项之和）+ 1（china_chron 裁定差额）**。

## 3. 编码与值规则

| 规则 | 落实 |
|---|---|
| 编码由字节判定 | `utf-8` 6 / `gb18030` 3 / `utf-16` 1 / `cp1251` 1 |
| BOM | 逐文件按首字节剥离（`utf-8-sig` / UTF-16 BOM） |
| latin-1 | **本批无 latin-1 对象**。`tib19pdb_orig.txt` 元数据标 latin-1 系误，实测 cp1251（7,348 高字节全为西里尔，与相邻拉丁字段成对：`без имени`↔`no name`）。严格解码成功**只记"可解码"，不记"编码已确认"** |
| 类型 | 全部 `target_type` 原样，本批 264 列全 `text`，**零 bigint** |
| 空值 | `empty_string=preserve_not_null`：空字段写**空串**，payload 不写 `\N` |
| 前导零 | 全列 text，`007` 仍是 `'007'`，payload 侧无任何数值归一 |
| 控制字符 | TAB/CR/LF 原样；`esc()` **反斜杠优先**，`unescape()` 对称还原 |
| 列名 | `fields[].target_name` 原样，A 类占位符（`col_u5f_001`）与 B 类语义名（`t__u5730__u540d_`）并存，**未归一化** |

## 4. 装载与五项校验

装载在**新建隔离实例** `xrg-iso-tab11-pg`（端口 5437，数据目录 `iso-tabular-11-20261130T193218/`）内执行。目标 schema `harv` 装载前为空。

校验分五步，**故意分离**，因为它们回答不同问题：

```
0. source → payload   独立于解析器：重读载体字节 → 自行数记录 → 自行切列 → 与 payload 逐格比对
1. struct             表名/schema/列名/列序/类型 vs object-mapping 权威定义
2. count              count(*) 精确值（不用 reltuples）
3. values             全量回读 vs 源，逐格相等；NULL 与空串经 JSON 区分
4. payload            payload sha256 == 契约
```

**第 0 步是上一盒缺的那条。** 上一盒有 `payload_bytes`/`payload_sha256`/`row_count`，但三者都由它自己的解析结果算出，**源侧没有独立计数**，所以丢掉首行不可见。这是**构建器缺一条校验**；四项回读本身只负责 payload ↔ 库值，不负责源 ↔ payload，**回读没有缺陷**。

回读传输：`encode(convert_to(json_agg(to_jsonb(x))::text,'UTF8'),'base64')` → strip psql wrap → `json.loads`。`to_jsonb` 取整行为**单参数**，不受 `MAX_FUNCTION_ARGS=100` 限制（159 列可用）；原生类型保留，SQL NULL → JSON `null`、空串 → `""`。

原始输出：

```
SETLOCAL in-txn lock_timeout                           = 5s
SETLOCAL in-txn statement_timeout                      = 1min
SETLOCAL in-txn idle_in_transaction_session_timeout    = 1min
SETLOCAL post-commit lock_timeout                   = 0
SETLOCAL post-commit statement_timeout              = 0
china_chron_txt_u5f_4a53_2b3476b9                      harv  OK     True   677     True    True
chinaw_master_beta_csv_u5f_60ca_35f67948               harv  OK     True   2403    True    True
chinawbeta_field_definitions_txt_b4292093_94e271ce     harv  OK     True   159     True    True
hist_sites_csv_u5f_8acc_7e325813                       harv  OK     True   82      True    True
majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de harv  OK     True   52      True    True
minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1       harv  OK     True   375     True    True
ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7        harv  OK     True   631     True    True
tan_gbk_names1_txt_u5f_0667_e9d10fad                   harv  OK     True   36780   True    True
tan_gbk_names2_txt_u5f_2610_c8c3d5c1                   harv  OK     True   38500   True    True
tib19pdb_orig_txt_u5f_4c59_9491c652                    harv  OK     True   555     True    True
tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff             harv  OK     True   933     True    True

TABLES_IN_HARV = 11
TABLES=11  PROBLEMS=0
```

列含义：`表名 schema 总判定 struct_ok count values_ok payload_ok`。

- `EXIT=0`
- stderr **0 字节**（sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`）
- stdout 1,439 字节（sha256 `256c83ae5bf41417ec5656c34307a33b377595342010b30ce81da4919563e4e5`）

## 5. 本盒抓到并修复的一个真 bug

首次运行即停报：

```
ChinaWBeta.Field.Definitions.txt: byte-counted records 161 != non-empty lines 160
```

根因（UTF-16LE）：

```python
src_records = raw.count(b"\n")                  # 换行是 0a 00，单字节 0a 恰好数对 = 160
if not raw.endswith(b"\n"): src_records += 1    # 末尾是 0a 00，不以 b"\n" 结尾 → 虚增 1
```

`count` 蒙对、`endswith` 判错，**两个独立判断一对一错，净差 1**。只做 `count` 单项检查永远发现不了，是两者交叉验证抓住的。

修正：在**解码后的文本**上数 `"\n"`，既独立于 CSV 解析器，又对所有编码正确。

## 6. 待裁清单

### 待裁 1：`china_chron_txt` 权威行数 676 与源 677 不符（**已裁定按 677 装载**）

- 源字节：`china_chron/china_chron.txt` = 82,206 B，677 个非空行
- 末列序号 1.00 … 677.00，**677 个互异值，连续无缺**
- 权威 `structural_flags.headerless_first_line_is_data = true`，但 `worksheets_observed[0].data_records_observed = 676` → **标记与计数自相矛盾**
- 旁证：同源 `china_chron.xls` 记 677，`china_chron_fields.xls` 记 20；同一份内容的另一载体记 677
- 首个差异：源首行 `秦\t秦\t\t\t-249\tBCE\t-247\tBCE\t莊襄王…` 是**数据**（第一条记录，序号 1.00），被权威漏计
- 处置：**按 677 装载**，契约记 `authority_data_records_observed=676` 与 `AUTHORITY_DIFF(ruling)`

### 待裁 2：`nima_feat_desig_txt` 3/8 混排结构，**本批不装**

- 源：`harvard-full/doi_10_7910/DVN/I4UIKV/nima_feat_desig_apr02.zip!nima_feat_desig.txt`
- 12,742 B，sha256 `061650a507e3e1c6ab62e1bd2d871eec5a29dd0a700669059e03d3baf4bdb8cd`
- 非空行 642（含 1 行表头）→ 数据 641
- 权威字段 **3 列**：`feat_u5f_code` / `feat_u5f_class` / `feat_u5f_name`
- 实测行宽：**宽度 3 → 626 行；宽度 8 → 16 行**
- 宽度 3 样例：`ADM1\tA\tFIRST-ORDER_ADMINISTRATIVE_DIVISION`
- 宽度 8 样例：`PNDSI\tH\tINTERMITTENT_PONDS\t\t\t\t\t`（后 5 字段为空）
- 证据文件：`artifacts/nima-feat-desig-evidence.json`（sha256 `499aa198848a8703ee89339cc57e72e6e3dfee057257d1f5440d0bef4d25ce65`）
- **无裁定**：宽度 8 的 16 行是否按"前 3 列 + 丢弃 5 列"装载，还是另有语义，尚无定论

## 7. 生产只读预检

```
=== A. 生产表数（基线，只读）===
 cbdb   | 78
 chgis  |  3
 harv   |  4
 public |  2

=== B. 11 个权威名在 harv 中是否已存在 ===
 relname
---------
(0 rows)          ← 均不存在，是真新增

=== C. harv  4 表 / 44,218 行   （29 + 2,957 + 40,199 + 1,033）
=== D. chgis 3 表 / 3,507 行   （3,389 + 59 + 59）
=== E. cbdb 78 表
```

**更正一处**：`harv` 4 表合计 **44,218 行**，不是 44,216。逐表为 `29 + 2,957 + 40,199 + 1,033 = 44,218`。`chgis` 3,507 无误。

全程只读：未建表、未写库、未改任何生产对象。

## 8. 固定提交与正式命令

### 正式命令（一条可复制执行；在 32 上）

```bash
RT=/opt/mydocker/xiangrugu/data/var/b-batch/tabular-11-20261130
ISO=/opt/mydocker/xiangrugu/data/var/b-batch/iso-tabular-11-$(date +%Y%m%dT%H%M%S)
IMG=xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03

# 1) 新建隔离实例（勿复用既有实例）
mkdir -p "$ISO/pg" "$RT/artifacts" "$RT/logs"
umask 077; python3 -c 'import secrets;print(secrets.token_urlsafe(24),end="")' > "$ISO/.pw"; chmod 600 "$ISO/.pw"
docker rm -f xrg-iso-tab11-pg >/dev/null 2>&1 || true
docker run -d --name xrg-iso-tab11-pg --network bridge -p 127.0.0.1:5437:5432 \
  -e POSTGRES_PASSWORD_FILE=/secrets/pw -e POSTGRES_DB=xiangrugu_iso \
  -v "$ISO/pg:/var/lib/postgresql" -v "$ISO/.pw:/secrets/pw:ro" postgres:18-bookworm >/dev/null
until docker exec xrg-iso-tab11-pg psql -U postgres -d xiangrugu_iso -tAc 'select 1' >/dev/null 2>&1; do sleep 1; done

# 2) 构建（读权威文件，产出 payload + 契约）
docker run --rm --network none \
  --mount type=bind,src=/opt/mydocker/xiangrugu/data/imports/usedata/2026-10-07-bootstrap,dst=/snap/2026-10-07-bootstrap,readonly \
  --mount type=bind,src=$RT/pkg,dst=/pkg,readonly \
  --mount type=bind,src=$RT,dst=/work \
  --entrypoint python3 $IMG -B /work/build-tabular-11.py

# 3) 装载 + 五项校验
docker run --rm --network container:xrg-iso-tab11-pg \
  --mount type=bind,src=/opt/mydocker/xiangrugu/data/imports/usedata/2026-10-07-bootstrap,dst=/snap/2026-10-07-bootstrap,readonly \
  --mount type=bind,src=$RT,dst=/work \
  --mount type=bind,src=$ISO/.pw,dst=/secrets/iso.pw,readonly \
  -e PGHOST=127.0.0.1 -e PGPORT=5432 -e PGDATABASE=xiangrugu_iso \
  --entrypoint python3 $IMG -B /work/load-tabular-11.py \
  > "$RT/logs/load.stdout.txt" 2> "$RT/logs/load.stderr.txt"
echo "EXIT=$?" | tee "$RT/logs/load.exit.txt"
```

隔离实例**不可重跑**（表已存在时 `CREATE TABLE` 失败），重跑必须新建实例。

### 提交

仅按路径 `git add`，不用 `-A`。`M=2`（`p01-entry` 两文件）**不提交**。

## 9. 产物清单（仓库外证据根）

`/opt/mydocker/xiangrugu/data/var/b-batch/tabular-11-20261130/`

| 文件 | 字节 | sha256 |
|---|---|---|
| `artifacts/contract-tabular-11.json` | 85,070 | `34e8dd2dd4b989f8b17ae92015b4ffa5deb574cb4d87f8a0f0999e8521967969` |
| `artifacts/nima-feat-desig-evidence.json` | 1,189 | `499aa198848a8703ee89339cc57e72e6e3dfee057257d1f5440d0bef4d25ce65` |
| `artifacts/*.payload.tsv` | 11 个 | 见契约 `payload_sha256` |
| `logs/load.stdout.txt` | 1,439 | `256c83ae5bf41417ec5656c34307a33b377595342010b30ce81da4919563e4e5` |
| `logs/load.stderr.txt` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `logs/load.exit.txt` | — | `EXIT=0` |
| `logs/prod-precheck.stdout.txt` | — | `acb8567f38728c5a8e8b574392b221e2d6247d485f039f8b57bb063eb36bd920` |
| `pkg/rollup/naming-draft.json` | — | `962bca32c6564b05084c3a2631d674b6b19c59b122fa6533a40c68d7f43ef937` |
| `pkg/tabular/object-mapping.json` | — | `b7a30ea3f52c29100019277a435dde044f2421972ec9db7b63da8d5359d02b93` |

## 10. 边界

- 未写生产库；生产仅只读查询（§7）
- 未碰 `xrg-iso-tab17-pg` / `xrg-iso-b3-pg` / `xrg-entry28-pg`
- 源件只读，版本化快照，未建临时挂载
- 未更新 deploy、未重建镜像
- 日志不含任何凭据值（密码走 `/secrets/pw` 只读挂载）
- `M=2` 与 233 个 untracked 原样保留