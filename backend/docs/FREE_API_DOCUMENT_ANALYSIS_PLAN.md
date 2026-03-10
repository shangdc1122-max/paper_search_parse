# 免费 API Key 文档解读改造规划（替代本地 Ollama 慢推理）

> 版本: v1.0  
> 日期: 2026-03-09  
> 目标: 将当前 Phase 1 的“本地模型串行分析”升级为“免费 API 优先 + 本地模型兜底”的文档解读架构。

---

## 1. 背景与改造目标

### 1.1 当前痛点
- 当前采用 `Ollama + deepseek-r1:14b` 本地推理，端到端耗时约 19 分钟。
- 8 个任务串行执行，单任务延迟高，用户等待体验差。
- 计算资源压力集中在本机，对 CPU/GPU 和内存要求高。

### 1.2 改造目标
1. **响应速度显著提升**：优先调用免费 API，目标总耗时降到 2–6 分钟。
2. **零破坏迁移**：保持现有 `DeepReaderEngine` 和 Prompt 体系基本不变。
3. **多提供商容错**：支持“主 API + 备 API + 本地模型”三级降级。
4. **成本可控**：仅使用免费额度，超限自动降级。
5. **安全合规**：API Key 不入库、不入日志，统一从环境变量和配置管理读取。

---

## 2. 目标架构设计

## 2.1 分层架构

```text
DeepReaderEngine
  └─ LLMRouter (新增)
      ├─ ProviderClient(OpenRouter / Gemini / Groq / 其他免费额度)
      ├─ ProviderClient(备用)
      └─ OllamaClient(本地兜底)
```

### 2.2 设计原则
- **接口统一**：所有模型实现统一 `generate()` 协议。
- **策略驱动**：路由策略由配置控制（优先级、重试次数、超时、限流）。
- **无侵入改造**：不改动 prompt 文件格式，不改动报告生成逻辑。

---

## 3. 提供商选择与路由策略

> 说明：免费额度与政策会变化，此处仅做工程策略，不绑定单一厂商。

### 3.1 推荐策略（按优先级）
1. **Provider A（免费额度稳定）**：主路径。
2. **Provider B（低延迟）**：A 超限/超时时自动切换。
3. **Provider C（高并发限制友好）**：作为补充。
4. **Ollama 本地模型**：所有云路径失败时兜底。

### 3.2 路由决策
- 依据以下信号进行切换：
  - `401/403`: key 无效，立即切换下一个。
  - `429`: 触发限流退避（指数退避），达到上限后切换。
  - `5xx/超时`: 重试 N 次后切换。
  - 响应格式错误: 记一次失败，切换。

### 3.3 并发策略
- 任务维度并发：8 个分析任务采用 `asyncio.gather` + 并发上限（例如 2~4）。
- Key 维度轮询：同一 provider 多 key 时使用轮询或健康度优先。

---

## 4. 配置与密钥管理设计

### 4.1 新增配置文件
建议新增 [backend/config/llm_providers.yaml](../config/llm_providers.yaml)

示例：
```yaml
default_provider: router
router:
  fallback_order: [openrouter, gemini, groq, ollama]
  max_retries: 2
  timeout_sec: 60
  backoff_sec: [1, 2, 4]
  max_concurrency: 3

providers:
  openrouter:
    enabled: true
    model: "deepseek/deepseek-r1-distill-llama-70b:free"
    api_base: "https://openrouter.ai/api/v1"
    key_env: "OPENROUTER_API_KEY"
  gemini:
    enabled: true
    model: "gemini-2.0-flash"
    key_env: "GEMINI_API_KEY"
  groq:
    enabled: true
    model: "llama-3.3-70b-versatile"
    key_env: "GROQ_API_KEY"
  ollama:
    enabled: true
    model: "deepseek-r1:14b"
```

### 4.2 密钥注入方式
- 使用 `.env` 或系统环境变量：
  - `OPENROUTER_API_KEY`
  - `GEMINI_API_KEY`
  - `GROQ_API_KEY`
- 约束：
  - 不写入 Git。
  - 日志中掩码显示：`sk-****abcd`。
  - 启动时只做“可用性检查”，不打印完整 key。

---

## 5. 代码改造方案

### 5.1 新增模块
1. [backend/src/llm_interface/router.py](../src/llm_interface/router.py)
   - `LLMRouter`: 负责 provider 选择、重试、降级。
2. [backend/src/llm_interface/providers/base.py](../src/llm_interface/providers/base.py)
   - `BaseProviderClient`: 统一接口。
