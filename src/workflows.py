"""
工作流定义和管理

提供各种工作流的创建和管理功能，包括：
- 基础 Agent 模式
- Orchestrator 模式（规划-执行）
- 并行处理模式
- 路由模式
"""

from typing import Optional, Any, Callable
from enum import Enum
import asyncio
import os

from mcp_agent.app import MCPApp
from mcp_agent.agents.agent import Agent
from mcp_agent.workflows.llm.augmented_llm_openai import OpenAIAugmentedLLM
from mcp_agent.workflows.llm.augmented_llm import AugmentedLLM, RequestParams
from mcp_agent.workflows.factory import (
    AgentSpec,
    create_orchestrator as _create_orchestrator,
    create_parallel_llm as _create_parallel_llm,
    create_router_llm as _create_router_llm,
)
from mcp_agent.workflows.orchestrator.orchestrator import Orchestrator, OrchestratorOverrides
from mcp_agent.workflows.parallel.parallel_llm import ParallelLLM
from mcp_agent.workflows.router.router_llm_openai import OpenAILLMRouter


# 导入项目自定义的流式LLM
from src.streaming_llm import StreamingOpenAIAugmentedLLM


class WorkflowMode(str, Enum):
    """工作流模式枚举"""
    BASIC = "basic"           # 基础模式：单个 Agent
    ORCHESTRATOR = "orchestrator"  # 编排器：动态规划和执行
    PARALLEL = "parallel"     # 并行：多个 Agent 并行处理
    ROUTER = "router"         # 路由：智能路由到合适的 Agent


