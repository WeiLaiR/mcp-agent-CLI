# MCP Agent CLI 交互系统

> 基于 mcp-agent 框架的 AI 代理交互系统，支持流式输出和多种工作流模式

## ✨ 特性

- 🔄 **流式输出** - 实时渲染 AI 响应，支持行缓冲
- 🛠️ **工具调用** - 集成文件系统、链式思考等多种 MCP 工具
- 🎯 **多工作流** - 支持 basic、orchestrator、parallel、router 四种模式
- 💬 **CLI 界面** - 基于 Rich 的美观命令行交互
- 🧠 **链式思考** - 结构化推理能力

## 📦 安装

### 前置要求

- Python >= 3.14
- Node.js (用于 MCP 服务器)
- [uv](https://github.com/astral-sh/uv) (推荐)

### 安装步骤

```bash
# 克隆仓库
git clone <your-repo-url>
cd mcp-agent-env

# 安装依赖
uv sync
```

## ⚙️ 配置

### 1. 设置 LLM API

**方式一：环境变量（推荐）**

```bash
# Windows
set MCP_LLM_BASE_URL=http://192.1.1.4:8586/v1
set MCP_LLM_MODEL=GLM-4.7-Flash
set MCP_LLM_API_KEY=your_api_key

# Linux/Mac
export MCP_LLM_BASE_URL=http://192.1.1.4:8586/v1
export MCP_LLM_MODEL=GLM-4.7-Flash
export MCP_LLM_API_KEY=your_api_key
```

**方式二：配置文件**

复制 `mcp_agent.secrets.yaml.example` (需自行创建) 并填入你的密钥。

### 2. MCP 服务器

系统已预配置以下 MCP 服务器：

| 服务器 | 功能 |
|--------|------|
| filesystem | 文件系统操作 |
| sequential-thinking | 链式思考 |

## 🚀 使用

### 启动程序

```bash
# 方式 1: 使用虚拟环境 Python
.venv\Scripts\python src\mcp_demo.py

# 方式 2: 激活虚拟环境后运行
.venv\Scripts\activate
python src\mcp_demo.py
```

### 交互命令

| 命令 | 说明 |
|------|------|
| `exit` / `quit` / `q` | 退出程序 |
| `/help` | 显示帮助信息 |
| `/workflow <mode>` | 切换工作流模式 |
| `/mode` | 显示当前工作流模式 |
| `/status` | 显示系统状态 |
| `/clear` | 清屏 |

### 工作流模式

| 模式 | 说明 | 适用场景 |
|------|------|----------|
| `basic` | 单 Agent + 流式输出 | 日常对话 |
| `orchestrator` | 动态规划 + 多 Agent | 复杂任务分解 |
| `parallel` | 多 Agent 并行 | 多角度分析 |
| `router` | 智能路由 | 任务分流 |

## 📁 项目结构

```
mcp-agent-env/
├── src/
│   ├── cli.py              # CLI 交互界面
│   ├── mcp_demo.py         # 主程序
│   ├── streaming_llm.py    # 流式 LLM 实现
│   └── workflows.py        # 工作流管理
├── mcp_agent.config.yaml   # MCP 配置
├── pyproject.toml          # 项目配置
├── uv.lock                 # 依赖锁文件
├── CLAUDE.md               # 开发文档
└── AGENTS.md               # Agent 文档
```

## 🔧 开发

详细开发指南请参考 [CLAUDE.md](./CLAUDE.md)

### 添加新的 MCP 服务器

1. 编辑 `mcp_agent.config.yaml`
2. 在 Agent 的 `server_names` 中添加服务器名称
3. 在 `src/cli.py` 的 `TOOL_DESCRIPTIONS` 中添加工具描述

## 📄 许可

MIT License

## 🙏 致谢

- [mcp-agent](https://github.com/lastmile-ai/mcp-agent) - MCP 框架
- [Model Context Protocol](https://modelcontextprotocol.io/) - 通信协议
