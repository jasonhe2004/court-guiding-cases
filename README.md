# 最高人民法院指导案例数据采集规则

> **数据源**：最高人民法院网「指导案例」栏目
> <https://www.court.gov.cn/shenpan/gengduo/77.html>
> **采集节奏**：首次全量 293 篇；此后每 2 个月一次，只采集较上一次新增的案例
> **交付形态**：每个案例一个独立 Markdown 文件，保留原案例名称，附 YAML Front Matter 元信息
> **推送目标**：<https://github.com/jasonhe2004/court-guiding-cases>（法院指导性案例集）

---

## 一、选择数据源的理由及简介

### 1.1 数据源简介

最高人民法院网「指导案例」栏目是最高法发布指导性案例的官方渠道，网址为
<https://www.court.gov.cn/shenpan/gengduo/77.html>。

- 指导性案例**目前为 200 余篇**，按批次陆续发布，案号连续编号（如「指导性案例279号」）。
- 栏目列表页标注**共 293 篇文章**、分 15 页展示，每页 20 条；除案例正文外还包含各批次发布信息。
- 详情页地址形如 `/shenpan/xiangqing/490521.html`，正文由最高法统一撰写，章节固定为：关键词、裁判要点、基本案情、裁判结果、裁判理由、相关法条，部分含生效裁判审判人员。
- 案例覆盖知识产权（专利、计算机软件著作权、植物新品种权、技术秘密、不正当竞争）、执行实施、国家赔偿、刑事、环境公益诉讼等类型，其中第 1 页集中了多起知识产权指导性案例。

### 1.2 选择理由

1. **权威性**：最高人民法院官方政务网站，指导性案例具有裁判参照效力，是知识产权诉讼与专利无效业务中的高价值语料。
2. **公开且稳定**：服务端渲染的静态 HTML，无登录、无动态接口签名、无反爬挑战，可直接用标准 HTTP 请求采集并长期复现。
3. **结构高度规范**：列表页 `<a title> + <i class="date">`、详情页 `div.detail / div.title / div.txt_txt` 结构稳定，正文撰写格式统一，几乎无需清洗即可直接转存为 Markdown。
4. **更新节奏可预期**：案例按批次发布、增量幅度小，适合「首次全量 + 定期增量」的采集策略，维护成本低。
5. **合规边界清晰**：属于司法公开信息，用于案例检索与语料构建不涉及敏感信息外泄；官方发布时已对当事人名称作「某」型处理，无需二次脱敏（详见第四节）。

---

## 二、采集方法说明

### 2.1 采集策略

| 阶段 | 规则 |
| --- | --- |
| **首次采集** | 一次**全部采集 293 篇**，即栏目 15 页列表中的全部详情页 |
| **后续采集** | **每 2 个月采集一次**，每次**只采集较上一次新增的案例**，已采集的不再重复抓取 |

增量判定以 `reports/manifest.json` 采集台账为基线：脚本读取台账中已成功收录的详情页 `doc_id`，与本次解析出的列表条目做差集，仅对新增条目发起请求，并把新增记录追加回台账。由于栏目按发布时间倒序排列，新增案例集中在前几页，增量模式默认扫描前 3 页即可覆盖两个月的发布量。

### 2.2 实现要点

采集由 `scripts/collect.py` 完成，零第三方依赖（Python 3 标准库 `urllib` / `re` / `hashlib`）：

1. **列表页构造**：首页 `77.html`，后续页 `77_{page}.html`，页数由 `--pages` 控制。
2. **请求策略**：带浏览器 UA 与 `Accept-Language` 的 HTTP GET；超时 25 秒；失败重试 3 次，退避 `1.2×n + 随机抖动` 秒；相邻请求间隔 `--delay`（默认 0.6 秒）限速，避免对政务站点造成压力。
3. **列表解析**：正则提取完整案例名称、详情 URL、列表日期；从 `共<span class="num">293</span>篇文章` 读取总量。
4. **去重**：按详情页 `doc_id` 去重；增量模式再与台账基线做差集。
5. **落盘与台账**：详情页原始 HTML 写入 `raw/<doc_id>.html`；台账记录状态、字节数、SHA-256、抓取时间，作为下一次增量的基线。
6. **元信息**：转存阶段为每个文件写入 YAML Front Matter（见第三节）。

