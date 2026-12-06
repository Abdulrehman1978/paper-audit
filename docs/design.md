# paper-audit 设计文档

版本：v0（设计稿）｜日期：2026-12-06｜状态：框架已搭建，模块未实现

> 本文为中文设计稿（技术名词保留英文）。英文版待翻译。
> 文中的"案例 A–E"是项目发起者此前手工完成的五次核查复盘，已去除论文、作者、机构等可识别信息。原始复盘不进入公开仓库。

---

## 0. 这个工具做什么、不做什么

**做什么**：用户输入一篇自己觉得可疑的论文（DOI 或 PDF），工具：

1. 对这篇论文做深度单篇审计（数字重算、取值域、统计约束、规律性检验、重复检测等）；
2. 沿论文自己指向的来源做单跳溯源（被引基线的原表、共享数据的前作）；
3. 在人工确认下扩展到相关作者和课题组的其他论文，做跨文档比对（同一数据是否以不同实验身份出现）；
4. 把所有发现按 root cause 合并，标注"指向有意"的维度，输出可复核的报告和证据包。

**核心目标**：区分"科学不严谨"和"疑似有意的数据失实"，并把后者筛出来交给人判断。

**不做什么**：

- 不输出"造假概率"或"作者有罪"之类的结论。报告里"是否故意"一节永远由人填写。
- 不绕过付费墙。拿不到的文件列清单请用户提供。
- 不自动发送任何东西（给作者的信、PubPeer 评论都只生成草稿）。
- LLM 不得凭记忆提供 DOI、数字或引用；所有引用必须来自已抓取的元数据或原文。

---

## 1. 从五次手工核查得到的设计原则

| # | 原则 | 依据（案例） |
|---|---|---|
| 1 | **分量最重的证据来自跨文档对照**，而非单篇检查 | A、B、C、D 的最高级别证据全部来自跨文档：同一曲线以不同实验身份出现、同一组数字换了标签、引用的基线数字照抄却声称重跑、历史参数被标成另一种材料 |
| 2 | **单篇内的强证据靠"反算 + 对照组"** | A：由表格反算派生量看到精确网格和整齐偏移；C：单篇内曲线两两比对加阳性/阴性对照；E：mIoU 和标准差上界的算术检验 |
| 3 | **先读懂核心主张** | D：入口是理解"模型的输入和未知输出是什么"，之后才发现归一化依赖未知输出 |
| 4 | **最大的误报来源是抽取和语义错误** | 网页工具转述表格造成假"重复行"（C）；指标混用造成假"巨大差异"（E）；工程单位体系造成假"六个数量级错误"（D）；不了解组内测量惯例造成假疑点（C） |
| 5 | **不相关论文之间批量查图几乎无收获** | 多个案例的批量图像两两比对 0 个真命中、大量超时；唯一有效的是同一设备 2–4 篇之间查重（A） |
| 6 | **扩展要有理由**：可迁移的检测器或共享数据，而不是"这个人可疑" | B："同组其他方向"几乎没有收获；E：扩展理由是能复用同一个 detector |
| 7 | **阴性和反方向结果是一等公民** | E：某模型复算后报告值反而偏低，降低了"系统性往上调"的怀疑；C：表格错误方向不一致，判为不严谨 |
| 8 | **不能把同一 root cause 的多条重复当独立证据** | E：35 对相同值来自一次复制；D：两条证据是同一条证据链 |
| 9 | **每个检测器先用已知案例验证** | B：第一版超范围检查漏掉了已知的不可能值；A：第一版查重把页眉当重复 |
| 10 | **LLM 不得凭记忆提供事实** | B：一次检索中凭记忆写了不存在的 DOI |
| 11 | **作者消歧必须人工确认** | A：学术数据库把同名不同人归到同一作者 |
| 12 | **记录一切**：为什么继续、为什么撤回、什么没做 | 所有案例的复盘都因为缺少过程日志而无法精确回放 |

