# Real-Time Paper Reviewer 🔬

AI 论文助手 - 使用语义搜索和 GPU 加速的论文推荐系统

## 快速开始

### 1. 启动所有服务
```bash
./start.sh
```

### 2. 访问应用
打开浏览器访问：**http://localhost:5173**

### 3. 使用聊天界面
- 在输入框中输入研究方向或关键词（如 "transformer", "deep learning", "NLP"）
- 点击"发送"或按 Enter 键
- AI 助手会返回最相关的论文列表

### 4. 查看服务状态
```bash
./status.sh
```

### 5. 停止服务
```bash
./stop.sh
```

## 界面功能

### 聊天式交互
- ✅ 类似 ChatGPT 的对话界面
- ✅ 实时搜索论文
- ✅ 显示论文详情（标题、作者、摘要）
- ✅ 相关度评分
- ✅ PDF 链接

### 示例查询
试试这些关键词：
- `transformer`
- `deep learning`
- `computer vision`
- `NLP`
- `reinforcement learning`
- `GAN`
- `BERT`

## 技术栈

### 后端
- **FastAPI** - Web 框架
- **ChromaDB** - 向量数据库
- **SentenceTransformer** - 文本嵌入（all-MiniLM-L6-v2）
- **Apple MPS** - GPU 加速（2.6x 速度提升）

### 前端
- **React 19** - UI 框架
- **Ant Design** - UI 组件库
- **Vite** - 构建工具
- **TypeScript** - 类型安全

## API 接口

### 搜索论文
```bash
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "transformer attention mechanism",
    "top_k": 5
  }'
```

### 健康检查
```bash
curl http://localhost:8000/health
```

### API 文档
访问 http://localhost:8000/docs 查看完整 API 文档

## 目录结构

```
.
├── backend/               # 后端服务
│   ├── src/              # 源代码
│   │   ├── embedding/    # 向量嵌入
│   │   ├── web/          # API 路由
│   │   └── ...
│   ├── run_app.py        # 启动脚本
│   ├── seed_data.py      # 示例数据
│   └── chromadb_data/    # 向量数据库
├── frontend/             # 前端应用
│   ├── src/
│   │   ├── pages/        # 页面组件
│   │   ├── api/          # API 客户端
│   │   └── ...
│   └── package.json
├── start.sh              # 启动脚本 ✨
├── stop.sh               # 停止脚本
└── status.sh             # 状态检查
```

## 调试

### 查看后端日志
```bash
screen -r backend
# 按 Ctrl+A 然后 D 退出
```

### 查看前端日志
```bash
screen -r frontend
# 按 Ctrl+A 然后 D 退出
```

### 重启服务
```bash
./stop.sh
./start.sh
```

## 添加更多论文

编辑 `backend/seed_data.py` 添加新论文，然后运行：
```bash
cd backend
source ../.venv/bin/activate
python seed_data.py
```

## 性能优化

- ✅ 使用 Apple Metal (MPS) GPU 加速
- ✅ 批量编码提升效率
- ✅ ChromaDB 向量索引
- ✅ 余弦相似度搜索

## 故障排查

### 前端空白页面
```bash
# 检查服务是否启动
./status.sh

# 重启前端
screen -X -S frontend quit
screen -dmS frontend bash -c "cd frontend && pnpm dev"
```

### 后端连接失败
```bash
# 检查后端是否运行
curl http://localhost:8000/health

# 重启后端
./stop.sh
./start.sh
```

### 搜索无结果
```bash
# 重新添加示例数据
cd backend
python seed_data.py
```

## 下一步计划

- [ ] 添加用户画像功能
- [ ] 支持论文收藏
- [ ] 导出搜索结果
- [ ] 多语言支持
- [ ] 更多数据源集成

## 许可证

MIT