### 2.3 复现命令

```bash
# 首次：全部采集 293 篇
python3 scripts/collect.py --pages 15 --limit 300 --delay 0.6
python3 scripts/to_markdown.py

# 此后每 2 个月：只采新增
python3 scripts/collect.py --pages 3 --incremental
python3 scripts/to_markdown.py
```

可用系统定时任务（cron）固定节奏，例如每两个月的 1 日 03:00 执行增量脚本：

```cron
0 3 1 */2 *  cd /path/to/court-guiding-cases && python3 scripts/collect.py --pages 3 --incremental && python3 scripts/to_markdown.py
```

---

## 三、数据清洗方法说明

### 3.1 基本原则

**案例写得很规范了，只要把案例内容转存为 md 文件就好。** 因此不做改写、不做要素抽取式重构、不做字段名映射，仅完成 HTML → Markdown 所必需的格式转换：

| 处理 | 说明 |
| --- | --- |
| 去标签 | 移除 `<script>` / `<style>` 块与全部 HTML 标签，`html.unescape` 还原实体 |
| 换行还原 | `<br>`、`</div>`、`</p>`、`</li>` 转为换行 |
| 空白规范 | `\r`、全角空格 `U+3000`、`\xa0`、零宽字符、制表符统一处理，压缩连续空格与空行 |
| 章节标题 | 原网页以 `<strong>`＋全角空格标记章节（如「　　关键词」），转为 `## 关键词` 等 Markdown 二级标题 |
| 跨行回接 | 修复原网页 `<br>` 造成的断行（如机构名被拆成两行），保证语句连贯 |
| 页脚噪声 | 丢弃「责任编辑」「打印本页」「字体」「分享到」等非正文行 |

**案件名称：保留原来的案例名称。** YAML `title` 与正文一级标题 `# …` 均使用官网原始标题，例如
`指导性案例279号：西某工业软件有限公司诉广州沃某模具有限公司侵害计算机软件著作权纠纷案`，
不重命名、不简化、不做任何替换。

### 3.2 文件命名与元信息

- 文件命名：`data/GC-<指导案例编号>.md`，如 `GC-279.md`（编号仅用于文件排序与检索，不改变案件名称）。
- 每个文件首部为 `---` 包裹的 YAML Front Matter，字段包括：

| 字段 | 含义 |
| --- | --- |
| `doc_id`, `case_number` | 文档编号、指导案例编号 |
| `title` | **原始案例名称（保留）** |
| `case_cause`, `domain` | 案由、领域分类（知识产权 / 综合） |
| `source_org`, `source_channel`, `source_url` | 来源机构、栏目、详情页 URL |
| `publish_date`, `publish_time`, `list_date` | 发布时间、列表日期 |
| `collected_at`, `pipeline_version` | 采集时间、流水线版本 |
| `language`, `desensitized`, `desensitization_scheme` | 语种、脱敏标志（`false`）、方案（`none`） |
| `word_count`, `content_sha256` | 去空白字符数、内容指纹（用于去重与增量校验） |
| `tags` | 从「关键词」章节提取的标签 |

### 3.3 质量校验

`scripts/to_markdown.py` 同步输出 `reports/validation.json`，记录输出文件数、YAML Front Matter 完整率、内容指纹唯一数、总字符数、是否脱敏、案件名称是否保留，供每次采集后核对。

---

## 四、脱敏处理方法说明

**这个数据不需要再脱敏。**

理由如下：