---

## 2. 总体架构

```
                   ┌──────────── Human-in-the-loop（CLI → 本地 Web UI）────────────┐
                   │   作者确认 · 候选论文勾选 · finding 裁定 · 报告审批              │
                   └───────────────────────────────────────────────────────────────┘
                                         ▲   │
Orchestrator（确定性状态机，每一步写日志）  │   ▼
 ├─ M1  Acquire       DOI → 元数据 / 全文 / SI / 版本关系；needs.md + inbox/
 ├─ M2  Extract       PDF → 文本 / 表格 / 矢量曲线 / 位图曲线 / 图片对象（均带锚点）
 ├─ M3  Understand    LLM：claim card + 语义与实验身份标注
 ├─ M4  Ledger        SQLite：数字、曲线、图片、实验身份
 ├─ M5  Detectors     插件式检测器，T0 / T1 / T2
 ├─ M6  Provenance    单跳：被引基线原表、共享数据的前作
 ├─ M7  Investigate   作者消歧 → 候选检索 → 人工勾选 → 扩展边 → 停止规则
 ├─ M8  Fingerprint   跨文档索引：数字 / 曲线 / 表格行 / 图片
 ├─ M9  Review        LLM 提出 ↔ 异族 LLM 反驳 → 规则裁决
 ├─ M10 Synthesis     root cause 合并 → 维度标签 → 报告 / 证据包
 └─ M11 Audit log     audit_run / finding / expansion_edge / review_decision
```

**编排原则**：用确定性状态机编排，不用自由运行的 agent loop。LLM 只在固定节点被调用，输入输出有 schema，结果缓存。M7 的"调查员"可以建议下一步，但只能调用白名单工具，每次扩展须经人工 gate。

---

## 3. 运行模式

只支持两种模式。两种模式下，所有计算类检测器（重算、取值域、重复、指纹比对）都由确定性代码执行；区别只在于理解层（M3）和审查层（M9）的 LLM 从哪里来。

| 模式 | LLM 来源 | 适用 | 说明 |
|---|---|---|---|
| **api** | 用户自己配置的 API key（Anthropic / OpenAI / OpenAI 兼容 / Ollama） | 批量、无人值守 | provider 可插拔；仓库中不包含任何 key；key 通过环境变量配置 |
| **agent-hosted** | 外部编码 agent（如 Claude Code、Codex）充当 LLM 层 | 交互式深挖，无需 key | 工具以 CLI 子命令暴露确定性能力；agent 负责理解与标注，按 schema 写回 JSON；工具校验每条标注都能回指原文 |

没有 LLM 时不运行（理解层是 claim card、实验身份、P 维度判定的前提）。

交叉验证降级：只有一家模型时，用同家族不同模型做 refuter，并在报告中注明"未做跨家族验证"。agent-hosted 模式下，refuter 可由另一个 agent（如 proposer 用 Claude Code、refuter 用 Codex）担任。

---

## 4. 模块设计

### M1 Acquire

| 子功能 | 实现 |
|---|---|
| 元数据 | Crossref REST、OpenAlex |
| OA 全文 | Unpaywall → arXiv → Europe PMC / PMC → 出版社 OA 页面 |
| 出版状态 | Crossref 更正/撤稿关系、Retraction Watch 数据（经 Crossref）、PubPeer（接入方式待确认） |
| 版本关系 | 预印本 ↔ 正式版 ↔ SI ↔ 勘误 关系表 |
| 缺失文件 | 生成 `needs.md`（缺什么、为什么、优先级）；用户放入 `inbox/`，按 sha256 匹配 |
| 身份校验 | PDF 首页标题 / DOI 与元数据交叉核对 |

规则：
- 每个文件记录来源 URL、获取时间、sha256、获取状态（`fetched` / `not_open_access` / `failed(reason)`）。
- 获取失败不等于"没有数据"，报告中如实写明。
- **报告中出现的每个 DOI 必须存在于本地元数据缓存**（代码校验）。

