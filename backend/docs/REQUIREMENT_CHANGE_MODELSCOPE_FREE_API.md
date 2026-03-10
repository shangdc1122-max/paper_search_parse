# 需求变更说明：从本地 Ollama 切换到免费 ModelScope API 方案

## 1. 变更背景

为降低本地算力依赖、简化部署与运维，项目决定：
- 放弃本地大模型推理（Ollama）
- 统一改为使用阿里云魔搭社区（ModelScope）免费 API

---

## 2. 需求变更摘要（Delta）

### 2.1 Provider 策略变更

**旧策略**
- 仅本地 Ollama 推理

**新策略**
- 仅使用 ModelScope 免费 API
- 禁止使用：
  - 本地 Ollama
  - OpenRouter
  - 其他收费云端模型

### 2.2 成本约束变更

新增硬性约束：
1. 推理调用必须使用免费额度内的 ModelScope 模型。
2. 配置中不得启用已知收费模型。
3. 免费额度耗尽时应直接失败并给出明确提示，不自动切换到收费模型。

### 2.3 路由/降级逻辑变更

路由策略：
1. 主 provider：`modelscope`
2. 不启用多 provider 降级（单 provider 模式）

约束：
- 不允许 fallback 到 Ollama/OpenRouter/其他云端 provider。
- 健康检查仅检查 ModelScope API。

---

## 3. 环境变量与配置变更

### 3.1 环境变量（新增/保留）

- `MODELSCOPE_API_KEY`（必需）
- `MODELSCOPE_API_BASE`（可选，默认以官方文档为准）
- `MODELSCOPE_MODEL`（可选，默认使用免费可用模型）

### 3.2 环境变量（废弃）

- `OLLAMA_HOST`
- `OLLAMA_MODEL`
- `OPENROUTER_API_KEY`
- `DEEPSEEK_API_KEY`
- `DASHSCOPE_API_KEY`

### 3.3 配置文件变更原则

目标配置文件：`backend/config/llm_providers.yaml`

要求：
1. `modelscope.enabled = true`
2. `ollama.enabled = false`
3. 其他云端 provider `enabled = false`
4. `default_provider = modelscope`（或单 provider router）

---

## 4. 功能与测试验收标准

### 4.1 功能验收

- ModelScope API 可用并通过健康检查。
- 全流程分析仅使用 ModelScope API 可完成。
- 不出现 Ollama/OpenRouter 等调用日志。

### 4.2 测试验收

- `test_provider_health_check()`：仅验证 ModelScope 健康状态。
- `test_router_selection()`：非必需（如保留路由则仅单 provider）。
- `test_deep_analysis_workflow()`：仅 ModelScope 模式可通过。
- 测试不依赖本地模型启动。

---

## 5. 风险与注意事项

1. 免费策略可能随平台政策变动，需定期复核。
2. 免费额度触顶时应有清晰报错与运维提示。
3. API key 必须仅保存在 `.env`，禁止提交到仓库。
4. 若服务有频率限制，需增加重试与退避策略。

---

## 6. 生效说明

- 生效日期：2026-03-10
- 变更类型：需求级变更（推理基础设施切换）
- 影响范围：LLM Provider、配置加载、E2E 测试、部署文档
