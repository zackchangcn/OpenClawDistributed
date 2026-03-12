# OpenClawDistributed

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-blue?style=flat-square&logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Docker-Ready-blue?style=flat-square&logo=docker" alt="Docker">
  <img src="https://img.shields.io/badge/Matrix-Protocol-purple?style=flat-square" alt="Matrix">
</p>

> 🤖 个人分布式 AI Agent 系统 — 通过手机/电脑上的 Element（Matrix 客户端）发送指令，云端负责接收消息和任务规划，本地 PC 负责实际执行。

---

## 📖 项目简介

OpenClawDistributed 是一个**个人分布式 AI Agent 系统**，让你可以通过任意 Matrix 客户端（如 Element）远程控制本地计算机执行各种任务。

### 核心特性

- 🌐 **远程控制** - 通过 Matrix 消息发送指令
- 🔒 **本地执行** - 文件和执行环境始终在本地，不上传云端
- 🧠 **智能规划** - LLM 自动生成任务执行计划
- 🛡️ **安全可靠** - 目录白名单、命令黑名单保护
- 📦 **Docker 部署** - 快速上手，开箱即用

---

## 🏗️ 系统架构

```
┌──────────────┐    Matrix     ┌─────────────────────┐   WSS    ┌─────────────────┐
│   用户        │ ───────────▶ │    云端 VPS         │ ──────▶ │   本地 PC       │
│ (Element)    │               │   (OpenClaw Cloud)  │          │ (OpenClaw Agent)│
└──────────────┘               └──────────────────────┘          └─────────────────┘
      │                            │                                  │
      │ 1. 发送消息               │                                  │
      │ ─────────────────────────▶│                                  │
      │                            │ 2. 解析意图 (Plan Service)       │
      │                            │ 3. 生成执行 Plan                │
      │   4. 返回Plan摘要         │                                  │
      │ <─────────────────────────│                                  │
      │                            │ 5. 下发Task                     │
      │ 6. 确认"confirm"          │ ──────────────────────────────▶  │
      │ ─────────────────────────▶│                                  │
      │                            │ 6. 执行任务                      │
      │                            │         (task_executor)         │
      │                            │                                  │
      │                            │ 7. 返回结果                      │
      │                            │ <──────────────────────────────  │
      │   8. 执行结果             │                                  │
      │ <──────────────────────────│                                  │
```

### 组件说明

| 组件 | 位置 | 说明 |
|------|------|------|
| Matrix Bot | cloud/ | 接收用户消息，响应命令 |
| Plan Service | cloud/ | LLM 意图理解，生成执行计划 |
| Task Manager | cloud/ | 任务下发与结果回收 |
| WebSocket Hub | cloud/ | 管理 Agent 连接 |
| WebSocket Client | local/ | 与云端保持连接 |
| Task Executor | local/ | 任务分发与执行 |
| Handlers | local/ | 具体任务执行者 (shell, file, git) |

---

## 🚀 快速开始

### 前置要求

- Python 3.11+
- Docker & Docker Compose (可选)
- Matrix 账户 (可选，用于远程控制)

### 方式一：Docker 部署（推荐）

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
LLM_API_KEY=sk-xxx  # OpenAI/Anthropic API Key (可选)
```

#### 3. 启动服务

```bash
# 启动云端 + 本地 (开发模式)
docker-compose -f docker-compose.dev.yml up -d

# 或分别启动
cd cloud && docker-compose up -d    # 云端
cd local && docker-compose up -d     # 本地
```

#### 4. 访问服务

- 云端 API: http://localhost:8000
- 本地 GUI: http://localhost:8080

---

### 方式二：本地开发运行

#### 1. 安装依赖

```bash
# 云端依赖
pip install -r cloud/bot/requirements.txt

# 本地依赖
pip install -r local/requirements.txt
```

#### 2. 配置

```bash
# 云端
cd cloud/bot
cp .env.example .env
# 编辑 .env 填入 AGENT_API_KEY

# 本地
# 编辑 local/config/config.yaml
```

#### 3. 启动服务

```powershell
# 终端1：启动云端
$env:AGENT_API_KEY="your_key"
python -m cloud.bot.src.main

