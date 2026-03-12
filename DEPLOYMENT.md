# OpenClawDistributed 部署调试指南

## 环境准备

### 依赖要求
- Python 3.11+
- Docker & Docker Compose
- Node.js 18+ (可选，用于前端开发)

---

## 本地开发调试

### 方式一：直接运行（推荐开发调试）

#### 1. 安装依赖

```bash
# 云端依赖
cd cloud/bot
pip install -r requirements.txt

# 本地依赖
cd local
pip install -r requirements.txt
```

#### 2. 配置环境变量

```bash
# 云端配置
cd cloud/bot
copy src\.env.example .env
# 编辑 .env 填入必要的环境变量
```

#### 3. 启动云端服务

```powershell
# 终端1：启动云端 Bot
cd cloud/bot/src
$env:AGENT_API_KEY="test_key_123"
python -m cloud.bot.src.main
```

#### 4. 启动本地 Agent

```powershell
# 终端2：启动本地 Agent
cd local
# 编辑 config/config.yaml 确保配置正确
python -m local.src.main
```

#### 5. 测试连接

访问 http://localhost:8080 查看 Web GUI 状态。

---

### 方式二：Docker Compose（接近生产环境）

#### 1. 启动本地开发环境

```bash
cd local
docker-compose -f docker-compose.local.yml up --build
```

#### 2. 访问服务

- Web GUI: http://localhost:8080
- API: http://localhost:8080/api/status

---

## 生产环境部署

### 云端部署（VPS）

#### 1. 克隆项目

```bash
git clone <repo-url>
cd OpenClawDistributed
```

#### 2. 配置环境变量

```bash
cd cloud
cp .env.example .env
nano .env
```

必需配置：
```env
AGENT_API_KEY=your_secure_random_key_32chars
LLM_API_KEY=sk-xxx  # OpenAI/Anthropic API Key
MATRIX_HOMESERVER=https://matrix.example.com
MATRIX_BOT_USER=@openclaw-bot:matrix.example.com
MATRIX_BOT_PASSWORD=your_bot_password
MATRIX_ROOM_ID=!roomId:matrix.example.com
```

#### 3. 启动服务

```bash
docker-compose up -d
```

#### 4. 检查服务状态

```bash
docker-compose ps
docker-compose logs -f bot
```

### 本地部署

```bash
cd local
docker-compose -f docker-compose.local.yml up -d
```

访问 http://localhost:8080 进行首次配置。

---

## Matrix Bot 配置

### 创建 Bot 用户

1. 在 Matrix 服务器上注册新用户：
   ```bash
   # 使用 Hydrogen 或 Element 注册
   # 或者使用 register.py 脚本
   ```

2. 获取 Room ID：
   - 在 Element 中创建或加入一个房间
   - 点击房间设置 → Advanced → Room ID

3. 配置环境变量：
   ```env
   MATRIX_HOMESERVER=https://matrix.example.com
   MATRIX_BOT_USER=@openclaw-bot:matrix.example.com
   MATRIX_BOT_PASSWORD=your_password
   MATRIX_ROOM_ID=!xxxxx:matrix.example.com
   ```

---

## 调试技巧

### 1. 查看日志

```bash
# 本地 Agent 日志
cd local
python -m local.src.main --log-level DEBUG

# 云端 Bot 日志
docker-compose logs -f bot

# 查看实时日志
tail -f logs/agent.log
```

### 2. WebSocket 调试

使用 WebSocket 测试工具（如 Postman、websocat）测试连接：

```bash
# 测试 WebSocket 连接
wscat -c ws://localhost:8000/ws/agent

# 发送注册消息
{"msg_type":"REGISTER","payload":{"api_key":"test_key_123","agent_name":"TestAgent","capabilities":["shell.exec"]}}
```

### 3. API 测试

```bash
# 测试健康检查
curl http://localhost:8000/health

# 测试任务执行
curl -X POST http://localhost:8000/task/execute \
  -H "Content-Type: application/json" \
  -d '{
    "agent_name": "TestAgent",
    "task_type": "shell.exec",
    "params": {"command": "echo hello"}
  }'
```

### 4. 常见问题排查

| 问题 | 可能原因 | 解决方法 |
|-----|---------|---------|
| Agent 无法连接 | API Key 不匹配 | 检查 cloud .env 和 local config.yaml 的 API Key |
| 心跳失败 | 网络不通/防火墙 | 检查 8000 端口是否开放 |
| Matrix Bot 不响应 | 未配置或登录失败 | 检查 Matrix 凭据是否正确 |
| 任务执行失败 | Handler 未注册 | 检查 handlers 是否正确加载 |

### 5. 调试模式

```python
# 启用详细日志
import logging
logging.basicConfig(level=logging.DEBUG)
```

---

## 测试清单

- [ ] 云端 Bot 启动成功
- [ ] 本地 Agent 连接成功
- [ ] 心跳正常
- [ ] /exec 命令执行成功
- [ ] /plan 命令生成 Plan 成功
- [ ] 文件读写功能正常
- [ ] Web GUI 可访问
- [ ] Matrix Bot 可收发消息
