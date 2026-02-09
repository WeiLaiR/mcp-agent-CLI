"""
工作流定义和管理

提供各种工作流的创建和管理功能，包括：
- 基础 Agent 模式
- Orchestrator 模式（规划-执行）
- 并行处理模式
- 路由模式
"""

from typing import Optional, Any
from enum import Enum

from mcp_agent.app import MCPApp
from mcp_agent.agents.agent import Agent
from mcp_agent.workflows.llm.augmented_llm_openai import OpenAIAugmentedLLM
from mcp_agent.workflows.factory import (
    create_orchestrator,
    create_parallel_llm,
    create_router_llm,
)
from mcp_agent.workflows.orchestrator.orchestrator import Orchestrator


class WorkflowMode(str, Enum):
    """工作流模式枚举"""
    BASIC = "basic"           # 基础模式：单个 Agent
    ORCHESTRATOR = "orchestrator"  # 编排器：动态规划和执行
    PARALLEL = "parallel"     # 并行：多个 Agent 并行处理
    ROUTER = "router"         # 路由：智能路由到合适的 Agent


class WorkflowManager:
    """工作流管理器"""

    def __init__(self, app: MCPApp):
        self.app = app
        self._current_mode = WorkflowMode.BASIC
        self._agents: dict[str, Agent] = {}
        self._orchestrator: Optional[Orchestrator] = None

    async def initialize(
        self,
        working_dir: str,
        instruction: Optional[str] = None,
    ) -> None:
        """
        初始化工作流

        Args:
            working_dir: 工作目录路径
            instruction: Agent 指令
        """
        # 更新 filesystem 服务器参数
        self.app.context.config.mcp.servers["filesystem"].args.append(working_dir)

        # 创建基础 Agent
        default_instruction = instruction or (
            "你是一个强大且友好的 AI 助手。你的目标是帮助用户解决问题。\n\n"
            "【输出格式要求】\n"
            "请使用以下格式，确保在命令行中清晰易读：\n\n"
            "1. 使用数字编号 (1. 2. 3.) \n"
            "2. 使用符号强调：★ ★☆ ◎ ○ → 等等\n"
            "3. 适当使用 Emoji：✓ ✗ ⚠ 💡 🚀 📝 🔍 等等\n"
            "4. 重要结论用【】或「」括起来\n"
            "5. 代码使用 >>> 前缀表示\n\n"
            "6. 尽量不要使用 Markdown 格式\n\n"
            "【示例】\n"
            "1. 【文件分析完成】\n"
            "   ✓ 共 150 行代码\n"
            "   ★ 主要功能：文件读写\n"
            "   ⚠ 注意：需要添加错误处理\n\n"
            "2. 【建议】\n"
            "   → 添加 try-except 块\n"
            "   → 使用 with 语句管理文件\n\n"
            "【工具使用】\n"
            "如果工具返回'内容已截断'，可以再次调用同一工具获取更多内容。\n"
            "请将工具结果整理成用户友好的格式。"
        )

        self._agents["assistant"] = Agent(
            name="assistant",
            instruction=default_instruction,
            server_names=["filesystem", "sequential-thinking"],
        )

        # 创建工作流专用 Agent
        await self._create_workflow_agents()

    async def _create_workflow_agents(self) -> None:
        """创建用于工作流的专用 Agent"""

        # 研究员 Agent - 用于搜索和信息收集
        self._agents["researcher"] = Agent(
            name="researcher",
            instruction="""你是一个专业的研究助理。

【专长】
→ 文件系统操作和信息收集
→ 快速找到相关资料并总结要点
→ 确保信息来源可靠

【输出格式】
1. 使用编号和符号组织信息
2. 用 Emoji 标记重点：🔍 搜索 📋 分析 ✅ 确认
3. 关键发现用【】突出
""",
            server_names=["filesystem", "sequential-thinking"],
        )

        # 文件操作员 Agent - 专注于文件系统操作
        self._agents["file_operator"] = Agent(
            name="file_operator",
            instruction="""你是文件系统操作专家。

【专长】
→ 文件读写、目录操作、文件管理
→ 高效处理各种文件相关任务

【输出格式】
1. 操作步骤用编号：1. 2. 3.
2. 使用符号标记：✓ 成功 ✗ 失败 ⚠ 警告
3. 文件信息格式化显示
""",
            server_names=["filesystem"],
        )

        # 分析师 Agent - 用于深度分析
        self._agents["analyst"] = Agent(
            name="analyst",
            instruction="""你是专业的数据分析师。

【专长】
→ 深度分析和逻辑推理
→ 从复杂信息中提炼关键见解
→ 提供结构化的分析报告

【输出格式】
1. 分析结论用【】突出
2. 使用等级：★★★ ★★ ★
3. 关键数据用 → 指向
4. 使用 Emoji：📊 数据 💡 洞察 🎯 建议
""",
            server_names=["filesystem", "sequential-thinking"],
        )

    async def get_agent(self, name: str = "assistant") -> Agent:
        """获取指定的 Agent"""
        if name not in self._agents:
            raise ValueError(f"Unknown agent: {name}. Available: {list(self._agents.keys())}")
        return self._agents[name]

    def set_mode(self, mode: WorkflowMode) -> None:
        """设置当前工作流模式"""
        self._current_mode = mode

    def get_mode(self) -> WorkflowMode:
        """获取当前工作流模式"""
        return self._current_mode

    async def create_orchestrator_workflow(
        self,
        llm_factory: type = OpenAIAugmentedLLM,
    ) -> Orchestrator:
        """
        创建编排器工作流

        编排器可以动态规划任务并使用多个 Agent 执行
        """
        if self._orchestrator is None:
            available_agents = list(self._agents.values())
            self._orchestrator = Orchestrator(
                llm_factory=llm_factory,
                available_agents=available_agents,
                plan_type="full",  # 每步都重新规划
                name="cli_orchestrator",
            )
        return self._orchestrator

    async def process(
        self,
        user_input: str,
        llm_factory: type = OpenAIAugmentedLLM,
        **kwargs
    ) -> str:
        """
        使用当前工作流模式处理用户输入

        Args:
            user_input: 用户输入
            llm_factory: LLM 工厂类
            **kwargs: 额外参数

        Returns:
            str: 处理结果
        """
        mode = self._current_mode

        if mode == WorkflowMode.BASIC:
            return await self._process_basic(user_input, llm_factory, **kwargs)
        elif mode == WorkflowMode.ORCHESTRATOR:
            return await self._process_orchestrator(user_input, llm_factory, **kwargs)
        elif mode == WorkflowMode.PARALLEL:
            return await self._process_parallel(user_input, llm_factory, **kwargs)
        elif mode == WorkflowMode.ROUTER:
            return await self._process_router(user_input, llm_factory, **kwargs)
        else:
            raise ValueError(f"Unknown workflow mode: {mode}")

    async def _process_basic(
        self,
        user_input: str,
        llm_factory: type,
        **kwargs
    ) -> str:
        """基础模式处理"""
        agent = self._agents["assistant"]
        async with agent:
            llm = await agent.attach_llm(llm_factory)
            result = await llm.generate_str(user_input, **kwargs)
        return result

    async def _process_orchestrator(
        self,
        user_input: str,
        llm_factory: type,
        **kwargs
    ) -> str:
        """编排器模式处理"""
        orchestrator = await self.create_orchestrator_workflow(llm_factory)
        result = await orchestrator.generate_str(user_input, **kwargs)
        return result

    async def _process_parallel(
        self,
        user_input: str,
        llm_factory: type,
        **kwargs
    ) -> str:
        """并行模式处理"""
        # 创建并行工作流
        parallel = await create_parallel_llm(
            fan_in_agent=self._agents["assistant"],
            fan_out_agents=[
                self._agents["researcher"],
                self._agents["analyst"],
            ],
            provider="openai",
            context=self.app.context,
        )
        result = await parallel.generate_str(user_input, **kwargs)
        return result

    async def _process_router(
        self,
        user_input: str,
        llm_factory: type,
        **kwargs
    ) -> str:
        """路由模式处理"""
        # 创建路由工作流
        router = await create_router_llm(
            agents=list(self._agents.values()),
            provider="openai",
            context=self.app.context,
        )
        # 获取路由结果
        results = await router.route(user_input, top_k=1)
        # 返回第一个结果
        if results:
            return str(results[0].result)
        return "无法处理该请求"

    async def cleanup(self) -> None:
        """清理资源"""
        for agent in self._agents.values():
            try:
                await agent.close()
            except Exception:
                pass