# 终端2：启动本地
$env:PYTHONPATH="c:\path\to\OpenClawDistributed"
python -m local.src.main
```

---

## 📡 API 参考

### 健康检查

```bash
GET http://localhost:8000/health
```

响应：
```json
{
  "status": "ok",
  "agents": [
    {
      "name": "LocalAgent",
      "capabilities": ["shell.exec", "file.read", "file.write"],
      "last_seen": "2026-03-12T09:14:51Z",
      "cpu": 9.5,
      "mem": 53.6,
      "disk_free": 633.6
    }
  ]
}
```

### 执行任务

```bash
POST http://localhost:8000/task/execute
```

参数：
- `agent_name`: Agent 名称
- `task_type`: 任务类型 (shell.exec, file.read, file.write)
- `params`: 任务参数
- `description`: 任务描述
- `timeout_s`: 超时时间 (默认 300)

示例：

```bash
python -c "
import requests
r = requests.post(
    'http://localhost:8000/task/execute',
    params={
        'agent_name': 'LocalAgent',
        'task_type': 'shell.exec'
    },
    json={'command': 'echo hello world'}
)
print(r.json())
"
```

---

## 💬 Matrix Bot 命令

| 命令 | 说明 |
|------|------|
| `/exec <command>` | 直接执行 Shell 命令 |
| `/plan <task>` | 使用自然语言生成并执行计划 |
| `/agents` | 列出已连接的 Agent |
| `/help` | 显示帮助信息 |

### 使用示例

```
# 直接执行
/exec echo hello world

# 生成计划
/plan 列出我 projects 文件夹下的所有文件

# 自然语言 (需要配置 LLM_API_KEY)
帮我把 ~/projects 下的 js 文件格式化并提交 git
```

---

## ⚙️ 配置说明

### 本地配置 (local/config/config.yaml)

```yaml
cloud_ws_url: "ws://localhost:8000/ws/agent"  # 云端 WebSocket 地址
api_key: "your_api_key"                        # 与云端 AGENT_API_KEY 一致
agent_name: "MyPC"                            # Agent 名称
capabilities:
  - shell.exec        # 支持 Shell 执行
  - file.read         # 支持文件读取
  - file.write        # 支持文件写入

allowed_dirs:          # 允许访问的目录 (白名单)
  - ~/projects
  - ~/documents
```

### 云端配置 (cloud/.env)

```env
AGENT_API_KEY=your_secure_key        # Agent 认证密钥
REDIS_URL=redis://redis:6379         # Redis 地址
LLM_API_KEY=sk-xxx                    # LLM API Key (可选)
LLM_MODEL=claude-sonnet-4-6          # LLM 模型

# Matrix 配置 (可选)
MATRIX_HOMESERVER=https://matrix.example.com
MATRIX_BOT_USER=@openclaw-bot:matrix.example.com
MATRIX_BOT_PASSWORD=your_password
MATRIX_ROOM_ID=!roomId:matrix.example.com
```

---

## 🔐 安全特性

| 特性 | 说明 |
|------|------|
| 目录白名单 | Handler 强制校验，只能操作配置的目录 |
| 命令黑名单 | 拒绝 `rm -rf /`、`mkfs` 等危险命令 |
| API Key 认证 | 预配置 Key 比对 |
| 传输加密 | WSS (TLS) 加密 |
| 执行超时 | 默认 5 分钟超时 |

---

## 📁 项目结构

```
OpenClawDistributed/
│
├── cloud/                      # 云端服务
│   ├── bot/
│   │   ├── src/
│   │   │   ├── main.py        # 入口
│   │   │   ├── ws_hub.py     # WebSocket 管理
│   │   │   ├── task_manager.py
│   │   │   ├── matrix_bot.py
│   │   │   ├── plan_service.py
│   │   │   └── config.py
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── nginx/                 # 反向代理
│   └── docker-compose.yml
│
├── local/                      # 本地 Agent
│   ├── src/
│   │   ├── main.py
│   │   ├── ws_client.py
│   │   ├── task_executor.py
│   │   ├── heartbeat.py
│   │   ├── auth.py
│   │   ├── api_server.py
│   │   └── handlers/
│   │       ├── shell_handler.py
│   │       ├── file_handler.py
│   │       └── base_handler.py
│   ├── config/
│   ├── Dockerfile
│   └── requirements.txt
│
├── shared/                     # 共享代码
│   └── protocol/
│       ├── message_types.py
│       ├── task_types.py
│       └── schemas.py
│
├── docker-compose.dev.yml      # 开发环境
├── DEPLOYMENT.md               # 部署指南
└── README.md
```

---

## 🐛 故障排查

### Agent 无法连接

```bash
# 检查 API Key 是否匹配
# 云端: echo $AGENT_API_KEY
# 本地: config.yaml 中的 api_key
```

### 心跳失败

```bash
# 检查端口是否开放
# 云端默认 8000，本地需要能访问
```

### 任务执行失败

```bash
# 查看日志
# 云端: docker-compose logs -f bot
# 本地: python -m local.src.main --log-level DEBUG
```

---

## 📄 许可证

MIT License

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！
