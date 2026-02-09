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
git clone https://github.com/WeiLaiR/mcp-agent-CLI.git
cd mcp-agent-CLI

# 安装依赖
uv sync
```

## ⚙️ 配置

### LLM 配置

系统支持三种配置方式（按优先级从高到低）：

| 优先级 | 方式 | 说明 |
|--------|------|------|
| 1 | 环境变量 | 推荐用于生产环境 |
| 2 | 配置文件 | 推荐用于开发环境 |
| 3 | 默认值 | 仅作为降级方案 |

#### 方式一：环境变量（推荐）

```bash
# Windows
set MCP_LLM_BASE_URL=your_base_url
set MCP_LLM_MODEL=your_model
set MCP_LLM_API_KEY=your_api_key

# Linux/Mac
export MCP_LLM_BASE_URL=your_base_url
export MCP_LLM_MODEL=your_model
export MCP_LLM_API_KEY=your_api_key
```

#### 方式二：配置文件

1. 编辑 `mcp_agent.config.yaml`：

```yaml
llm:
  base_url: your_base_url
  model: your_model
```

2. 复制 `mcp_agent.secrets.yaml.example` 为 `mcp_agent.secrets.yaml`：

```bash
cp mcp_agent.secrets.yaml.example mcp_agent.secrets.yaml
```

3. 编辑 `mcp_agent.secrets.yaml` 填入 API Key：

```yaml
llm:
  api_key: "your_api_key"
```

### MCP 服务器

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
mcp-agent-CLI/
├── src/
│   ├── __init__.py
│   ├── cli.py              # CLI 交互界面
│   ├── config.py           # 配置管理模块
│   ├── mcp_demo.py         # 主程序
│   ├── streaming_llm.py    # 流式 LLM 实现
│   └── workflows.py        # 工作流管理
├── mcp_agent.config.yaml           # MCP 配置
├── mcp_agent.secrets.yaml.example  # 密钥配置模板
├── pyproject.toml          # 项目配置
├── uv.lock                 # 依赖锁文件
└── README.md               # 项目说明
```

## 🔧 自定义配置

### 添加新的 MCP 服务器

1. 编辑 `mcp_agent.config.yaml`
2. 在 Agent 的 `server_names` 中添加服务器名称
3. 在 `src/cli.py` 的 `TOOL_DESCRIPTIONS` 中添加工具描述

### 配置优先级示例

```
环境变量 > mcp_agent.config.yaml > mcp_agent.secrets.yaml
```

例如：
- 环境变量设置了 `MCP_LLM_MODEL=gpt-4`
- 配置文件设置了 `model=gpt-4o-mini`
- 最终使用 `gpt-4`（环境变量优先）

## 📄 许可

MIT License

## 🔗 相关链接

- [GitHub 仓库](https://github.com/WeiLaiR/mcp-agent-CLI)
- [mcp-agent](https://github.com/lastmile-ai/mcp-agent) - MCP 框架
- [Model Context Protocol](https://modelcontextprotocol.io/) - 通信协议