1. **数据源本身已作脱敏处理**：最高人民法院发布指导性案例时，已按司法公开惯例对当事人、自然人姓名作「某」型部分脱敏（如「西某工业软件有限公司」「戴某良」「某科技有限公司」），公开文本中不含可直接识别的自然人身份信息、联系方式、住址、账号等个人敏感信息。
2. **案例名称属于公开裁判标识**：指导性案例编号与名称是最高法正式发布的公开引用标识，保留原名称是保证案例可检索、可援引的前提，替换反而会破坏数据的可用性。
3. **主体信息已公开**：文中出现的法院、行政机关、内设委员会等均为依法公开的司法机关与国家机关名称，不属于需要隐匿的主体信息。
4. **用途合规**：本数据集用于案例检索与语料构建，数据来自司法公开渠道，不涉及商业秘密或个人信息的二次传播风险。

因此，流水线中**不设置任何主体名称替换环节**：`YAML Front Matter` 中显式标注 `desensitized: false`、`desensitization_scheme: none`；仓库中不存在脱敏映射表，也不存在需要排除的反脱敏文件。若后续将该语料用于对外分发且需进一步降低识别性，可再单独增加脱敏步骤，但这不属于本采集规则的当前范围。

---

## 五、仓库推送规则

**本采集规则的数据与规则文件统一推送到 <https://github.com/jasonhe2004/court-guiding-cases>（法院指导性案例集）。**

| 项目 | 规则 |
| --- | --- |
| **目标** | <https://github.com/jasonhe2004/court-guiding-cases>，仓库名称「法院指导性案例集」 |
| **时机** | 每次采集并转存完成后提交并推送：首次全量一次；此后每 2 个月增量采集后各一次 |
| **入库内容** | `README.md`、`.gitignore`、`scripts/`、`data/`、`reports/manifest.json`（增量基线）、`reports/validation.json` |
| **不入库内容** | `raw/` 详情页原始 HTML（体积较大、可由 `collect.py` 复现），由 `.gitignore` 排除 |

**命名约定**：GitHub 仓库名仅允许 ASCII 字母、数字及 `.`、`-`、`_`（不超过 100 字符），中文「法院指导性案例集」不能直接作为 URL 中的仓库名。因此仓库名采用 `court-guiding-cases`（与本地目录一致，当前未被占用），中文名称「法院指导性案例集」写入仓库 Description 描述字段。

配置远端并提交推送：

```bash
git remote add origin https://github.com/jasonhe2004/court-guiding-cases.git
git add -A
git commit -m "chore: 指导案例增量采集 YYYY-MM"
git push -u origin main
```

凭据使用具备 `repo` 权限的 GitHub Personal Access Token 或已配置的凭据助手；**令牌不得写入 README、脚本或任何入库文件**。令牌申请入口：GitHub 头像 → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token (classic)，勾选 `repo` scope，官方说明见 <https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens>。因 `reports/manifest.json` 是增量判定基线，推送时必须随提交一并入库，否则下次增量会退化为全量抓取。

---

## 六、目录结构与复现

```
court-guiding-cases/
├── README.md                   本规则说明
├── .gitignore                  排除 raw/ 原始页面（体积较大、可由脚本复现）
├── scripts/
│   ├── collect.py              采集：首次全量 / 每 2 个月增量
│   ├── parse.py                详情页解析与 HTML → Markdown 转换（基础模块）
│   └── to_markdown.py          转存为带 YAML FM 的独立 md 文件 + 校验报告
├── data/                       交付语料：独立 Markdown 文件
├── reports/
│   ├── manifest.json           采集台账（增量基线，必须入库）
│   └── validation.json         转存校验报告
└── raw/                        [不入库] 详情页原始 HTML
```

```bash
python3 scripts/collect.py --pages 15 --limit 300 --delay 0.6   # 首次全量
python3 scripts/to_markdown.py
python3 scripts/collect.py --pages 3 --incremental                # 每 2 个月增量
python3 scripts/to_markdown.py
```

---

**署名：何剑青律师，电话 13857847060**
