"""
MCP Agent CLI Demo - 使用 mcp-agent 框架重构的主程序

功能特性：
- 使用 mcp-agent 的 MCPApp 和 Agent 管理 MCP 服务器
- 保留原有的流式输出体验
- 支持多种工作流模式（Basic/Orchestrator/Parallel/Router）
- 保留 Rich CLI 界面
- 支持自定义 LLM 配置（base_url、model、api_key）
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from mcp_agent.app import MCPApp
from mcp_agent.workflows.llm.augmented_llm import RequestParams
from mcp_agent.logging.logger import LoggingConfig

from src.cli import CLIInterface
from src.workflows import WorkflowManager, WorkflowMode
from src.streaming_llm import create_streaming_llm
from src.config import get_llm_config, get_app_config


class MCPDemoApp:
    """MCP Demo 应用主类"""

    def __init__(self):
        self.app = MCPApp(name="mcp_cli_demo")
        self.cli = CLIInterface(show_welcome=False)
        self.workflow_manager: Optional[WorkflowManager] = None
        self.running = True

        # 加载配置
        self._llm_config = get_llm_config()
        self._app_config = get_app_config()

    async def run(self):
        """运行主程序"""
        # 验证配置
        if not self._llm_config.validate():
            errors = self._llm_config.get_validation_errors()
            self.cli.print_error("配置验证失败：")
            for error in errors:
                self.cli.print_error(f"  - {error}")
            self.cli.print_info("\n请通过以下方式配置 LLM：")
            self.cli.print_info("  1. 设置环境变量: MCP_LLM_BASE_URL, MCP_LLM_MODEL, MCP_LLM_API_KEY")
            self.cli.print_info("  2. 或编辑 mcp_agent.config.yaml 和 mcp_agent.secrets.yaml")
            return

        async with self.app.run() as running_app:
            # 更新 LLM 配置：将 MCP_LLM_* 配置映射到 mcp-agent 的 openai 配置
            # mcp-agent 框架使用 context.config.openai 读取配置
            if hasattr(self.app.context, 'config') and hasattr(self.app.context.config, 'openai'):
                self.app.context.config.openai.api_key = self._llm_config.api_key
                self.app.context.config.openai.base_url = self._llm_config.base_url
                self.app.context.config.openai.default_model = self._llm_config.model

                # 同时更新环境变量（确保 mcp-agent 的其他组件也能读取）
                import os
                if self._llm_config.api_key:
                    os.environ['OPENAI_API_KEY'] = self._llm_config.api_key
                if self._llm_config.base_url:
                    os.environ['OPENAI_BASE_URL'] = self._llm_config.base_url
                if self._llm_config.model:
                    os.environ['OPENAI_DEFAULT_MODEL'] = self._llm_config.model

            self.workflow_manager = WorkflowManager(self.app, cli=self.cli)

            # 设置 LLM 配置到工作流管理器
            self.workflow_manager.set_llm_config(
                base_url=self._llm_config.base_url,
                api_key=self._llm_config.api_key,
                model=self._llm_config.model,
            )

            # 初始化工作流
            await self.workflow_manager.initialize(
                working_dir=self._app_config.WORKING_DIR,
            )

            # 动态更新工具描述（从 MCP 服务器获取）
            agent = await self.workflow_manager.get_agent("assistant")
            async with agent:
                updated_count = await self.cli.update_tool_descriptions(agent)
                if updated_count > 0:
                    # 工具描述已更新，可以在日志中看到
                    pass

            # 显示欢迎信息
            self._show_welcome()

            # 主循环
            while self.running:
                try:
                    await self._process_input()
                except KeyboardInterrupt:
                    self.cli.print_warning("收到中断信号，输入 'exit' 退出")
                except Exception as e:
                    self.cli.print_error(f"处理输入时出错: {e}")

            # 清理
            await self.workflow_manager.cleanup()

        # 确保日志正确关闭
        await LoggingConfig.shutdown()

    def _show_welcome(self):
        """显示欢迎信息"""
        mode_info = (
            f"[dim]LLM: {self._llm_config.model} @ {self._llm_config.base_url}[/dim]\n"
            f"[dim]工作目录: {self._app_config.WORKING_DIR}[/dim]\n"
        )
        self.cli.show_welcome(extra_info=mode_info)
        self.cli.print_workflow_mode(self.workflow_manager.get_mode().value)

    async def _process_input(self):
        """处理用户输入"""
        user_input = self.cli.get_user_input()

        # 空输入跳过（可能是输入错误）
        if not user_input:
            return

        # 处理特殊命令
        if await self._handle_command(user_input):
            return

        # 处理正常对话
        await self._process_conversation(user_input)

    async def _handle_command(self, user_input: str) -> bool:
        """
        处理特殊命令

        Returns:
            bool: 如果是命令则返回 True
        """
        input_lower = user_input.lower().strip()

        # 退出命令
        if input_lower in ['quit', 'exit', 'q']:
            self.cli.print_goodbye()
            self.running = False
            return True

        # 帮助命令
        if input_lower == '/help':
            self.cli.show_help()
            return True

        # 清屏命令
        if input_lower == '/clear':
            self.cli.clear()
            return True

        # 显示模式
        if input_lower == '/mode':
            self.cli.print_workflow_mode(self.workflow_manager.get_mode().value)
            return True

        # 显示状态
        if input_lower == '/status':
            self._show_status()
            return True

        # 显示 Token 使用统计
        if input_lower == '/tokens':
            await self._show_token_usage()
            return True

        # 切换工作流
        if input_lower.startswith('/workflow'):
            parts = input_lower.split(maxsplit=1)
            if len(parts) > 1:
                new_mode = parts[1].strip().lower()
                await self._switch_workflow(new_mode)
            else:
                # 显示工作流选择菜单
                from src.workflows import WorkflowMode
                current_mode = self.workflow_manager.get_mode().value
                selected_mode = self.cli.show_workflow_menu(current_mode)
                if selected_mode:
                    await self._switch_workflow(selected_mode)
            return True

        return False

    async def _switch_workflow(self, mode_name: str):
        """切换工作流模式"""
        try:
            mode = WorkflowMode(mode_name)
            self.workflow_manager.set_mode(mode)
            self.cli.print_success(f"工作流已切换到: {mode.value}")
            self.cli.print_workflow_mode(mode.value)
        except ValueError:
            self.cli.print_error(f"未知的工作流模式: {mode_name}")
            self.cli.print_info("可用模式: basic, orchestrator, parallel, router")

    def _show_status(self):
        """显示系统状态"""
        status = {
            "工作目录": self._app_config.WORKING_DIR,
            "LLM 模型": self._llm_config.model,
            "LLM 地址": self._llm_config.base_url,
            "当前模式": self.workflow_manager.get_mode().value,
            "可用 Agent": list(self.workflow_manager._agents.keys()),
        }
        self.cli.print_status(status)

    async def _show_token_usage(self):
        """显示 Token 使用统计"""
        token_counter = self.app.context.token_counter
        if not token_counter:
            self.cli.print_info("Token 计数器未启用")
            return

        try:
            # 获取应用级别的 token 使用
            app_usage = await token_counter.get_app_usage()
            if app_usage:
                # 使用 Rich 风格的格式化输出
                self.cli.print_info(
                    f"📊 Token 使用统计\n"
                    f"  输入 Tokens: {app_usage.input_tokens:,}\n"
                    f"  输出 Tokens: {app_usage.output_tokens:,}\n"
                    f"  总计 Tokens: {app_usage.total_tokens:,}\n"
                    f"  模型: {app_usage.model_name or '未知'}"
                )

                # 获取完整摘要（包括成本）
                summary = await token_counter.get_summary()
                if summary.cost > 0:
                    self.cli.print_info(f"💰 估算成本: ${summary.cost:.6f} USD")

                # 显示按模型分解
                if summary.model_usage:
                    self.cli.print_info("\n📋 按 Model 分解:")
                    for model_key, model_summary in summary.model_usage.items():
                        self.cli.print_info(
                            f"  {model_key}: {model_summary.usage.total_tokens:,} tokens "
                            f"(${model_summary.cost:.6f})"
                        )
            else:
                self.cli.print_info("暂无 Token 使用记录")
        except Exception as e:
            self.cli.print_error(f"获取 Token 使用信息时出错: {e}")

    async def _process_conversation(self, user_input: str):
        """处理正常对话"""
        mode = self.workflow_manager.get_mode()

        if mode == WorkflowMode.BASIC:
            # 基础模式使用流式输出
            await self._process_with_streaming(user_input)
        else:
            # 其他模式暂时使用非流式
            await self._process_with_workflow(user_input)

    async def _process_with_streaming(self, user_input: str):
        """使用流式输出处理（基础模式）"""
        agent = await self.workflow_manager.get_agent("assistant")

        try:
            async with agent:
                # 创建流式 LLM - 传递 LLM 配置
                llm = await create_streaming_llm(
                    agent=agent,
                    base_url=self._llm_config.base_url,
                    api_key=self._llm_config.api_key,
                    model=self._llm_config.model,
                )

                self.cli.print_thinking()

                # 使用流式回调
                result = await llm.generate_str_with_callbacks(
                    prompt=user_input,
                    request_params=RequestParams(
                        maxTokens=8000,
                        temperature=1,
                        use_history=True,
                        max_iterations=self._app_config.MAX_TOOL_ROUNDS,
                    ),
                    on_content=self.cli.print_streaming_chunk,
                    on_tool_call=self._on_tool_call,
                    on_tool_result=self._on_tool_result,
                    on_context_compression=self._on_context_compression,
                )

                # 刷新缓冲区
                self.cli.flush_buffer()
                self.cli.print_response_complete()

                # 显示本次对话的 Token 使用
                await self._show_conversation_tokens()

        except Exception as e:
            self.cli.print_error(f"处理对话时出错: {e}")

    async def _on_context_compression(self, compression_type: str, stats: dict):
        """上下文压缩通知回调"""
        self.cli.print_context_compression(compression_type, stats)

    async def _show_conversation_tokens(self):
        """显示最近一次对话的 Token 使用情况"""
        token_counter = self.app.context.token_counter
        if not token_counter:
            return

        try:
            # 获取当前使用情况（最近一次 LLM 调用）
            current_usage = await token_counter.get_current_usage()
            if current_usage and current_usage.total_tokens > 0:
                self.cli.print_info(
                    f"📊 本次对话: {current_usage.total_tokens:,} tokens "
                    f"(输入 {current_usage.input_tokens:,} / 输出 {current_usage.output_tokens:,})"
                )
        except Exception as e:
            # 静默失败，不影响正常对话流程
            pass

    async def _on_tool_result(self, tool_name: str, result: str):
        """工具执行结果回调"""
        # 截断过长的结果
        max_display = 500
        if len(result) > max_display:
            display = result[:max_display] + f"... (共 {len(result)} 字符)"
        else:
            display = result

        self.cli.print_tool_result(display)

    async def _process_with_workflow(self, user_input: str):
        """使用工作流处理（非基础模式）"""
        self.cli.print_thinking()

        try:
            result = await self.workflow_manager.process(user_input=user_input)

            # 渲染结果
            self.cli.print_markdown(result)
            self.cli.print_response_complete()

        except Exception as e:
            import traceback
            self.cli.print_error(f"工作流处理出错: {e}")
            self.cli.print_info("💡 尝试使用基础模式重试...")

            try:
                # 降级到基础模式
                await self._process_with_streaming(user_input)
            except Exception as fallback_error:
                self.cli.print_error(f"基础模式也失败: {fallback_error}")
                self.cli.print_error("=" * 50)
                self.cli.print_error("完整错误堆栈：")
                traceback_str = "".join(traceback.format_exception(type(e), e, e.__traceback__))
                self.cli.print_error(traceback_str)
                self.cli.print_error("=" * 50)

    async def _on_tool_call(self, tool_name: str, args: dict):
        """工具调用回调"""
        if not self.cli._tool_calls_count:
            self.cli.print_tool_call_start()
        self.cli.print_tool_call(tool_name, args)


async def main():
    """主入口"""
    app = MCPDemoApp()

    try:
        await app.run()
    except KeyboardInterrupt:
        app.cli.print_warning("\n程序已手动中断")
    except Exception as e:
        app.cli.print_error(f"\n程序异常退出: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
