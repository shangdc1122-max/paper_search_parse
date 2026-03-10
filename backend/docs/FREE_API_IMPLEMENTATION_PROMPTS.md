# 免费 API 文档解读改造 - 分步实施 Prompts

> **文档说明**: 本文档包含完整的分步实施prompts，可直接复制给AI编程助手（如GitHub Copilot、Cursor、Claude等）来完成代码改造。
> 
> **前置条件**: 已阅读 [FREE_API_DOCUMENT_ANALYSIS_PLAN.md](./FREE_API_DOCUMENT_ANALYSIS_PLAN.md)
> 
> **使用方法**: 按顺序执行每个步骤的prompt，每完成一步验证无误后再进行下一步。

---

## Phase 1: 基础设施搭建（配置与抽象层）

### Step 1.1: 创建配置文件

**Prompt:**
```
请在 backend/config/ 目录下创建新文件 llm_providers.yaml，内容如下：

要求：
1. 定义路由器配置，包括降级顺序、重试次数、超时时间
2. 支持多个provider的配置：openrouter、gemini、groq、ollama
3. 每个provider包含：enabled状态、model名称、api_base、key环境变量名
4. 添加详细的YAML注释说明每个字段的作用

配置结构参考：
- default_provider: router
- router配置：fallback_order, max_retries, timeout_sec, backoff_sec, max_concurrency
- providers配置：每个provider的详细参数

请生成完整的配置文件内容。
```

---

### Step 1.2: 创建Provider抽象基类

**Prompt:**
```
请在 backend/src/llm_interface/ 目录下创建新文件夹 providers/，并创建基类文件 base.py。

要求：
1. 定义抽象基类 BaseProviderClient，使用 abc.ABC
2. 必须实现的抽象方法：
   - generate(prompt: str, max_tokens: int, temperature: float) -> str
   - health_check() -> bool
3. 添加通用属性：provider_name, model_name, api_key
4. 添加辅助方法：
   - _mask_api_key() 用于日志脱敏
   - _parse_response() 处理常见响应格式
5. 完整的类型注解和docstring

请生成完整的 base.py 代码。
```

---

### Step 1.3: 实现OpenRouter Provider

**Prompt:**
```
请在 backend/src/llm_interface/providers/ 目录下创建 openrouter_client.py。

要求：
1. 继承 BaseProviderClient
2. 实现与OpenRouter API的集成（兼容OpenAI格式）
3. API调用使用 requests 或 httpx 库
4. 实现完整的错误处理：
   - 401/403: 抛出 AuthenticationError
   - 429: 抛出 RateLimitError
   - 5xx: 抛出 ServerError
   - 超时: 抛出 TimeoutError
5. 支持从环境变量读取 OPENROUTER_API_KEY
6. 实现 health_check() 方法（调用简单的test prompt）
7. 添加详细的日志记录（loguru）

API endpoint: https://openrouter.ai/api/v1/chat/completions
请求格式参考OpenAI ChatCompletion API。

请生成完整的实现代码。
```

---

### Step 1.4: 创建LLM Router核心

**Prompt:**
```
请在 backend/src/llm_interface/ 目录下创建 router.py。

要求：
1. 创建 LLMRouter 类，实现智能路由逻辑
2. 初始化时从配置文件加载provider列表和路由策略
3. 核心方法 generate() 实现：
   - 按照 fallback_order 依次尝试provider
   - 捕获每个provider的异常，记录日志
   - 根据异常类型决定是否重试或切换
   - 实现指数退避重试（backoff_sec）
   - 超过 max_retries 后切换到下一个provider
4. 实现降级逻辑：
   - RateLimitError → 等待后重试 → 切换
   - AuthenticationError → 立即切换
   - TimeoutError → 重试 → 切换
   - ServerError → 重试 → 切换
5. 添加详细的metrics记录：
   - 每次调用的provider、耗时、token数
   - 失败次数、切换次数
6. 实现 health_check_all() 方法检查所有provider状态

请生成完整的 router.py 实现，包含完整的异常处理和日志。
```

---

### Step 1.5: 扩展配置加载器

**Prompt:**
```
请修改 backend/src/config/loader.py，添加对 llm_providers.yaml 的加载支持。

要求：
1. 添加新方法 load_llm_providers_config(config_path: str) -> dict
2. 验证配置文件格式的完整性（必需字段检查）
3. 从环境变量读取API keys并注入到返回的config dict中
4. 对敏感信息（API key）进行脱敏后记录日志
5. 如果配置文件不存在，返回默认配置（仅启用ollama）

请提供修改后的代码片段，说明在哪个位置添加新代码。
```