### M2 Extract

| 对象 | 主路径 | 备选 / 校验 | 闸门 |
|---|---|---|---|
| 文本 | pdfplumber 词级文本 + bbox | pdftotext -layout | 检测双栏串行、重复文本层（审稿版残留）、控制字符 |
| 表格 | 词 bbox 聚类恢复行列 | Docling；页面渲染 + vision LLM 校对 | 预期行列数断言；续页状态机；单元格存 `raw` 与 `parsed` |
| 数字 | 自研 `numparse` | — | U+2212 减号、`E + 03`、数字紧跟单位、上标被压平、千分位、区间、±；解析失败 → `extraction_failed`，绝不补 0 |
| 矢量曲线 | pdfplumber `curves/lines/rects` + 刻度文字 bbox → 轴标定（线性/对数） | pdfminer 原始路径对象 | 标记取几何质心（三角形取顶点均值）、空心标记去重、过滤图例样线、兼容 CMYK |
| 位图曲线 | OpenCV 颜色掩模 → 连通域 → 质心 | 人工补点 | 记录像素分辨率与误差；人工补点标 `manual_estimate` |
| 图片对象 | pdfplumber 枚举 + pypdfium2 解码/裁剪 | 整页渲染 | 按跨页重复频率过滤页眉/logo；角色分类（实验图/示意图/logo/比例尺） |
| 图注与图内标签 | 文本 + vision LLM | — | 与正文的条件实体比对 |
| 公式 | 页面渲染 + vision LLM → LaTeX | — | 文本层符号丢失时不信任文本层 |

**按需双路径校验**：单元格或曲线点被候选 finding 引用并准备升级到 major 时，才用第二条独立路径重新抽取；不一致则标 `extraction_uncertain`，该 finding 最高 minor。

**禁止**：用会改写内容的工具（如经摘要模型转述的网页抓取）读取表格或数字。

### M3 Understand（LLM）

输出（JSON schema 约束）：

1. **Claim card**：核心结论；支撑每个结论的数字/表/图；每个指标的"好"方向；数据性质（measured / fitted / simulated / cited / derived）。
2. **语义标注**：每个表格与曲线的 `method / dataset / metric / condition`。
3. **实验身份**：`sample / material / instrument / distance / temperature / date / run` 等，写入 `identities` 表。
4. **指标本体检查**：同名指标是否同义（如 mIoU 与 class accuracy）。

约束：每条标注必须能回指原文 verbatim 片段（代码校验），否则丢弃。

### M4 Ledger（SQLite）

```
documents(id, doi, version, role{main|si|preprint|erratum|patent|thesis}, sha256, source_url, access_status)
values(id, doc_id, page, bbox, raw, parsed, precision, unit, table_id, row_key, col_key,
       method, dataset, metric, identity_id, data_nature, extraction_method, status)
curves(id, doc_id, figure, panel, x_scale, y_scale, points_json, source{vector|raster},
       px_resolution, identity_id, status)
images(id, doc_id, page, bbox, sha256_pixels, phash, role)
identities(id, doc_id, sample, material, instrument, condition_json, verbatim)
claims(id, doc_id, statement, supporting_refs_json, better_direction_json)
```

### M5 Detectors

统一接口：

```python
class Detector(Protocol):
    id: str                 # "numeric.mean_bounds.v1"
    tier: Tier              # T0 / T1 / T2
    requires: set[str]      # 前提不满足 → not_run，而非 pass
    def applicable(self, ctx) -> bool: ...
    def run(self, ctx) -> DetectorRun: ...  # findings + n_tested + coverage + duration
```

**T0（每篇都跑）**

