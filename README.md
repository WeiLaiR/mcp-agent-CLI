# MCP Agent CLI 交互系统

> 基于 mcp-agent 框架的 AI 代理交互系统，支持流式输出和多种工作流模式

## ✨ 特性

- 🚀 **零依赖安装** - npm install 一键安装，自动配置 Python 环境
- 🔄 **流式输出** - 实时渲染 AI 响应，支持行缓冲
- 🛠️ **工具调用** - 集成文件系统、链式思考等多种 MCP 工具
- 🎯 **多工作流** - 支持 basic、orchestrator、parallel、router 四种模式
- 💬 **CLI 界面** - 基于 Rich 的美观命令行交互
- 🧠 **链式思考** - 结构化推理能力
- 🔌 **动态配置** - 支持用户自定义 MCP 服务器，无需修改源码

## 📦 安装

### 前置要求

- **Node.js >= 18.0**（用于 MCP 服务器）

> 注意：Python 环境会在首次安装时自动配置

### 方式 1: 本地 npm 安装（推荐）

项目不发布到 npm registry，需要从本地 tgz 文件安装：

```bash
# 1. 克隆仓库
git clone https://github.com/WeiLaiR/mcp-agent-CLI.git
cd mcp-agent-CLI

# 2. 一键打包（自动下载 uv 并构建）
build\package.cmd

# 3. 本地全局安装
npm install -g ./mcp-agent-cli-0.1.0.tgz

# 4. 配置 LLM
set MCP_LLM_BASE_URL=your_base_url
set MCP_LLM_MODEL=your_model
set MCP_LLM_API_KEY=your_api_key

# 5. 运行
mcp-cli
```

安装过程会自动：
- 检查 Node.js 环境
- 使用内置 uv 创建 Python 虚拟环境
- 自动下载 Python 3.14
- 自动安装所有 Python 依赖

**配置文件位置**（安装后）：
- Windows: `%APPDATA%\mcp-agent-cli\`
- Linux/Mac: `~/.local/share/mcp-agent-cli/`

### 方式 2: 从源码运行（开发环境）

```bash
# 克隆仓库
git clone https://github.com/WeiLaiR/mcp-agent-CLI.git
cd mcp-agent-CLI

# 使用 uv 安装依赖
uv sync

# 运行程序
.venv\Scripts\python src\mcp_demo.py
```

### 方式 3: 本地 npm 包测试

```bash
# 克隆仓库
git clone https://github.com/WeiLaiR/mcp-agent-CLI.git
cd mcp-agent-CLI

# 一键打包（自动下载 uv 并构建）
build\package.cmd

# 本地测试安装
npm install -g ./mcp-agent-cli-0.1.0.tgz

# 运行
mcp-cli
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

**全局配置位置**（npm 安装时）：
- Windows: `%APPDATA%\mcp-agent-cli\`
- Linux/Mac: `~/.local/share/mcp-agent-cli/`

### 工具返回长度限制

为防止工具返回内容过长导致上下文溢出，系统会自动截断过长的返回结果。

**配置方式** (通过环境变量):
```bash
# Windows
set MCP_MAX_TOOL_RESULT_LENGTH=20000  # 默认 20000 字符

# Linux/Mac
export MCP_MAX_TOOL_RESULT_LENGTH=20000
```

**建议值**:
| 限制 | 字符数 | 约 tokens | 适用场景 |
|------|--------|----------|----------|
| 保守 | 5000 | ~7.5k | 上下文较小的模型 |
| **推荐（默认）** | **20000** | **~30k** | **大多数场景** |
| 宽松 | 50000 | ~75k | 大上下文模型（如 Claude 200k） |

### 上下文管理

系统实现了智能上下文管理，自动压缩对话历史以防止上下文溢出。

**配置项** (通过环境变量):

```bash
# Windows
set MCP_MAX_CONTEXT_TOKENS=150000          # 触发压缩的阈值（默认 150000）
set MCP_TOOL_COMPRESSION_THRESHOLD=500        # 工具消息压缩阈值（默认 500）
set MCP_CONTEXT_RETENTION_COUNT=2            # 保留最近N次工具返回（默认 2）

