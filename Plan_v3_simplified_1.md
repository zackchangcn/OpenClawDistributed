# OpenClawDistributed — 实现计划（单用户精简版）

## Context

构建一个**个人分布式 AI Agent 系统**：通过手机/电脑上的 Element（Matrix 客户端）发送指令，云端 VPS 负责接收消息和任务规划，本地 PC 上的 Agent 负责实际执行。

**使用场景**：
- 一个用户（你自己）
- 一台云端 VPS（Manager 角色）
- 一台本地 PC（Worker 角色）

**核心原则**：
- 文件和执行环境始终在本地，不上传云端
- 云端只做消息接收、意图理解、Plan 生成、任务分发
- 本地 Agent 通过 Docker 镜像部署，Web GUI 配置，30 秒上手

---

## 架构

```
你 (Element / 任意 Matrix 客户端)
  │  Matrix 协议 (HTTPS)
  ▼
┌───────────────────────────────────────────┐
│            云端 VPS (Docker Compose)       │
│                                           │
│  ┌───────┐   ┌────────────┐   ┌───────┐  │
│  │ Nginx │──▶│  Bot Core  │◀─▶│ Redis │  │
│  │ TLS   │   │            │   │       │  │
│  └───────┘   │ matrix_bot │   └───────┘  │
│      │       │ plan_svc   │              │
│      │       │ ws_hub     │              │
│  ┌───┴───┐   │ task_mgr   │              │
│  │Tuwunel│   └─────┬──────┘              │
│  │Matrix │         │                     │
│  │Server │         │                     │
│  └───────┘         │                     │
└────────────────────┼─────────────────────┘
                     │ WSS (本地主动外联)
                     ▼
┌───────────────────────────────────────────┐
│           你的 PC (Docker 容器)            │
│                                           │
│  ┌──────────────┐    ┌────────────────┐   │
│  │  Web GUI     │    │  Agent Core    │   │
│  │  :8080       │◀──▶│  ws_client     │   │
│  │  配置/监控    │    │  task_executor │   │
│  └──────────────┘    │  heartbeat     │   │
│                      └───────┬────────┘   │
│                     ┌────────┼────────┐   │
│                     ▼        ▼        ▼   │
│                  file     shell      ai   │
│                 handler   handler   handler│
│                              ▼            │
│                         你的本地文件       │
│                    (永远不离开这台电脑)     │
└───────────────────────────────────────────┘
```

---

## 使用流程

```
1. 你在 Element 发消息：
   "帮我把 ~/projects/web 下的 js 文件格式化并提交 git"

2. 云端 Bot 收到 → 调用 LLM 生成 Plan：
   Step 1: shell.exec → find ~/projects/web -name "*.js"
   Step 2: shell.exec → npx prettier --write <文件列表>
   Step 3: shell.exec → cd ~/projects/web && git add . && git commit -m "format"

3. Bot 回复你 Plan 摘要：
   "📋 执行计划（3步）：列出JS文件 → 格式化 → Git提交"
   "⚠️ 涉及 git commit，确认执行？"

4. 你回复 "确认"

5. 云端通过 WebSocket 逐步下发 Task → 本地 Agent 执行

6. 执行完毕，Bot 回复：
   "✅ 完成！格式化了 8 个文件，已提交 commit abc1234"
```

---

## 目录结构