| Detector | 说明 |
|---|---|
| `recompute.derived` | 重算均值/SD/比值/百分比/汇总行/排名；舍入区间算术 |
| `range.metric_domain` | `metrics.yaml` 定义的取值域（如 BD-rate ≥ −100%、SSIM ≤ 1） |
| `physics.bounds` | `physics.yaml` 定义的物理上限（如 ADEV 与时域抖动的关系、像素预算、帧率与延迟） |
| `stats.constraints` | min ≤ mean ≤ max、SD 上界不等式、p 值可达性、卡方复算 |
| `pattern.grid` | 到最近整数/整角度的距离分布，对照同文其他数据 |
| `pattern.sequence` | 重复测量序列的差分与随机性检验（锯齿、周期、过于平滑） |
| `dup.table_rows` | 表内/跨表重复行与连续重复区块；表内确定性关系反证 |
| `consistency.text_vs_tables` | 摘要/正文/结论中的数字逐个对回图表 |
| `dup.curves_intra` | 同文曲线两两比对，含阳性/阴性对照 |
| `dup.images_intra` | 同文图片精确哈希 + pHash（8 方向） |
| `provenance.baseline_tagging` | 基线表逐格标注来源：自跑 / 引用 / 未说明 |
| `meta.publication_status` | 撤稿、更正、PubPeer、版本差异 |

**T1（触发后）**：位图曲线数字化；时间序列叠加（平移搜索、折返时刻、高频残差相关）；同设备小组内局部图片匹配（SIFT/ORB + RANSAC）；代码仓库静态审查（数据划分、checkpoint/阈值是否用到测试集）。

**T2（按需）**：外部独立实验数据的物理对照；重新拟合与敏感性分析；光谱噪声指纹。

每个 detector 上线前必须通过 fixtures：至少一组已知阳性、一组已知阴性。

### M6 Provenance（单跳）

- 从 M3 标注找出"基线数字声称来自哪篇"，获取原文表格（或写入 `needs.md`）。
- 单元格级匹配，结论：`copied_disclosed` / `copied_undisclosed` / `copied_claimed_rerun` / `misassigned_rows` / `protocol_mismatch` / `independent`。
- 不用搜索引擎搜数字；直接读原文表格。学位论文、预印本常比期刊版更易抽取。

### M7 Investigate

流程：

```
① 作者消歧：OpenAlex author + ORCID + 单位 + 合作者网络
   → 高置信 / 待确认 / 大概率非本人 → 【人工确认】
② 候选检索：作者、引用、被引；专利与学位论文由用户提供
③ 排序：同设备/样品/数据集 > 被引为基线 > 同方法谱系 > 同作者其他方向
④ 【人工勾选】并显示预计规模
⑤ 勾选论文逐篇跑 M1–M5 的 T0，写入 M8
⑥ 每次扩展写 expansion_edge（触发规则、理由、结果）
⑦ 检查停止规则
```

扩展触发（`triggers.yaml`）：

| ID | 条件 | 动作 |
|---|---|---|
| X1 | 种子论文出现 A 级问题或实验身份冲突 | 同一第一作者、同一课题的论文 |
| X2 | 共享设备 / 样品 / 数据集 | 所有使用它的文档（含专利、海报、预印本、SI） |
| X3 | 两篇主结果数字完全相同 | 两边图表数字化比对 |
| X4 | 跨文档命中涉及主结果或卖点 | 升级为组层面检验 |
| X5 | PI 对照 | 抽查 PI 本人且不含该学生的论文、其他学生的论文，检验"个人还是组" |
| X6 | 版本之间矛盾 | 预印本、勘误、其他版本 |

停止规则：前作链到头；连续 N 篇（默认 3）T0 干净；已离开同一设备/方法谱系；剩余问题只能由原始数据回答（→ 生成索取数据清单）。

### M8 Fingerprint（跨文档）