---

## Phase 2: Provider实现扩展

### Step 2.1: 实现Gemini Provider

**Prompt:**
```
请在 backend/src/llm_interface/providers/ 目录下创建 gemini_client.py。

要求：
1. 继承 BaseProviderClient
2. 使用 google-generativeai SDK 或 REST API
3. 实现与Gemini API的集成（使用 gemini-2.0-flash 模型）
4. 处理Gemini特有的响应格式
5. 实现完整的错误处理（映射到统一异常类型）
6. 支持从环境变量读取 GEMINI_API_KEY
7. 实现 health_check() 方法

API文档参考: https://ai.google.dev/docs

请生成完整的实现代码。
```

---

### Step 2.2: 实现Groq Provider

**Prompt:**
```
请在 backend/src/llm_interface/providers/ 目录下创建 groq_client.py。

要求：
1. 继承 BaseProviderClient
2. 使用 Groq API（兼容OpenAI格式）
3. 实现与Groq API的集成（使用 llama-3.3-70b-versatile 模型）
4. 处理Groq特有的限流规则（TPM/RPM限制）
5. 实现完整的错误处理
6. 支持从环境变量读取 GROQ_API_KEY
7. 实现 health_check() 方法

API endpoint: https://api.groq.com/openai/v1/chat/completions

请生成完整的实现代码。
```

---

### Step 2.3: 创建统一异常类

**Prompt:**
```
请在 backend/src/llm_interface/ 目录下创建 exceptions.py。

要求：
定义以下自定义异常类（继承自Exception）：
1. LLMProviderError (基类)
2. AuthenticationError (401/403)
3. RateLimitError (429)
4. ServerError (5xx)
5. TimeoutError (超时)
6. InvalidResponseError (响应格式错误)
7. ProviderUnavailableError (服务不可用)

每个异常类添加：
- provider_name 属性
- status_code 属性
- original_error 属性（保存原始异常）
- 自定义 __str__ 方法输出详细信息

请生成完整的异常定义代码。
```

---

## Phase 3: 业务逻辑改造

### Step 3.1: 改造DeepReaderEngine支持Router

**Prompt:**
```
请修改 backend/src/paper_analysis/deep_reader.py 的 DeepReaderEngine 类。

当前状态：
- 使用 OllamaClient 进行LLM推理
- 8个任务串行执行

改造要求：
1. 初始化方法改造：
   - 添加参数 use_router: bool = True
   - 如果 use_router=True，初始化 LLMRouter 替代 OllamaClient
   - 保持向后兼容（默认仍可使用OllamaClient）
2. 添加配置加载：
   - 从 backend/config/llm_providers.yaml 加载配置
   - 传递给 LLMRouter
3. 修改 analyze_paper() 方法：
   - 将8个任务从串行改为并发执行（使用 asyncio.Semaphore 限制并发数）
   - 并发上限从配置读取（max_concurrency）
   - 每个任务独立捕获异常，失败不影响其他任务
4. 添加性能指标记录：
   - 记录每个任务的执行时间
   - 记录使用的provider
   - 记录总耗时

请提供修改方案，包括：
- 需要修改的具体代码位置
- 完整的新增/修改代码
- import语句的变更
```

---

### Step 3.2: 添加并发任务执行逻辑

**Prompt:**
```
请为 backend/src/paper_analysis/deep_reader.py 创建辅助方法实现任务并发执行。

要求：
1. 创建私有方法 _execute_task_with_retry()：
   - 参数：task_id, prompt, max_retries
   - 调用 llm_client.generate()
   - 捕获异常并记录
   - 返回：{"task_id": ..., "result": ..., "success": bool, "error": ...}
2. 修改 analyze_paper() 使用 asyncio.gather() 并发执行任务：
   - 使用 asyncio.Semaphore(max_concurrency) 限制并发
   - 收集所有任务结果
   - 处理部分失败场景（至少5/8任务成功才继续）
3. 添加进度日志：
   - 任务开始/完成时输出日志
   - 显示当前进度 (3/8 completed)

请生成完整的方法实现代码。
```

---

### Step 3.3: 更新Ollama Client为Provider

