# Phase 1 实施计划（深度阅读引擎）

## 1. 目标定义

在现有“论文抓取 + 推荐推送”系统基础上，完成第一阶段升级：

- 从“标题/摘要推送”升级为“技术拆解报告推送”
- 实现 PDF 全文解析、长上下文分析、结构化信息提取
- 输出面向无线电安全/射频隐写方向的可读报告

> 本阶段不新开项目，直接在当前仓库内增量开发。

---

## 2. 当前项目基础（可复用能力）

基于当前目录结构，已有能力如下：

- 后端服务框架：`backend/src/`
- 抓取能力：`backend/src/crawler/`（arXiv、Semantic Scholar 等）
- 摄取服务：`backend/src/services/ingest_service.py`
- 推送能力：`backend/src/services/email_service.py`
- 排序能力：`backend/src/ranking/`
- 调度能力：`backend/src/scheduler/`
- 存储能力：`backend/src/database/` + `backend/chromadb_data/`

Phase 1 将围绕这些模块做增强，不破坏现有推送主流程。

---

## 3. Phase 1 功能范围

## 3.1 PDF-to-Markdown 高保真解析

### 目标
将论文 PDF 转为保留结构的 Markdown（章节、公式、表格、图注）。

### 功能点
- 支持从已有论文链接下载 PDF（优先复用现有 ingestion 流程）
- 对下载失败、解析失败建立重试与错误标记
- 生成标准化 Markdown 文本和元数据（标题、页数、参考文献段等）
- 支持结果缓存，避免重复解析

### 建议落位
- 新增模块：`backend/src/pdf_parser/`
  - `marker_adapter.py`（解析引擎适配）
  - `pdf_to_markdown.py`（解析编排与结果输出）

---

## 3.2 本地 LLM 推理接入（Ollama）

### 目标
建立本地模型推理通道，支撑长文档分析任务。

### 功能点
- 接入 Ollama 推理服务
- 模型策略：
  - 默认模型：`deepseek-r1:14b`
  - 可配置切换（后续可扩展）
- 长文档分块与上下文拼接
- 控制输出为结构化结果（JSON 风格字段）
- 记录推理耗时、token/成本指标（本地可先记录耗时）

### 建议落位
- 新增模块：`backend/src/llm_interface/`
  - `ollama_client.py`
  - `prompt_template.py`

---

## 3.3 射频隐写领域 Prompt 模板库

### 目标
让分析结果稳定聚焦“无线电安全/射频隐写”研究需求。

### 功能点
- System Prompt（专家角色约束）
- 提取类任务模板：
  1. 隐写载体
  2. 修改的物理层参数
  3. 抵抗检测/攻击的方法
  4. 核心公式与推导线索
  5. 实验设备与复现条件（USRP/RTL-SDR 等）
- 输出格式模板（统一字段名）
- 模板版本管理（可回滚、可比较）

### 建议落位
- 配置目录：`backend/config/prompts/`
- 运行加载：复用 `backend/src/config/loader.py` 体系

---

## 3.4 深度阅读报告生成

### 目标
把解析文本和 LLM 输出整合为可直接消费的“技术拆解报告”。

### 报告内容结构（最小可用版）
1. 论文基本信息
2. 核心问题与方法一句话总结
3. 关键参数设置（载波频率/采样率/信道设置等）
4. 核心公式与变量说明
5. 模型结构要点（层类型、损失函数、训练设置）
6. 实验与平台（仿真/SDR）
7. 优势、局限与可复现性评级

### 输出形式
- Markdown 报告（用于邮件正文/附件）
- 保留结构化字段（用于后续对比阶段复用）

### 建议落位
- 新增模块：`backend/src/paper_analysis/`
  - `deep_reader.py`
  - `report_generator.py`

---

## 3.5 与现有推送流程集成

### 目标
在现有 daily 流程中插入“深度阅读”步骤，保持兼容。