| 索引 | 实现 | 过滤 |
|---|---|---|
| 精确数字 | `(raw, 有效位数)` 哈希 | 去掉 ≤2 位有效数字与常见常数 |
| 曲线 | 重采样到公共网格比较；容差矢量 ~0.6%、位图 ~2%（可配置） | 自比较作阳性对照 |
| 表格行 | 规范化行向量哈希 + 部分匹配 | 同条件合理复报单独标记 |
| 图片 | 像素 sha256 / pHash；局部匹配仅在选定小组内 | 先过滤非实验图 |

命中不直接成为 finding，而是进入 P 维度判定（§5.2）。

### M9 Review

- **Proposer**：把 detector 原始命中写成 finding；阅读全文提出 detector 覆盖不到的方法类问题（循环验证、测试集泄漏等）。
- **Refuter**（与 proposer 不同家族）：专门寻找良性解释；只能加 `CONTESTED` 标记与理由，不能删除 finding。
- **Adjudicator**：纯规则（`rules.yaml`，带版本号）。示例：无锚点 → info；含 `extraction_uncertain` → 最高 minor；critical 必须列出已排除的良性解释，否则降为 major。
- 所有 LLM 调用按 prompt hash 缓存，记录模型版本。

### M10 Synthesis

- 按 root cause 合并 finding。
- 每组标 `category` / `status` / `intent_tags`。
- 方向统计按 root cause 计数，有利与不利于作者的分别列出；不对选择性样本做显著性检验。
- 输出 `REPORT.md`、`report.json`、`evidence.zip`（sha256 清单、页面截图高亮、CSV、脚本）、索取数据信件草稿。"是否故意"一节留空。

### M11 Audit log

`audit_run.jsonl`（每次检测，含通过）、`finding.json`、`expansion_edge.json`、`review_decision.jsonl`（含降级理由与原始候选）。每个 detector 记录 `n_tested`、`n_candidates`、耗时。

---

## 5. Finding 模型

### 5.1 三个独立字段

**category**（什么问题）：
`numeric_inconsistency` · `data_reuse` · `statistical_anomaly` · `methodology` · `overclaim` · `provenance` · `citation` · `reproducibility` · `publication_status` · `typo_or_formula` · `other`

**status**（查到哪一步）：
`candidate` · `confirmed_inconsistency` · `explained_benign` · `downgraded` · `insufficient_evidence` · `extraction_uncertain` · `pass_at_tested_scope` · `not_run`

**intent_tags**（指向有意的维度，可为空）：

| 标签 | 含义 |
|---|---|
| **D** Direction | 问题把核心结论推向对作者有利的方向（依据 claim card）；反方向同样记录（`D-`） |
| **P** Provenance misrepresentation | 数据来源或实验身份被虚报（见 5.2） |
| **G** Generation signature | 真实测量中难以出现的规律：精确网格、锯齿、平移复制、过于平滑 |
| **R** Recurrence | 跨论文、跨学生或跨领域重复出现 |
| **E** Exhausted benign | 合理解释均已尝试并排除 |

### 5.2 P 维度：合理复用 vs 欺骗性复用

依次回答四个问题：

1. **Disclosed**：正文、图注或引用是否说明了复用？
2. **Identity consistent**：两处标注的样品、条件、设备、材料是否一致？
3. **Role**：复用数据是背景/对照，还是被当作本文新证据？
4. **Core**：是否支撑 claim card 中的核心结论？

```
已披露 + 身份一致                          → legit_reuse（记录，非问题）
未披露 + 身份一致                          → reporting_issue
身份冲突                                   → P-candidate
身份冲突 + 新证据 + 支撑核心结论           → P-strong（仍须经过 E）
```

身份冲突也可能是放错图、图注未同步等无辜原因，因此 P-strong 必须经过 E 并由人裁定。

### 5.3 JSON 示例