```
OpenClawDistributed/
│
├── cloud/                              # ═══ 云端 ═══
│   ├── docker-compose.yml              # Nginx + Tuwunel + Bot + Redis
│   ├── .env.example
│   │
│   ├── nginx/
│   │   ├── nginx.conf
│   │   └── conf.d/
│   │       ├── matrix.conf             # Matrix 服务反代
│   │       └── ws.conf                 # WebSocket 反代 /ws/agent
│   │
│   ├── bot/                            # ★ 云端唯一业务服务
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── src/
│   │       ├── main.py                 # 启动入口
│   │       ├── matrix_bot.py           # Matrix 消息收发 (matrix-nio)
│   │       ├── plan_service.py         # LLM 意图解析 + Plan 生成
│   │       ├── ws_hub.py               # WebSocket 服务端（管理 Agent 连接）
│   │       ├── task_manager.py         # 任务生命周期管理
│   │       ├── confirmation.py         # 高风险操作确认流程
│   │       └── config.py               # 配置加载
│   │
│   ├── tuwunel/                        # Matrix 服务器配置
│   │   └── tuwunel.toml.tmpl
│   │
│   └── shared/
│       └── redis_client.py
│
├── local/                              # ═══ 本地 Agent ═══
│   ├── Dockerfile                      # 多阶段构建 (GUI + Python)
│   ├── docker-compose.local.yml
│   ├── requirements.txt
│   │
│   ├── gui/                            # Web GUI (Vue3 / React)
│   │   ├── package.json
│   │   └── src/
│   │       ├── views/
│   │       │   ├── SetupWizard.vue     # 首次配置向导
│   │       │   ├── Dashboard.vue       # 运行状态 + 实时日志
│   │       │   ├── TaskHistory.vue     # 历史任务记录
│   │       │   └── Settings.vue        # Agent 设置
│   │       └── api/
│   │           └── agent_api.js
│   │
│   ├── config/
│   │   └── config.yaml.example
│   │
│   └── src/
│       ├── main.py                     # 启动 Agent + 内嵌 HTTP 服务
│       ├── agent_core.py               # Agent 生命周期
│       ├── ws_client.py                # ★ WebSocket 客户端 (自动重连)
│       ├── task_executor.py            # 接收 Task → 分发 Handler → 回传结果
│       ├── heartbeat.py                # 30s 心跳
│       ├── auth.py                     # API Key 管理
│       ├── api_server.py               # GUI 后端 REST API
│       ├── config_manager.py           # YAML 配置读写
│       │
│       └── handlers/                   # 任务处理插件
│           ├── base_handler.py         # 抽象基类
│           ├── registry.py             # 自动发现注册
│           ├── file_handler.py         # 文件读写 (白名单目录)
│           ├── shell_handler.py        # Shell 命令 (可配黑名单)
│           ├── code_executor.py        # 代码执行 (超时+资源限制)
│           ├── ai_tool_handler.py      # 调用 LLM API
│           ├── git_handler.py          # Git 操作
│           └── custom/                 # 用户自定义扩展
│               └── example_handler.py
│
├── shared/                             # ═══ 云端和本地共享 ═══
│   └── protocol/
│       ├── message_types.py            # WebSocket 消息类型枚举
│       ├── task_types.py               # 任务类型枚举
│       └── schemas.py                  # JSON 消息格式定义
│
├── tools/
│   ├── generate_api_key.py             # 生成 Agent API Key
│   └── test_connection.py              # 连通性测试
│
├── scripts/
│   ├── cloud_setup.sh                  # 云端一键初始化 (含 TLS)
│   ├── install.sh                      # 本地 Linux/Mac 安装
│   └── install.ps1                     # 本地 Windows 安装
│
└── README.md
```

---

## Docker Compose 服务

### 云端 (4 个容器)

| 服务 | 镜像 | 端口 | 说明 |
|---|---|---|---|
| nginx | nginx:alpine | 80, 443 | TLS 终止，反代所有流量 |
| tuwunel | ghcr.io/matrix-org/tuwunel | 内部 | Matrix 服务器 |
| bot | 自建 | 内部 (via nginx `/ws/agent`) | Bot + Plan + 调度 |
| redis | redis:7-alpine | 内部 | 任务队列 + 状态 |

### 本地 (1 个容器)

```bash
docker run -d \
  --name openclaw-agent \
  -p 8080:8080 \
  -v ~/openclaw-workspace:/workspace \
  -v ~/openclaw-data:/app/data \
  openclaw/local-agent:latest
```

浏览器打开 `http://localhost:8080` → 配置向导 → 填入云端地址和 API Key → 完成。

---

## 通信协议

### WebSocket 消息格式

```json
{
  "msg_id":    "uuid-v4",
  "msg_type":  "TASK_ASSIGN",
  "timestamp": "2026-03-10T15:30:00Z",
  "payload":   { ... }
}
```

> 单用户场景下去掉了 HMAC 签名和 version 字段。
> 传输层安全靠 WSS (TLS) 保证，认证靠 API Key。

### 消息类型