# Linux/Mac
export MCP_MAX_CONTEXT_TOKENS=150000
export MCP_TOOL_COMPRESSION_THRESHOLD=500
export MCP_CONTEXT_RETENTION_COUNT=2
```

**上下文管理策略**:

1. **新对话时**: 自动清理工具调用/返回消息，只保留问答内容
2. **工具调用过多时**: 压缩过长的工具参数和较早的工具返回
3. **使用 LLM 压缩**: 保留关键信息，省略冗余细节

### MCP 服务器

系统已预配置以下 MCP 服务器：

| 服务器 | 功能 |
|--------|------|
| filesystem | 文件系统操作 |
| sequential-thinking | 链式思考 |

## 🚀 使用

### 启动程序

**本地 npm 安装时：**

```bash
mcp-cli
```

**从源码运行时（开发环境）：**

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
├── bin/                          # npm 启动脚本
│   ├── mcp-cli                   # Unix/Linux/macOS 启动脚本
│   └── mcp-cli.cmd               # Windows 启动脚本（使用 uv）
├── build/                        # 构建脚本
│   ├── package.cmd               # 一键打包脚本
│   ├── uv-download.cmd           # uv 下载辅助脚本
│   └── version.json              # 版本管理
├── scripts/                      # npm 钩子脚本
│   ├── postinstall.js            # 安装后检查 + Python 环境初始化
│   ├── preuninstall.js           # 卸载前清理
│   └── uv-bootstrap.js           # uv 引导脚本
├── runtime/                      # 运行时文件（打包时生成）
│   └── uv.exe                    # uv 可执行文件
├── src/
│   ├── __init__.py
│   ├── cli.py                    # CLI 交互界面
│   ├── config.py                 # 配置管理模块（支持全局配置）
│   ├── mcp_demo.py               # 主程序
│   ├── streaming_llm.py          # 流式 LLM 实现
│   └── workflows.py              # 工作流管理
├── mcp_agent.config.yaml         # MCP 配置
├── mcp_agent.user.config.yaml    # 用户自定义配置模板
├── mcp_agent.secrets.yaml.example # 密钥配置模板
├── package.json                  # npm 包配置
├── pyproject.toml                # Python 项目配置（包含所有依赖）
├── uv.lock                       # 依赖锁文件
└── README.md                     # 项目说明
```

### 全局配置目录

npm 全局安装后，用户配置存放在：

| 平台 | 路径 |
|------|------|
| Windows | `%APPDATA%\mcp-agent-cli\` |
| Linux/Mac | `~/.local/share/mcp-agent-cli/` |

该目录包含：
- `venv/` - 全局共享的 Python 虚拟环境
- `mcp_agent.user.config.yaml` - 用户自定义配置
- `mcp_agent.secrets.yaml` - API 密钥配置

## 🔧 自定义配置

### 添加新的 MCP 服务器

**方式一：编辑用户配置文件（推荐，无需重新安装）**

编辑全局配置目录中的 `mcp_agent.user.config.yaml`：

```yaml
# Windows: %APPDATA%\mcp-agent-cli\mcp_agent.user.config.yaml
# Linux/Mac: ~/.local/share/mcp-agent-cli/mcp_agent.user.config.yaml

mcp:
  servers:
    github:
      command: "npx"
      args: ["-y", "@modelcontextprotocol/server-github"]

    brave-search:
      command: "npx"
      args: ["-y", "@modelcontextprotocol/server-brave-search"]
```

重启 `mcp-cli` 即可生效。

**方式二：修改源代码（开发者）**

1. 编辑 `mcp_agent.config.yaml`
2. 在 Agent 的 `server_names` 中添加服务器名称
3. 在 `src/cli.py` 的 `TOOL_DESCRIPTIONS` 中添加工具描述

### 配置优先级

```
环境变量 > mcp_agent.user.config.yaml > mcp_agent.config.yaml > mcp_agent.secrets.yaml
```

例如：
- 环境变量设置了 `MCP_LLM_MODEL=gpt-4`
- 配置文件设置了 `model=gpt-4o-mini`
- 最终使用 `gpt-4`（环境变量优先）

## 🔄 更新与卸载

### 本地 npm 安装

```bash
# 更新（需要重新打包和安装）
git pull
build\package.cmd
npm uninstall -g mcp-agent-cli
npm install -g ./mcp-agent-cli-0.1.0.tgz

# 卸载
npm uninstall -g mcp-agent-cli

# 清理全局配置（可选）
# Windows
rmdir /s /q "%APPDATA%\mcp-agent-cli"

# Linux/Mac
rm -rf ~/.local/share/mcp-agent-cli
```

### 从源码运行

```bash
# 更新
git pull
uv sync

# 或
.venv\Scripts\pip install --upgrade mcp-agent[openai] rich pyyaml
```

## 📄 许可

MIT License

## 🔗 相关链接

- [GitHub 仓库](https://github.com/WeiLaiR/mcp-agent-CLI)
- [mcp-agent](https://github.com/lastmile-ai/mcp-agent) - MCP 框架
- [Model Context Protocol](https://modelcontextprotocol.io/) - 通信协议