**Prompt:**
```
请修改 backend/src/llm_interface/ollama_client.py，使其继承 BaseProviderClient 以保持接口一致性。

要求：
1. 导入并继承 BaseProviderClient
2. 确保 generate() 方法签名与基类一致
3. 实现 health_check() 方法：
   - 调用 ollama.list() 检查服务是否可用
   - 验证目标模型是否存在
4. 添加 provider_name = "ollama" 属性
5. 保持现有的所有功能不变（兼容性修改）

请提供修改后的完整代码或关键改动部分。
```

---

## Phase 4: 测试与验证

### Step 4.1: 创建Provider单元测试

**Prompt:**
```
请在 backend/tests/ 目录下创建 test_llm_providers.py。

要求：
测试用例包括：
1. test_openrouter_client_success: 测试正常调用
2. test_openrouter_client_auth_error: 测试无效key
3. test_openrouter_client_rate_limit: 测试限流场景（mock）
4. test_router_fallback: 测试Router降级逻辑
5. test_router_all_providers_fail: 测试所有provider失败场景
6. test_health_check_all: 测试健康检查功能

使用 pytest 和 unittest.mock 进行测试。
每个测试用例添加详细的docstring说明测试目的。

请生成完整的测试代码。
```

---

### Step 4.2: 扩展端到端测试

**Prompt:**
```
请修改 backend/scripts/test_phase1_e2e.py，添加新的测试用例。

新增测试：
1. test_provider_health_check()：
   - 检查所有配置的provider是否可用
   - 输出每个provider的健康状态
   - 至少有一个可用即通过
2. test_router_selection()：
   - 验证Router能正确选择可用provider
   - 验证降级逻辑（禁用第一provider后自动切换）
3. test_parallel_analysis_speed()：
   - 运行完整的8任务分析
   - 验证并发执行比串行快
   - 记录总耗时并与baseline（19分钟）对比
4. 修改 test_deep_analysis_workflow()：
   - 支持使用Router模式运行
   - 添加 --use-router 命令行参数
   - 输出使用的provider统计

请提供修改方案和新增的测试代码。
```

---

### Step 4.3: 创建集成测试脚本

**Prompt:**
```
请在 backend/scripts/ 目录下创建 test_api_providers.py，用于快速验证API provider配置。

要求：
1. 命令行工具，支持以下参数：
   - --provider: 指定测试哪个provider（或all）
   - --prompt: 自定义测试prompt（默认："What is 1+1?"）
2. 功能：
   - 读取配置文件
   - 对指定provider执行health check
   - 执行一次简单的generate调用
   - 输出结果和性能指标（耗时、token数）
3. 支持环境变量配置：
   - 自动检查对应的API key是否设置
   - 未设置时给出友好提示
4. 彩色输出（使用rich或colorama）

请生成完整的脚本代码。
```

---

## Phase 5: 配置与文档

### Step 5.1: 创建环境变量模板

**Prompt:**
```
请在 backend/ 目录下创建 .env.example 文件。

要求：
1. 列出所有需要的API key环境变量：
   - OPENROUTER_API_KEY
   - GEMINI_API_KEY
   - GROQ_API_KEY
2. 添加详细注释说明：
   - 每个key的获取方式（附上注册链接）
   - 免费额度说明
   - 可选/必需标注
3. 添加其他相关配置：
   - LLM_PROVIDER_CONFIG_PATH（可选，指定配置文件路径）
   - LLM_DEFAULT_PROVIDER（可选，指定默认provider）

请生成完整的 .env.example 内容。
```

---

### Step 5.2: 更新README文档

**Prompt:**
```
请修改 backend/README.md，添加关于免费API集成的说明。

新增章节内容：
1. "LLM Provider配置"章节：
   - 支持的provider列表
   - 配置文件位置和格式说明
   - 环境变量设置方法
2. "快速开始"章节更新：
   - 添加API key设置步骤
   - 添加provider健康检查命令
3. "性能对比"章节：
   - 对比本地模型vs免费API的耗时
   - 列出各provider的特点和限制
4. "故障排除"章节：
   - 常见错误和解决方法
   - API限流处理说明
   - 降级机制说明

请生成需要添加的markdown内容。
```

---

### Step 5.3: 创建快速部署脚本