| msg_type | 方向 | 说明 |
|---|---|---|
| `REGISTER` | Agent → Cloud | 注册，含 agent_name + capabilities |
| `REGISTER_ACK` | Cloud → Agent | 确认注册成功 |
| `HEARTBEAT` | Agent → Cloud | 每 30s，含 cpu/mem/disk 指标 |
| `HEARTBEAT_ACK` | Cloud → Agent | 心跳响应 |
| `TASK_ASSIGN` | Cloud → Agent | 分配任务 |
| `TASK_ACCEPTED` | Agent → Cloud | 确认接收 |
| `TASK_PROGRESS` | Agent → Cloud | 进度更新 |
| `TASK_RESULT` | Agent → Cloud | 执行结果（文件仅返回元数据） |
| `TASK_ERROR` | Agent → Cloud | 执行失败 |
| `TASK_CANCEL` | Cloud → Agent | 取消任务 |

### 认证流程

```
Agent 启动
  → WSS 连接 wss://your-server.com/ws/agent
  → 发送 REGISTER { api_key: "预配置的Key", agent_name: "我的PC" }
  → 云端验证 Key → 返回 REGISTER_ACK
  → 开始心跳循环
```

不需要 JWT。API Key 在本地 GUI 中配置，云端 .env 中配对。

---

## Plan 结构

```json
{
  "plan_id": "plan-001",
  "intent": "格式化JS文件并提交git",
  "confirm_required": true,
  "steps": [
    {
      "step_id": 1,
      "task_type": "shell.exec",
      "params": { "command": "find ~/projects/web -name '*.js'" },
      "description": "查找所有 JS 文件"
    },
    {
      "step_id": 2,
      "task_type": "shell.exec",
      "params": { "command": "npx prettier --write $step1_files" },
      "depends_on": [1],
      "description": "格式化"
    },
    {
      "step_id": 3,
      "task_type": "shell.exec",
      "params": {
        "command": "cd ~/projects/web && git add . && git commit -m 'format js'"
      },
      "depends_on": [2],
      "description": "Git 提交"
    }
  ]
}
```

### 确认策略

简单两档，在 Plan 生成时由 LLM 判断：

| 类型 | 示例 | 策略 |
|---|---|---|
| 只读/低风险 | 列目录、读文件、查 git log | 自动执行，直接回结果 |
| 写入/高风险 | 删文件、git push、执行脚本、修改配置 | Element 中发 Plan 摘要 → 等你回复"确认" |

---

## 本地 GUI

### 配置向导（首次启动）

```
┌──────────────────────────────────────────┐
│       OpenClaw Agent — 初始配置          │
│                                          │
│  云端地址: [wss://my-vps.com/ws/agent ]  │
│  API Key:  [**********************     ] │
│  [测试连接]  ✅ 连接成功                  │
│                                          │
│  Agent 名称: [我的PC                   ] │
│                                          │
│  工作目录:                               │
│  [+ 添加目录]                            │
│  📁 ~/projects     [读写]               │
│  📁 ~/documents    [只读]               │
│                                          │
│  [保存并启动 Agent]                      │
└──────────────────────────────────────────┘
```

### Dashboard（日常使用）

```
┌──────────────────────────────────────────┐
│  状态: 🟢 已连接 (my-vps.com)           │
│  运行时间: 3h 22m    心跳: 正常          │
│  CPU: 12%  内存: 38%  磁盘: 156GB 可用  │
│                                          │
│  最近任务:                               │
│  ✅ 14:30  shell.exec  "ls ~/projects"  │
│  ✅ 14:28  file.read   "README.md"      │
│  ❌ 14:15  shell.exec  超时             │
│                                          │
│  [查看全部历史]  [设置]                  │
└──────────────────────────────────────────┘
```

---

## 关键文件

| 文件 | 重要性 | 说明 |
|---|---|---|
| `shared/protocol/schemas.py` | ★★★ | 全局消息契约，所有开发的起点 |
| `cloud/bot/src/ws_hub.py` | ★★★ | 云端管理 Agent 连接 |
| `cloud/bot/src/task_manager.py` | ★★★ | 任务下发 + 等结果 + 回复用户 |
| `local/src/ws_client.py` | ★★★ | 本地唯一通信通道 |
| `cloud/bot/src/matrix_bot.py` | ★★☆ | IM 消息收发 |
| `cloud/bot/src/plan_service.py` | ★★☆ | LLM 意图理解 + Plan 生成 |
| `local/src/task_executor.py` | ★★☆ | 任务分发到 Handler |
| `local/src/handlers/base_handler.py` | ★★☆ | Handler 扩展基类 |
| `local/src/api_server.py` | ★☆☆ | GUI 后端 |
| `cloud/docker-compose.yml` | ★☆☆ | 云端基础设施 |

