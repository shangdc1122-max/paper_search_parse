# Paper Scheduler - 使用文档

## 概述

`PaperScheduler` 是一个基于 APScheduler 的后台调度器，用于管理：
- **论文爬取任务**：根据订阅的 schedule 配置定期爬取论文
- **邮件推送任务**：根据订阅的 email 配置定期发送论文摘要（待实现）

## 核心功能

### 1. 启动调度器

```python
from src.scheduler import GLOBAL_SCHEDULER

# 启动调度器（自动加载所有启用的订阅）
GLOBAL_SCHEDULER.start()
```

启动时会：
- 从数据库加载所有 `enabled=True` 的订阅
- 为每个订阅创建爬取任务和邮件任务
- 启动后台线程执行定时任务

### 2. 停止调度器

```python
# 优雅停止（等待当前任务完成）
GLOBAL_SCHEDULER.stop()
```

### 3. 重新加载任务

```python
# 订阅配置变更后调用此方法
GLOBAL_SCHEDULER.reload_jobs()
```

此方法会：
- 删除所有旧任务
- 重新加载数据库中的订阅
- 重新创建所有任务

### 4. 查看调度器状态

```python
status = GLOBAL_SCHEDULER.get_status()
# 返回示例：
# {
#     'running': True,
#     'total_jobs': 2,
#     'jobs': [
#         {
#             'id': 'crawl_0ca461fe-rf-steganography',
#             'name': 'Crawl: RF Steganography',
#             'next_run_time': '2026-02-19T08:00:00+08:00',
#             'trigger': "cron[hour='8', minute='0']"
#         },
#         {
#             'id': 'email_0ca461fe-rf-steganography',
#             'name': 'Email: RF Steganography',
#             'next_run_time': '2026-02-20T10:00:00+08:00',
#             'trigger': "cron[day_of_week='0', hour='10', minute='0']"
#         }
#     ]
# }
```

### 5. 手动触发爬取

```python
# 立即执行指定订阅的爬取任务（用于测试）
result = GLOBAL_SCHEDULER.trigger_crawl_now('subscription_id')
# 返回示例：
# {
#     'status': 'triggered',
#     'subscription_id': '0ca461fe-rf-steganography',
#     'subscription_name': 'RF Steganography',
#     'timestamp': '2026-02-18T14:14:03.006066Z'
# }
```

## 任务调度逻辑

### 爬取任务调度

根据订阅的 `schedule.frequency` 和 `schedule.time` 配置：

| Frequency | 说明 | CronTrigger 示例 |
|-----------|------|-----------------|
| `hourly` | 每小时执行 | `minute=0` (每小时的0分) |
| `daily` | 每天执行 | `hour=8, minute=0` (每天8:00) |
| `weekly` | 每周执行 | `day_of_week=0, hour=8, minute=0` (每周一8:00) |

**任务ID格式**：`crawl_{subscription_id}`

**执行函数**：`_execute_crawl(subscription_id)`
- 获取订阅配置
- 调用 `IngestService.ingest_arxiv()` 爬取 ArXiv
- 调用 `IngestService.ingest_github()` 爬取 GitHub（如果配置了）
- 记录结果到日志

### 邮件任务调度

根据订阅的 email 配置：

| Email Frequency | 说明 | CronTrigger 示例 |
|-----------------|------|-----------------|
| `daily` | 每天发送 | `hour=10, minute=0` |
| `weekly` | 每周发送 | `day_of_week=0, hour=10, minute=0` (周一) |
| `biweekly` | 每两周发送 | `day_of_week=0, hour=10, minute=0, week='*/2'` |
| `monthly` | 每月发送 | `day=1, hour=10, minute=0` (每月1号) |

**配置条件**：
- `schedule.email_enabled = True`
- `schedule.email_recipient` 不为空
- `schedule.email_frequency` 已设置

**任务ID格式**：`email_{subscription_id}`

**执行函数**：`_execute_email(subscription_id)`
- 获取订阅配置
- 调用 `EmailService.send_digest()` 发送邮件（待实现）

**邮件参数**：
- `email_day`: 0-6，0=周一（仅 weekly/biweekly 需要）
- `email_time`: HH:MM 格式，如 "10:00"
- `email_recipient`: 收件人邮箱

## 测试

运行测试脚本：

```bash
cd backend
python test_scheduler.py
```

测试覆盖：
1. ✅ 初始化调度器
2. ✅ 加载订阅配置
3. ✅ 启动调度器
4. ✅ 查看调度器状态
5. ✅ 手动触发爬取
6. ✅ 重新加载任务
7. ✅ 停止调度器

## 线程安全

所有公共方法使用 `threading.Lock` 保证线程安全：
- `start()`, `stop()`, `reload_jobs()` 互斥执行
- 可安全地从多个线程调用

## 日志记录

使用 `loguru` 记录所有关键操作：

```
2026-02-18 22:13:52 | INFO  | Starting paper scheduler...
2026-02-18 22:13:52 | INFO  | Found 1 enabled subscriptions
2026-02-18 22:13:52 | DEBUG | Scheduled crawl job: crawl_0ca461fe with frequency=daily
2026-02-18 22:13:52 | DEBUG | Email not enabled for subscription 0ca461fe
2026-02-18 22:13:52 | SUCCESS | Scheduler started with 1 jobs
```

## 异常处理

所有方法包含完整的异常处理：
- 任务调度失败不会影响其他订阅
- 任务执行失败会记录错误但不会停止调度器
- 所有异常都会记录到日志

## 下一步

- [ ] 实现 `EmailService` 集成
- [ ] 添加任务执行历史记录
- [ ] 添加任务失败重试机制
- [ ] 添加任务执行时间统计
- [ ] 支持暂停/恢复单个任务

## API 集成建议

在 FastAPI app 中集成调度器：

```python
# backend/src/web/app.py

from contextlib import asynccontextmanager
from fastapi import FastAPI
from src.scheduler import GLOBAL_SCHEDULER

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时启动调度器
    GLOBAL_SCHEDULER.start()
    yield
    # 关闭时停止调度器
    GLOBAL_SCHEDULER.stop()

def create_app():
    app = FastAPI(lifespan=lifespan)
    # ... 其他配置
    return app
```

在订阅 API 中触发重新加载：

```python
# backend/src/web/routes.py

@app.post("/subscriptions")
def create_subscription(data: dict):
    subscription = SubscriptionService.create_subscription(data)
    # 订阅创建后重新加载调度器
    GLOBAL_SCHEDULER.reload_jobs()
    return subscription

@app.put("/subscriptions/{id}")
def update_subscription(id: str, data: dict):
    subscription = SubscriptionService.update_subscription(id, data)
    # 订阅更新后重新加载调度器
    GLOBAL_SCHEDULER.reload_jobs()
    return subscription
```