### 功能点
- 在每日候选论文中对 Top-N 执行深度分析
- 邮件模板升级：由“论文标题列表”扩展为“技术拆解卡片”
- 若深度分析失败，自动降级为原摘要推送（保证可用性）

### 建议落位
- 调度编排：`backend/src/pipelines/daily_refresh.py`
- 推送改造：`backend/src/services/email_service.py`

---

## 4. 数据与配置升级

## 4.1 数据库存储扩展（建议）
新增 `deep_analysis` 结果表（或等价模型），至少包含：
- `paper_id`
- `markdown_path` / `raw_markdown`
- `core_formulas`
- `key_parameters`
- `model_architecture`
- `sdr_feasibility`
- `analysis_status`
- `created_at`

落位：`backend/src/database/models.py` + 对应迁移。

## 4.2 配置项新增
在配置中增加：
- 是否启用深度阅读
- 本地模型名（默认 `deepseek-r1:14b`）
- 单篇最大处理时长
- 每日深度分析篇数上限
- 失败降级策略

落位：`backend/config.yaml` 与 `backend/src/config/schemas.py`

---

## 5. 开发任务拆分（建议顺序）

### Milestone A：能力打通（MVP）
- [ ] PDF 下载与 Markdown 解析可运行
- [ ] Ollama 调用可运行
- [ ] 1 篇论文可生成基础 Markdown 报告

### Milestone B：结果结构化
- [ ] Prompt 模板稳定输出固定字段
- [ ] 报告生成器完成技术拆解模板
- [ ] 数据库存储分析结果

### Milestone C：流程集成
- [ ] 日常 pipeline 接入深度阅读步骤
- [ ] 邮件推送支持“技术拆解卡片”
- [ ] 异常降级（回退摘要推送）

### Milestone D：可运维
- [ ] 增加日志、重试、超时控制
- [ ] 增加简要监控指标（成功率、平均耗时）
- [ ] 完成最小端到端验证脚本

---

## 6. 验收标准（Phase 1 Done）

满足以下条件视为第一阶段完成：

1. 可从现有论文来源中选取论文并自动下载 PDF
2. 可稳定输出结构化 Markdown（包含公式/参数/模型要点）
3. 每篇论文可生成“技术拆解报告”
4. 每日流程可自动对 Top-N 论文运行深度分析
5. 推送邮件可展示深度阅读内容
6. 深度阅读失败时系统可自动降级，不影响每日推送

---

## 7. 非目标（本阶段不做）

以下内容不属于 Phase 1：
- 多论文自动对比矩阵（Phase 2）
- Related Work 自动草稿（Phase 2）
- 创新假设生成器/Gap Agent（Phase 3）
- 完整知识图谱与复杂可视化（Phase 2/3）

---

## 8. 风险与应对

- **风险**：PDF 解析质量波动（公式、表格）
  - **应对**：增加解析质量评分与失败重试；必要时降级提取关键章节
- **风险**：本地推理耗时过长
  - **应对**：限制每日分析数量；支持分块并行和结果缓存
- **风险**：输出字段不稳定
  - **应对**：加强 Prompt 输出约束与后处理校验
- **风险**：影响现有推送稳定性
  - **应对**：深度阅读模块独立、失败降级、可配置开关

---

## 9. 本阶段交付物清单

- [ ] PDF 解析模块（可运行）
- [ ] Ollama 接口模块（可运行）
- [ ] Prompt 模板库（射频隐写版）
- [ ] 深度阅读报告生成器
- [ ] Pipeline 集成与邮件模板升级
- [ ] 数据存储与配置扩展
- [ ] Phase 1 验证文档（运行结果与指标）

---

## 10. 一句话总结

Phase 1 的本质是：**在现有推送系统上增加“PDF 全文理解 + 结构化技术拆解”能力，让每天收到的内容从标题摘要升级为可直接用于科研决策的深度报告。**