---

## 故障处理

| 场景 | 处理 |
|---|---|
| Agent 断线 | Agent 自动重连 (指数退避: 1s→2s→4s→...→60s 封顶)；云端标记 offline，新任务排队等待 |
| Agent 重连 | 自动重新 REGISTER；队列中等待的任务立即下发 |
| 任务执行超时 | Handler 默认 5 分钟超时；超时后返回 TASK_ERROR，Bot 通知你 |
| 任务执行失败 | Bot 在 Element 中告知失败原因；不自动重试，等你决定 |
| VPS 重启 | Redis 持久化保留状态；Bot 服务自动启动；Agent 自动重连 |
| LLM API 不可用 | Plan Service 降级：提示"AI 规划暂不可用，请直接输入命令" |

---

## 安全设计

| 层面 | 措施 |
|---|---|
| 传输加密 | Nginx 强制 TLS 1.3，WSS 加密 |
| 身份认证 | 预配置 API Key 比对 |
| 目录白名单 | Handler 强制校验，只能操作配置的目录 |
| 命令黑名单 | shell_handler 拒绝 `rm -rf /`、`mkfs` 等危险命令 |
| 执行隔离 | code_executor 在子进程运行，设超时 + 内存限制 |
| 高风险确认 | 涉及写入/删除的 Plan 必须你在 Element 中确认 |

---

## 实现计划

### Phase 1 — 通信骨架 (第1周)

**目标**：Agent 连上云端，心跳正常

**任务**：
- `shared/protocol/` — 定义 schemas.py、message_types.py、task_types.py
- `cloud/bot/src/ws_hub.py` — WebSocket 服务端，接受连接、验证 API Key、收发消息
- `local/src/ws_client.py` — WebSocket 客户端，自动重连 + 指数退避
- `local/src/heartbeat.py` — 30s 心跳发送
- `local/src/auth.py` — 从 config.yaml 加载 API Key

**验收**：
```bash
# 云端启动 ws_hub（可先单独跑，不需要完整 Docker Compose）
python cloud/bot/src/main.py

# 本地启动 Agent
python local/src/main.py --config config.yaml

# 预期日志：
# [Cloud] Agent "我的PC" registered
# [Cloud] Heartbeat received from "我的PC", cpu=12%, mem=38%
# [Local] Connected to wss://xxx, registered OK
```

---

### Phase 2 — 任务端到端 (第2周)

**目标**：手动推任务 → Agent 执行 → 结果回传

**任务**：
- `cloud/bot/src/task_manager.py` — 任务创建、下发、状态跟踪
- `local/src/task_executor.py` — 接收 TASK_ASSIGN → 匹配 Handler → 执行 → 返回 TASK_RESULT
- `local/src/handlers/shell_handler.py` — 执行 Shell 命令（先实现这一个）
- `local/src/handlers/base_handler.py` — Handler 基类
- `local/src/handlers/registry.py` — Handler 自动发现

**验收**：
```bash
# 通过 Redis 手动推一个任务
redis-cli PUBLISH task:new '{"task_type":"shell.exec","params":{"command":"echo hello"}}'

# 预期：
# [Cloud] Task task-001 assigned to "我的PC"
# [Local] Executing shell.exec: echo hello
# [Local] Task task-001 completed: "hello"
# [Cloud] Task task-001 result received: "hello"
```

---

### Phase 3 — Matrix Bot 接入 (第3周)

**目标**：Element 发消息 → Bot 响应 → 本地执行 → 结果回聊天

**任务**：
- `cloud/bot/src/matrix_bot.py` — matrix-nio 封装，监听消息、发送回复
- `cloud/docker-compose.yml` — 编排 Nginx + Tuwunel + Bot + Redis
- `cloud/nginx/` — 反代配置
- `cloud/tuwunel/` — Matrix 服务器配置
- 串联：matrix_bot 收到消息 → 直接创建 Task → ws_hub 下发 → 结果回复到聊天

**验收**：
```
# 打开 Element，找到 Bot
你: /exec echo "hello world"
Bot: ✅ hello world

你: /exec ls ~/projects
Bot: ✅ 文件列表:
     README.md
     src/
     package.json
```