class WorkflowManager:
    """工作流管理器"""

    def __init__(self, app: MCPApp, cli=None):
        self.app = app
        self.cli = cli  # CLI 接口，用于输出消息
        self._current_mode = WorkflowMode.BASIC
        self._agents: dict[str, Agent] = {}
        self._agent_specs: dict[str, AgentSpec] = {}  # 用于工作流的 AgentSpec
        self._orchestrator = None
        self._parallel_llm = None
        self._router_llm = None

        # LLM 配置（由外部设置）
        self._llm_config = None

        # 创建 AgentSpec（不依赖于 app.run）
        self._create_agent_specs()

    def set_llm_config(self, base_url: str, api_key: str, model: str):
        """设置 LLM 配置"""
        self._llm_config = {
            "base_url": base_url,
            "api_key": api_key,
            "model": model,
        }

    def _create_custom_llm_factory(self) -> Callable[[Agent], AugmentedLLM]:
        """
        创建自定义的 LLM 工厂函数

        这个工厂函数使用项目的自定义配置（base_url, api_key, model）
        而不是依赖 mcp-agent 框架的默认配置
        """
        def factory(agent: Agent) -> AugmentedLLM:
            # 使用项目自定义的 StreamingOpenAIAugmentedLLM
            # 它支持自定义 base_url, api_key, model
            return StreamingOpenAIAugmentedLLM(
                agent=agent,
                base_url=self._llm_config.get("base_url") if self._llm_config else None,
                api_key=self._llm_config.get("api_key") if self._llm_config else None,
                model=self._llm_config.get("model") if self._llm_config else None,
                context=self.app.context,
            )
        return factory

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

        # 创建 Agent 实例（用于基础模式）
        self._agents["assistant"] = Agent(
            name="assistant",
            instruction=default_instruction,
            server_names=["filesystem", "sequential-thinking"],
        )

        # 创建工作流专用的 AgentSpec
        self._create_agent_specs()

    def _create_agent_specs(self) -> None:
        """创建用于工作流的 AgentSpec 定义"""

        # Assistant Spec - 通用助手
        self._agent_specs["assistant"] = AgentSpec(
            name="assistant",
            instruction=(
                "你是一个强大且友好的 AI 助手。你的目标是帮助用户解决问题。\n\n"
                "【输出格式要求】\n"
                "1. 使用数字编号 (1. 2. 3.) \n"
                "2. 使用符号强调：★ ★☆ ◎ ○ → 等等\n"
                "3. 适当使用 Emoji：✓ ✗ ⚠ 💡 🚀 📝 🔍 等等\n"
                "4. 重要结论用【】或「」括起来\n"
                "5. 尽量不要使用 Markdown 格式"
            ),
            server_names=["filesystem", "sequential-thinking"],
        )

        # Researcher Spec - 研究助理
        self._agent_specs["researcher"] = AgentSpec(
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

        # File Operator Spec - 文件操作专家
        self._agent_specs["file_operator"] = AgentSpec(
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

        # Analyst Spec - 数据分析师
        self._agent_specs["analyst"] = AgentSpec(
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

    def get_agent_spec(self, name: str) -> AgentSpec:
        """获取指定的 AgentSpec"""
        if name not in self._agent_specs:
            raise ValueError(f"Unknown agent spec: {name}. Available: {list(self._agent_specs.keys())}")
        return self._agent_specs[name]

    def set_mode(self, mode: WorkflowMode) -> None:
        """设置当前工作流模式"""
        self._current_mode = mode
        # 重置缓存的工作流实例（切换模式后重新创建）
        self._orchestrator = None
        self._parallel_llm = None
        self._router_llm = None

    def get_mode(self) -> WorkflowMode:
        """获取当前工作流模式"""
        return self._current_mode

    async def process(
        self,
        user_input: str,
        **kwargs
    ) -> str:
        """
        使用当前工作流模式处理用户输入

        Args:
            user_input: 用户输入
            **kwargs: 额外参数

        Returns:
            str: 处理结果
        """
        mode = self._current_mode

        if mode == WorkflowMode.BASIC:
            raise ValueError("Basic mode should use _process_with_streaming, not process()")
        elif mode == WorkflowMode.ORCHESTRATOR:
            return await self._process_orchestrator(user_input, **kwargs)
        elif mode == WorkflowMode.PARALLEL:
            return await self._process_parallel(user_input, **kwargs)
        elif mode == WorkflowMode.ROUTER:
            return await self._process_router(user_input, **kwargs)
        else:
            raise ValueError(f"Unknown workflow mode: {mode}")

    async def _process_orchestrator(
        self,
        user_input: str,
        **kwargs
    ) -> str:
        """
        编排器模式处理

        使用自定义 Orchestrator，支持自定义 LLM 配置
        """
        try:
            # 创建自定义 LLM 工厂
            llm_factory = self._create_custom_llm_factory()

            # 将 AgentSpec 转换为 Agent 实例
            from mcp_agent.workflows.factory import agent_from_spec
            available_agents = [
                agent_from_spec(spec, context=self.app.context)
                for spec in self._agent_specs.values()
            ]

            # 创建 Orchestrator 实例，使用自定义工厂
            self._orchestrator = Orchestrator(
                llm_factory=llm_factory,
                name="cli_orchestrator",
                available_agents=available_agents,
                plan_type="iterative",  # 迭代式规划
                context=self.app.context,
            )

            # 设置请求参数
            request_params = RequestParams(
                maxTokens=4000,
                max_iterations=5,  # 限制迭代次数
                use_history=False,  # Orchestrator 手动管理上下文
                temperature=0.7,
            )

            # 使用 Orchestrator 处理
            async with self._orchestrator:
                result = await self._orchestrator.generate_str(
                    user_input,
                    request_params=request_params,
                )

            return result

        except Exception as e:
            error_msg = str(e)
            # 检查是否是上下文长度或兼容性问题
            is_context_error = (
                "validation" in error_msg.lower()
                or "ChatCompletion" in error_msg
                or "input length" in error_msg.lower()
                or "258048" in error_msg
                or "InvalidParameter" in error_msg
                or "context" in error_msg.lower()
            )

            if is_context_error and self.cli:
                self.cli.print_warning("⚠️  Orchestrator 模式遇到上下文限制")
                self.cli.print_info("💡 切换到基础模式处理...")

            # 重新抛出异常，让上层处理降级
            raise

    async def _process_parallel(
        self,
        user_input: str,
        **kwargs
    ) -> str:
        """
        并行模式处理

        使用自定义 ParallelLLM，支持自定义 LLM 配置
        """
        try:
            from mcp_agent.workflows.factory import agent_from_spec
            from mcp_agent.workflows.parallel.fan_in import FanInInput

            # 创建自定义 LLM 工厂
            llm_factory = self._create_custom_llm_factory()

            # 转换 fan_in AgentSpec 为 Agent
            fan_in_spec = self._agent_specs["assistant"]
            fan_in_agent = agent_from_spec(fan_in_spec, context=self.app.context)

            # 转换 fan_out AgentSpecs 为 Agents
            fan_out_specs = [
                self._agent_specs["researcher"],
                self._agent_specs["analyst"],
            ]
            fan_out_agents = [
                agent_from_spec(spec, context=self.app.context)
                for spec in fan_out_specs
            ]

            # 创建 ParallelLLM 实例
            parallel_instance = ParallelLLM(
                fan_in_agent=fan_in_agent,
                fan_out_agents=fan_out_agents,
                name="cli_parallel",
                llm_factory=llm_factory,
                context=self.app.context,
            )

            # 设置请求参数
            request_params = RequestParams(
                maxTokens=4000,
                max_iterations=10,
                use_history=False,  # Parallel 模式通常不使用历史
                temperature=0.7,
            )

            # 使用 Parallel LLM 处理
            async with parallel_instance:
                result = await parallel_instance.generate_str(
                    user_input,
                    request_params=request_params,
                )

            return result

        except Exception as e:
            error_msg = str(e)
            is_context_error = (
                "validation" in error_msg.lower()
                or "ChatCompletion" in error_msg
                or "input length" in error_msg.lower()
                or "context" in error_msg.lower()
            )

            if is_context_error and self.cli:
                self.cli.print_warning("⚠️  Parallel 模式遇到上下文限制")
                self.cli.print_info("💡 切换到基础模式处理...")

            raise

    async def _process_router(
        self,
        user_input: str,
        **kwargs
    ) -> str:
        """
        路由模式处理

        使用自定义 Router，支持自定义 LLM 配置
        """
        try:
            from mcp_agent.workflows.factory import agent_from_spec
            from mcp_agent.workflows.router.router_llm import LLMRouter

            # 创建自定义 LLM 工厂
            llm_factory = self._create_custom_llm_factory()

            # 转换 AgentSpecs 为 Agents
            agents = [
                agent_from_spec(spec, context=self.app.context)
                for spec in self._agent_specs.values()
            ]

            # 创建 Router 实例
            router = LLMRouter(
                name="cli_router",
                llm_factory=llm_factory,
                agents=agents,
                context=self.app.context,
            )
            await router.initialize()

            # 使用 Router 进行路由决策
            route_results = await router.route(user_input, top_k=1)

            if not route_results:
                return "无法确定合适的处理 Agent"

            # 获取最佳匹配
            top_result = route_results[0]

            # 检查路由结果类型
            if hasattr(top_result, 'category') and top_result.category == "agent":
                # 获取选中的 Agent 名称
                agent_name = top_result.result.name if hasattr(top_result.result, 'name') else str(top_result.result)

                if self.cli:
                    self.cli.print_info(f"🎯 路由选择: {agent_name}")

                # 使用选中的 Agent 处理请求
                if agent_name in self._agent_specs:
                    selected_spec = self._agent_specs[agent_name]
                    temp_agent = Agent(
                        name=selected_spec.name,
                        instruction=selected_spec.instruction,
                        server_names=selected_spec.server_names,
                    )

                    request_params = RequestParams(
                        maxTokens=4000,
                        max_iterations=10,
                        use_history=True,
                        temperature=0.7,
                    )

                    async with temp_agent:
                        # 使用自定义 LLM 工厂而不是默认的 OpenAIAugmentedLLM
                        llm = llm_factory(temp_agent)
                        result = await llm.generate_str(user_input, request_params=request_params)

                    return result

            # 默认使用 assistant
            if self.cli:
                self.cli.print_info("🎯 路由选择: assistant (默认)")

            agent = self._agents["assistant"]
            request_params = RequestParams(
                maxTokens=4000,
                max_iterations=10,
                use_history=True,
                temperature=0.7,
            )

            async with agent:
                # 使用自定义 LLM 工厂
                llm = llm_factory(agent)
                result = await llm.generate_str(user_input, request_params=request_params)

            return result

        except Exception as e:
            error_msg = str(e)
            is_context_error = (
                "validation" in error_msg.lower()
                or "ChatCompletion" in error_msg
                or "input length" in error_msg.lower()
                or "context" in error_msg.lower()
            )

            if is_context_error and self.cli:
                self.cli.print_warning("⚠️  Router 模式遇到上下文限制")
                self.cli.print_info("💡 切换到基础模式处理...")

            raise

    async def cleanup(self) -> None:
        """清理资源"""
        for agent in self._agents.values():
            try:
                await agent.close()
            except Exception:
                pass