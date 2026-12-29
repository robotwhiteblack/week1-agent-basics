## 1.Workflow 与 Agent：

- **Workflow（工作流）**：由预先写死的代码路径（predefined code paths）来编排大模型和工具，控制权在工程师手里。
- **Agent（智能体）**：由大模型自己动态决定流程与工具调用，在一个循环里不断根据环境反馈决定下一步做什么、什么时候停，控制权在模型手里。

> When building applications with LLMs, we recommend finding the simplest solution possible, and only increasing complexity when needed. This might mean not building agentic systems at all.

---

## 2.Workflow 架构模式：

- **Prompt Chaining**（链式拆分 + 中间 Gate 校验）
  - **触发条件**：任务可以干脆利落地拆成固定顺序的子步骤；核心是用一点额外延迟，换取每一步更低的难度和更高的准确率（比如：先写大纲 → 校验大纲是否合规 → 再按大纲写正文）。
- **Routing**（意图分类路由，比如简单问题走小模型，疑难问题走大模型）
  - **触发条件**：输入包含明显不同的类别，且针对某类输入优化 Prompt 会伤害另一类输入的效果；或者按难易程度分流（简单问题走便宜小模型，疑难问题走高智商大模型）。
- **Parallelization**（并发拆分 Sectioning / 多路投票 Voting）
  - **触发条件**：分两种变体——Sectioning（切片并发）把任务切成互不依赖的子块同时跑（例如一边生成回复、另一边并行跑安全护栏审查）；Voting（多路投票）把同一任务用不同视角跑多次再聚合（例如多个 Prompt 同时审同一段代码的安全漏洞，降低漏报/误报）。
- **Orchestrator-Workers**（主控动态拆解任务.Parallelization 的子任务是程序员在代码里提前写死的；Orchestrator-Workers 的子任务数量和内容是主控 LLM 在运行时动态规划出来的。）
  - **触发条件**：面对复杂任务（如跨多个代码文件改需求、多源深度搜索），事先根本不知道要拆成哪几个子任务，只能由主控大模型读完输入后现场制定清单，派发给 Worker 执行，最后再汇总。
- **Evaluator-Optimizer**（生成 → 评审打回 → 修改循环）
  - **触发条件**：有清晰的评价标准，且“反思—修改”确实能带来可衡量的质量提升（例如文学翻译润色、多轮复杂检索中判断信息是否已收集完整）；核心是要像写代码一样把生成者和评审者解耦。

---

## 3.ACI：

> While building our agent for SWE-bench, we actually spent more time optimizing our tools than the overall prompt.

## 四、PDF 合同高风险审核与修改建议系统设计

### 1. 总体架构选型：多模式组合 Workflow（绝不上自由 Agent）
* **原因**：合同审核的业务步骤高度确定（解析 → 分类 → 分维度审查 → 生成修改建议 → 校验输出），且属于**低容错、高合规要求、需要严格溯源**的场景。
* **为什么不用自由 Agent**：Agent 的自主探索会带来不可预测的调用次数、高昂成本与错误级联放大，而且无法保证每份合同都按同一套法务红线完整审完。

### 2. 核心 Workflow 编排链路（Chaining + Routing + Parallelization + Evaluator）
整体主干是一条 **Prompt Chaining（流水线）**，中间嵌套了另外三种模式：

1. **Step 1：确定性解析与合法性闸门（纯代码，不调 LLM）**
   * 使用确定性文档解析工具（如 PyMuPDF / MinerU）将 PDF 原样还原为带 `页码 + 条款ID` 的结构化文本，严禁大模型改写或总结原文。
   * 确定性 Gate 校验：检查文件是否加密、是否为无文字层的纯扫描件（若是则转 OCR）、文本长度是否异常。
2. **Step 2：合同类型识别（Routing）**
   * 用轻量模型 + Structured Outputs（`temperature=0`）判断合同类型（如 `采购合同 / 劳动合同 / NDA / 其他`）以及我方立场（甲方/乙方），据此从配置库加载对应的专属风险检查清单（Checklist）。
3. **Step 3：多维度风险审查（Parallelization：Sectioning 为主 + Voting 兜底）**
   * **Sectioning（分维度并发）**：异步并发启动多个专职审查节点，分别只盯死单一维度（① 资金与违约责任、② 知识产权与保密、③ 终止条件与争议管辖、④ 隐性霸王条款），避免单次 Prompt 塞太满导致注意力稀释。
   * **Voting（关键条款投票，按需启用）**：对于高金额或初步判定为高危的争议条款，额外跑多路模型投票确认风险等级，降低误报和漏报。
4. **Step 4：生成修改建议与自检（Evaluator-Optimizer）**
   * 根据标出的高风险条款生成具体的替换措辞（Redline），随后过一道评审节点检查：修改建议是否站在我方立场、是否与合同其他条款冲突、是否具体可落地（最多重试 1～2 轮，防止死循环）。

### 3. 必须用确定性代码卡死的闸门（防幻觉与兜底）
* **输入保真闸门**：原文切分与条款定位全部由代码完成，保留原文精确字符偏移/条款号，前端高亮直接基于原文坐标渲染。
* **结构化契约（Structured Outputs）**：所有 LLM 审查结果强制输出为 Pydantic 模型（含 `clause_id`、`exact_quote`、`risk_level: Literal["HIGH","MEDIUM","LOW"]`、`reason`、`suggested_revision`），防止下游渲染崩溃。
* **原文引用防幻觉校验（核心代码 Gate）**：拿到模型返回的 `exact_quote` 后，用纯 Python 校验该原句是否真实存在于对应条款的原始文本中；若匹配失败则触发重试或标记人工复核，彻底杜绝模型凭空捏造条款。
* **人工确认兜底**：AI 仅输出标注与建议清单，最终定稿与签章永远保留人工法务审核环节。