> 这个阶段先用 `/exec` 前缀命令直接透传，不经过 LLM。

---

### Phase 4 — Plan Service + 自然语言 (第4周)

**目标**：自然语言 → LLM 生成 Plan → 确认 → 执行 → 结果

**任务**：
- `cloud/bot/src/plan_service.py` — 调用 LLM 将自然语言转为 Plan
- `cloud/bot/src/confirmation.py` — Element 中的确认交互
- `local/src/handlers/file_handler.py` — 文件读写（白名单校验）
- `local/src/handlers/git_handler.py` — Git 操作
- Plan 执行引擎：管理 step 依赖，逐步下发

**验收**：
```
你: 帮我看看 ~/projects/app 下有什么文件
Bot: 📁 文件列表 (12 项):
     src/ tests/ README.md package.json ...

你: 帮我把 README.md 的标题改成 "My App"
Bot: 📋 Plan: 读取 README.md → 修改标题 → 写回文件
     ⚠️ 涉及文件写入，确认执行？
你: 确认
Bot: ✅ README.md 标题已修改为 "My App"
```

---

### Phase 5 — 本地 GUI + Docker 镜像 (第5周)

**目标**：docker run → 浏览器配置 → 正常工作

**任务**：
- `local/gui/` — Web GUI (配置向导 + Dashboard + 任务历史)
- `local/src/api_server.py` — REST API（状态、配置、任务查询）
- `local/Dockerfile` — 多阶段构建（Node 构建 GUI + Python 运行环境）
- `local/src/config_manager.py` — YAML 配置热重载
- `scripts/cloud_setup.sh` — 云端一键初始化

**验收**：
```bash
# 本地一条命令启动
docker run -d --name agent -p 8080:8080 \
  -v ~/workspace:/workspace openclaw/local-agent:latest

# 浏览器打开 http://localhost:8080
# → 配置向导 → 填入云端地址 + API Key → 测试连接 → 保存
# → 跳转 Dashboard，显示 "🟢 已连接"

# Element 中发消息，正常工作
```

---

### Phase 6 — 打磨加固 (第6周)

**目标**：日常稳定可用

**任务**：
- 断线重连优化，连接状态在 GUI 实时显示
- shell_handler 命令黑名单
- file_handler 目录白名单强制校验
- code_executor 子进程超时 + 内存限制
- Nginx TLS 配置 + Let's Encrypt 自动续签
- `tools/test_connection.py` 连通性测试工具
- README 文档

**验收**：
```bash
# 云端
cd cloud && docker compose up -d
docker compose ps  # 所有 State = Up

# 本地
docker run ... openclaw/local-agent:latest
# 浏览器配置完成

# Element 端到端
你: 帮我列出 ~/projects 下的所有 git 仓库
Bot: 📋 Plan: 扫描目录 → 过滤 .git 文件夹
     (只读操作，自动执行)
Bot: ✅ 找到 5 个仓库:
     ~/projects/app (main, 3 commits ahead)
     ~/projects/api (develop, clean)
     ...

# 断网恢复测试
# 拔掉网线 → GUI 显示 "🔴 已断开"
# 插回网线 → 自动重连 → GUI 显示 "🟢 已连接"
```

---

## 实现进度追踪

- [ ] Phase 1：通信骨架（协议 + WebSocket + 心跳）
- [ ] Phase 2：任务端到端（Task 下发 + Handler 执行 + 结果回传）
- [ ] Phase 3：Matrix Bot 接入（Element 发消息 → 执行 → 回复）
- [ ] Phase 4：Plan Service（自然语言 → LLM Plan → 确认 → 执行）
- [ ] Phase 5：本地 GUI + Docker 镜像
- [ ] Phase 6：安全加固 + 稳定性打磨

---

## 未来扩展（不在当前范围）

当需要时可以在当前架构上扩展，核心协议不需要改：

- **多设备支持**：ws_hub 支持多个 Agent 连接 + 简单路由（按 agent_name 指定）
- **多用户支持**：Bot 按 Matrix UserID 隔离上下文 + API Key 多发
- **多 IM 渠道**：在 matrix_bot 同层加 telegram_bot、feishu_bot
- **AI 工具链**：ai_tool_handler 接入 MCP Server、RAG 检索等
- **任务模板**：常用 Plan 存为模板，快速触发不过 LLM