3. [backend/src/llm_interface/providers/openrouter_client.py](../src/llm_interface/providers/openrouter_client.py)
4. [backend/src/llm_interface/providers/gemini_client.py](../src/llm_interface/providers/gemini_client.py)
5. [backend/src/llm_interface/providers/groq_client.py](../src/llm_interface/providers/groq_client.py)
6. [backend/src/config/loader.py](../src/config/loader.py)
   - 扩展读取 `llm_providers.yaml`。

### 5.2 修改模块
1. [backend/src/paper_analysis/deep_reader.py](../src/paper_analysis/deep_reader.py)
   - 将原有 `OllamaClient` 替换为 `LLMRouter` 注入。
2. [backend/scripts/test_phase1_e2e.py](../scripts/test_phase1_e2e.py)
   - 增加“API provider 健康检查”测试。
   - 保留本地模型兜底测试。

### 5.3 接口保持兼容
统一接口建议：
```python
class LLMClientProtocol(Protocol):
    def generate(self, prompt: str, max_tokens: int = 8192, temperature: float = 0.2) -> str:
        ...
```

这样 `DeepReaderEngine` 无感知 provider 变化。

---

## 6. 关键流程设计

### 6.1 单任务请求流程
1. `DeepReaderEngine` 生成 prompt。
2. `LLMRouter.generate()` 按优先级选择 provider。
3. 调用 provider API。
4. 若失败，按策略重试/切换。
5. 返回文本，交给 `ResponseParser` 解析 JSON。

### 6.2 全流程并发执行
- 当前：8 任务串行。
- 改造后：并发窗口执行（如每批 3 个）。
- 预估耗时：
  - 单任务 8~30s（取决于免费 API 排队与限速）
  - 8任务总时长 2~6 分钟（含重试）

---

## 7. 错误处理与可观测性

### 7.1 错误分级
- **可重试错误**：超时、429、5xx。
- **不可重试错误**：401/403、参数错误。
- **解析错误**：模型输出非 JSON；记录并回退到 `raw_text`。

### 7.2 日志字段建议
- `task_id`
- `provider`
- `model`
- `latency_ms`
- `retry_count`
- `fallback_used`（bool）
- `status_code`

### 7.3 关键指标（KPI）
- P50/P95 任务延迟
- provider 成功率
- fallback 触发率
- 单次分析总耗时
- JSON 可解析率

---

## 8. 测试计划

### 8.1 单元测试
- Router 选择逻辑测试（优先级、重试、降级）。
- 各 provider 响应解析测试（文本/对象/错误结构）。
- key 缺失与无效 key 场景测试。

### 8.2 集成测试
- 在 [backend/scripts/test_phase1_e2e.py](../scripts/test_phase1_e2e.py) 新增：
  1. `test_provider_health_check`
  2. `test_router_fallback`
  3. `test_parallel_analysis_speed`

### 8.3 验收标准
- 4/4 原测试保持通过。
- 新增 API 路由测试通过率 100%。
- 总耗时较基线（19分钟）降低至少 60%。

---

## 9. 迭代计划（建议 4 天）

### Day 1
- 新增配置文件和 provider 抽象。
- 完成一个主 provider 接入（如 OpenRouter）。

### Day 2
- 完成 `LLMRouter` 与降级策略。
- 接入第二 provider（Gemini 或 Groq）。

### Day 3
- 改造 `DeepReaderEngine` 并发执行。
- 增加日志埋点与指标。

### Day 4
- 补齐测试与压测。
- 文档更新与回归验证。

---

## 10. 风险与应对

1. **免费额度波动/政策调整**
   - 应对：多 provider 冗余 + 配置化模型切换。
2. **429 频繁触发**
   - 应对：并发限流、指数退避、任务队列化。
3. **输出格式漂移（非 JSON）**
   - 应对：更强 JSON 约束 prompt + parser 容错。
4. **网络不稳定**
   - 应对：超时控制 + 本地 Ollama 兜底。

---

## 11. 对面试可复述的改造价值

- 从“本地慢推理”升级为“云免费额度优先 + 本地兜底”的混合架构。
- 核心收益是 **低成本 + 低延迟 + 高可用**。
- 通过 `Router + Provider Adapter + 配置化策略`，实现最小代码侵入、最大扩展性。

---

## 12. 下一步落地建议（可直接执行）

1. 先只接一个免费 provider，跑通端到端。
2. 再接第二 provider，验证自动降级。
3. 最后开启任务并发，将总时长压到目标区间。

如果需要，可在下一步直接给出可落地的代码骨架（`router.py`、`openrouter_client.py`、配置加载、以及 e2e 脚本改造）。