**Prompt:**
```
请在 backend/scripts/ 目录下创建 setup_api_providers.sh。

要求：
1. 检查必需的依赖包（requests/httpx/google-generativeai）
2. 引导用户设置API keys：
   - 交互式输入或读取.env文件
   - 验证key格式（基本检查）
3. 测试每个配置的provider：
   - 调用 test_api_providers.py
   - 输出测试结果摘要
4. 生成配置报告：
   - 可用的provider列表
   - 推荐的配置方案
5. 兼容macOS/Linux

请生成完整的bash脚本。
```

---

## Phase 6: 性能优化与监控

### Step 6.1: 添加性能监控

**Prompt:**
```
请在 backend/src/llm_interface/ 目录下创建 metrics.py。

要求：
1. 创建 LLMMetrics 类用于记录指标：
   - 每次调用的provider、模型、耗时
   - token使用量（input/output）
   - 成功/失败次数
   - 降级触发次数
2. 实现方法：
   - record_call(): 记录单次调用
   - get_summary(): 获取统计摘要
   - export_json(): 导出为JSON格式
   - reset(): 重置统计
3. 线程安全实现（使用threading.Lock）
4. 支持持久化到文件（可选）

请生成完整的实现代码。
```

---

### Step 6.2: 集成metrics到Router

**Prompt:**
```
请修改 backend/src/llm_interface/router.py，集成metrics记录功能。

要求：
1. 在 LLMRouter 初始化时创建 LLMMetrics 实例
2. 在 generate() 方法中记录：
   - 调用开始时间
   - 使用的provider
   - 调用结果（成功/失败）
   - 耗时和token数
   - 是否发生降级
3. 添加 get_metrics() 方法返回统计信息
4. 在析构或显式调用时可导出metrics到日志

请提供修改的具体代码位置和内容。
```

---

### Step 6.3: 创建性能监控Dashboard

**Prompt:**
```
请在 backend/scripts/ 目录下创建 analyze_llm_metrics.py。

要求：
1. 读取metrics JSON文件
2. 生成分析报告：
   - 各provider使用统计（次数、成功率）
   - 平均响应时间对比
   - token消耗统计
   - 降级事件时间线
3. 可视化（可选，使用matplotlib）：
   - provider响应时间分布图
   - 成功率对比柱状图
4. 支持命令行参数指定时间范围

请生成完整的脚本代码。
```

---

## 验证清单

完成所有步骤后，按以下清单验证：

### ✅ 功能验证
- [ ] 至少一个免费provider配置成功并可用
- [ ] Router能正确选择和切换provider
- [ ] 降级逻辑在主provider失败时正常工作
- [ ] 并发执行8个任务成功
- [ ] 总耗时较baseline（19分钟）显著降低

### ✅ 测试验证
- [ ] 所有单元测试通过
- [ ] 端到端测试通过（4/4）
- [ ] 集成测试覆盖主要场景
- [ ] 错误场景测试通过（无key、限流、超时）

### ✅ 代码质量
- [ ] 所有新文件包含完整类型注解
- [ ] 关键方法有docstring
- [ ] 日志记录完善且脱敏
- [ ] 异常处理完整

### ✅ 文档完整性
- [ ] README更新完成
- [ ] .env.example包含所有必需变量
- [ ] 配置文件有详细注释
- [ ] 有故障排除指南

---

## 附录：完整的执行顺序

**推荐执行顺序**（复制以下prompt序号依次执行）：

```
Phase 1: 基础设施
1.1 → 1.2 → 1.3 → 2.3 → 1.4 → 1.5

Phase 2: Provider扩展
2.1 → 2.2

Phase 3: 业务改造
3.3 → 3.1 → 3.2

Phase 4: 测试
4.1 → 4.2 → 4.3

Phase 5: 配置
5.1 → 5.2 → 5.3

Phase 6: 监控（可选）
6.1 → 6.2 → 6.3
```

**最小可用路径**（快速验证）：
```
1.1 → 1.2 → 1.3 → 2.3 → 1.4 → 3.3 → 3.1 → 4.3 → 5.1
```

---

## 使用建议

1. **每完成一步立即验证**：不要等到全部完成才测试
2. **保存中间状态**：使用git commit保存每个步骤的代码
3. **优先实现一个provider**：先完成OpenRouter或Groq，验证通过后再扩展
4. **并发改造可后置**：先保持串行执行，确保路由逻辑正确后再改并发
5. **日志是关键**：每步都添加详细日志，便于调试

---

**文档版本**: v1.0  
**更新日期**: 2026-03-09  
**适用场景**: 从本地Ollama推理迁移到免费API + 本地兜底的混合架构