```json
{
  "finding_id": "F-0007",
  "root_cause_id": "RC-02",
  "doc": {"doi": "10.xxxx/example", "version": "version_of_record"},
  "category": "data_reuse",
  "status": "confirmed_inconsistency",
  "intent_tags": ["P", "D"],
  "severity": "major",
  "detector": "fingerprint.curves.v1",
  "anchors": [
    {"doc": "A", "page": 5, "figure": "3b", "bbox": [0,0,0,0], "verbatim": "..."},
    {"doc": "B", "page": 4, "figure": "2",  "bbox": [0,0,0,0], "verbatim": "..."}
  ],
  "observed": "10/11 points match within 0.6%; labelled as different experiments",
  "p_questions": {"disclosed": false, "identity_consistent": false, "role": "new_evidence", "core": true},
  "direction": {"favors_authors": true, "reason": "lab result presented as field result"},
  "benign_explanations_tried": ["same run plotted twice", "caption not updated"],
  "counterchecks": ["other curves in both papers do not match"],
  "missing": ["raw time series"],
  "refuter": {"model": "...", "contested": false, "notes": ""},
  "human_review": {"required": true, "decision": null}
}
```

---

## 6. 技术栈

| 层 | 选择 |
|---|---|
| 语言 | Python ≥ 3.11 |
| PDF | pdfplumber / pdfminer.six（MIT）、pypdfium2（Apache-2.0/BSD-3，渲染与图片）、Docling（可选）。不使用 AGPL 依赖（如 PyMuPDF），以保持 MIT 项目的可用性 |
| 图像 | OpenCV、scikit-image、imagehash |
| 数值 | numpy、scipy；舍入区间用 `decimal` |
| 数据模型 | pydantic v2 |
| 存储 | 每案例一个目录 + SQLite + JSONL |
| LLM | provider 接口：Anthropic / OpenAI / OpenAI 兼容 / Ollama；可选依赖 |
| 配置 | YAML：metrics / physics / rules / triggers |
| 接口 | CLI（click），后续本地 Web UI（FastAPI） |
| 测试 | pytest；合成注入、公开勘误/撤稿论文、私有回归集（不入库） |

## 7. 案例目录结构（运行时）

```
cases/<case_id>/
├── case.yaml          # 种子、用户怀疑点、模式、预算
├── sources/           # 自动获取（含 sha256、URL）
├── inbox/             # 用户放入的文件
├── needs.md           # 缺失文件清单
├── ledger.sqlite
├── annotations/       # claim card、语义标注（LLM 或人工）
├── findings/          # finding.json
├── logs/              # audit_run.jsonl, expansion_edge.jsonl, review_decision.jsonl, llm_cache/
└── report/            # REPORT.md, report.json, evidence.zip
```

## 8. 开发里程碑

| 阶段 | 内容 | 验收 |
|---|---|---|
| M-a | M1 + M2 + M4 + 抽取测试集 | 数字/表格抽取准确率；已知抽取陷阱全部有测试 |
| M-b | M3 + T0 detectors + M9 + M10 | 单篇深审复现私有回归集中的单篇阳性，且不误报已知阴性 |
| M-c | M6 + M8（手动指定论文集） | 复现跨文档阳性（基线照抄、数字换标签、曲线换身份），不误报合理复用 |
| M-d | M7 自动扩展 + 人工 gate + Web UI | 从种子论文走到相关论文，扩展边完整记录 |
| M-e | T1 / T2 detectors | 局部图片复用、时间序列平移复制 |
| M-f | 独立测试集评估 | 在未参与设计的论文上测误报率与人工确认率 |

## 9. 评估

- 用于设计规则的案例只能做回归测试，不能用来报告性能。
- 指标：抽取准确率、单元格定位准确率、实验身份标注准确率、候选人工确认率、已知阴性误报率、每篇耗时与成本、root cause 去重率。
- 不报告"检出造假率"；样本是按怀疑程度选择的。

## 10. 伦理与法律

见 [`ETHICS.md`](../ETHICS.md)。要点：报告是筛查结果而非指控；同名作者必须人工确认；不在公开仓库中点名任何案例；证据包中的论文页面截图仅供个人核查使用；遵守出版社访问条款。
