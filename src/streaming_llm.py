"""
流式 AugmentedLLM 实现 - 基于 mcp-agent 框架优化

扩展 mcp-agent 的 OpenAIAugmentedLLM 以支持流式输出。
此实现复用框架的配置和工具管理，仅添加流式功能。
"""

import json
import asyncio
from typing import Any, Optional, Union

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionChunk

from mcp_agent.workflows.llm.augmented_llm_openai import OpenAIAugmentedLLM
from mcp_agent.workflows.llm.augmented_llm import RequestParams, MessageT
from mcp_agent.logging.logger import get_logger

# 导入上下文管理器
try:
    from src.context_manager import get_context_manager
    CONTEXT_MANAGER_AVAILABLE = True
except ImportError:
    CONTEXT_MANAGER_AVAILABLE = False
    get_context_manager = None


class StreamingOpenAIAugmentedLLM(OpenAIAugmentedLLM):
    """
    支持流式输出的 OpenAI Augmented LLM

    扩展原生 OpenAIAugmentedLLM，添加流式输出功能。
    保留自定义 LLM 配置支持（base_url、api_key、model）。
    """

    def __init__(
        self,
        agent=None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> None:
        """
        初始化流式 LLM

        Args:
            agent: MCP Agent 实例
            base_url: 自定义 API base URL
            api_key: 自定义 API key
            model: 自定义模型名称
            **kwargs: 其他参数传递给父类
        """
        # 保存自定义配置（用于兼容）
        self._custom_base_url = base_url
        self._custom_api_key = api_key
        self._custom_model = model

        # 更新 context.config.openai（如果 context 可用）
        context = kwargs.get('context')
        if context and hasattr(context, 'config') and hasattr(context.config, 'openai'):
            if api_key:
                context.config.openai.api_key = api_key
            if base_url:
                context.config.openai.base_url = base_url
            if model:
                context.config.openai.default_model = model

        # 调用父类初始化
        super().__init__(agent=agent, **kwargs)

    async def generate_str_with_callbacks(
        self,
        prompt: Union[str, list],
        request_params: Optional[RequestParams] = None,
        on_content: Optional[callable] = None,
        on_tool_call: Optional[callable] = None,
        on_tool_result: Optional[callable] = None,
        on_context_compression: Optional[callable] = None,
    ) -> str:
        """
        生成响应，并通过回调函数处理流式输出

        Args:
            prompt: 用户输入提示
            request_params: 请求参数
            on_content: 内容回调函数，接收 (content: str)
            on_tool_call: 工具调用回调函数，接收 (tool_name: str, args: dict)
            on_tool_result: 工具结果回调函数，接收 (tool_name: str, result: str)
            on_context_compression: 上下文压缩回调函数，接收 (compression_type: str, stats: dict)

        Returns:
            str: 完整的响应内容
        """
        logger = get_logger(__name__)

        if request_params is None:
            request_params = self.default_request_params or RequestParams()

        # 获取工具列表
        tools = None
        if hasattr(self, "agent") and self.agent:
            try:
                tools_list = await self.agent.list_tools()
                if tools_list and tools_list.tools:
                    tools = [
                        {
                            "type": "function",
                            "function": {
                                "name": tool.name,
                                "description": tool.description or "",
                                "parameters": tool.inputSchema,
                            }
                        }
                        for tool in tools_list.tools
                    ]
            except Exception as e:
                logger.warning(f"Failed to get tools: {e}")

        # 准备消息
        messages = self._prepare_messages_with_history(prompt, request_params)

        # 上下文管理：检查是否需要压缩
        if CONTEXT_MANAGER_AVAILABLE and isinstance(prompt, str):
            context_manager = get_context_manager()
            if context_manager.should_compress(messages):
                old_count = len(messages)
                messages = context_manager.clean_conversation_history(
                    messages,
                    llm_compress_func=lambda p: self._simple_compress(p, request_params)
                )
                if len(messages) < old_count and on_context_compression:
                    try:
                        import inspect
                        if inspect.iscoroutinefunction(on_context_compression):
                            await on_context_compression("conversation_history", {})
                        else:
                            on_context_compression("conversation_history", {})
                    except Exception:
                        pass

        # 获取模型和客户端
        model = self._get_model(request_params)
        client = self._get_openai_client()

        # 准备 API 参数
        params = {
            "model": model,
            "messages": messages,
            "stream": True,
        }

        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"

        if request_params.temperature is not None:
            params["temperature"] = request_params.temperature
        if request_params.maxTokens is not None:
            params["max_tokens"] = request_params.maxTokens

        full_content = ""
        iterations = 0
        max_iterations = getattr(request_params, "max_iterations", 10)

        try:
            while iterations < max_iterations:
                iterations += 1

                # 上下文管理：工具消息过多时压缩
                if CONTEXT_MANAGER_AVAILABLE and iterations > 2:
                    context_manager = get_context_manager()
                    if context_manager.should_compress(messages):
                        old_count = len(messages)
                        messages = context_manager.compress_tool_messages(
                            messages,
                            llm_compress_func=lambda p: self._simple_compress(p, request_params)
                        )
                        if len(messages) < old_count and on_context_compression:
                            try:
                                stats = context_manager.get_stats().__dict__
                                import inspect
                                if inspect.iscoroutinefunction(on_context_compression):
                                    await on_context_compression("tool_messages", stats)
                                else:
                                    on_context_compression("tool_messages", stats)
                            except Exception:
                                pass
                        params["messages"] = messages

                stream = await client.chat.completions.create(**params)

                current_content = ""
                current_tool_calls = {}
                iteration_input_tokens = 0
                iteration_output_tokens = 0

                # 处理流式响应
                async for chunk in stream:
                    if not chunk.choices:
                        continue

                    delta = chunk.choices[0].delta

                    # 处理文本内容
                    if delta.content:
                        content = delta.content
                        current_content += content
                        full_content += content
                        if on_content:
                            on_content(content)

                    # 处理工具调用
                    if delta.tool_calls:
                        for tc in delta.tool_calls:
                            idx = tc.index
                            if idx not in current_tool_calls:
                                current_tool_calls[idx] = {
                                    "id": tc.id or f"call_{iterations}_{idx}",
                                    "name": "",
                                    "arguments": ""
                                }

                            if tc.function:
                                if tc.function.name:
                                    current_tool_calls[idx]["name"] = tc.function.name
                                if tc.function.arguments:
                                    current_tool_calls[idx]["arguments"] += tc.function.arguments or ""

                    # 记录 token 使用（流式响应的最后一块包含 usage 信息）
                    if hasattr(chunk, 'usage') and chunk.usage:
                        iteration_input_tokens = chunk.usage.prompt_tokens or 0
                        iteration_output_tokens = chunk.usage.completion_tokens or 0

                # 处理工具调用
                if current_tool_calls:
                    # 构建助手消息
                    assistant_message = {
                        "role": "assistant",
                        "content": current_content or None,
                        "tool_calls": []
                    }

                    for tc_data in current_tool_calls.values():
                        if tc_data["name"]:
                            tool_call_entry = {
                                "id": tc_data["id"],
                                "type": "function",
                                "function": {
                                    "name": tc_data["name"],
                                    "arguments": tc_data["arguments"]
                                }
                            }
                            assistant_message["tool_calls"].append(tool_call_entry)

                            # 回调通知工具调用
                            if on_tool_call:
                                try:
                                    args = json.loads(tc_data["arguments"])
                                    import inspect
                                    if inspect.iscoroutinefunction(on_tool_call):
                                        await on_tool_call(tc_data["name"], args)
                                    else:
                                        on_tool_call(tc_data["name"], args)
                                except json.JSONDecodeError:
                                    pass

                    messages.append(assistant_message)

                    # 执行工具调用 - 使用框架的 execute_tool_call
                    for tc_data in current_tool_calls.values():
                        if tc_data["name"]:
                            try:
                                # 使用框架的工具执行方法
                                from openai.types.chat import ChatCompletionMessageToolCall

                                tool_call = ChatCompletionMessageToolCall(
                                    id=tc_data["id"],
                                    type="function",
                                    function={
                                        "name": tc_data["name"],
                                        "arguments": tc_data["arguments"]
                                    }
                                )

                                tool_result = await self.execute_tool_call(tool_call)

                                # 格式化结果
                                result_str = self._format_tool_result_content(tool_result)

                                # 回调通知工具结果
                                if on_tool_result:
                                    import inspect
                                    if inspect.iscoroutinefunction(on_tool_result):
                                        await on_tool_result(tc_data["name"], result_str)
                                    else:
                                        on_tool_result(tc_data["name"], result_str)

                                # 添加工具消息
                                messages.append({
                                    "role": "tool",
                                    "tool_call_id": tc_data["id"],
                                    "name": tc_data["name"],
                                    "content": result_str
                                })

                            except Exception as e:
                                error_msg = f"Tool execution error: {str(e)}"
                                if on_tool_result:
                                    import inspect
                                    if inspect.iscoroutinefunction(on_tool_result):
                                        await on_tool_result(tc_data["name"], error_msg)
                                    else:
                                        on_tool_result(tc_data["name"], error_msg)
                                messages.append({
                                    "role": "tool",
                                    "tool_call_id": tc_data["id"],
                                    "name": tc_data["name"],
                                    "content": error_msg
                                })

                    # 继续下一轮对话
                    continue
                else:
                    # 没有工具调用，结束循环
                    # 记录本次迭代的 token 使用
                    if self.context and self.context.token_counter:
                        try:
                            await self.context.token_counter.record_usage(
                                input_tokens=iteration_input_tokens,
                                output_tokens=iteration_output_tokens,
                                model_name=params.get("model", self._custom_model or "unknown"),
                                provider=self.provider,
                            )
                        except Exception:
                            pass  # 静默失败，不影响正常对话
                    break

                # 记录 token 使用（有工具调用的情况）
                if self.context and self.context.token_counter and (iteration_input_tokens or iteration_output_tokens):
                    try:
                        await self.context.token_counter.record_usage(
                            input_tokens=iteration_input_tokens,
                            output_tokens=iteration_output_tokens,
                            model_name=params.get("model", self._custom_model or "unknown"),
                            provider=self.provider,
                        )
                    except Exception:
                        pass  # 静默失败，不影响正常对话

                # 更新框架的历史记录
                if request_params.use_history:
                    from mcp_agent.workflows.llm.multipart_converter_openai import OpenAIConverter
                    framework_messages = OpenAIConverter.convert_mixed_messages_to_openai(messages)
                    self.history.set(framework_messages)

        except Exception as e:
            error_msg = f"\n[错误] LLM 调用失败: {str(e)}"
            if on_content:
                on_content(error_msg)
            full_content += error_msg

        return full_content

    def _prepare_messages_with_history(
        self,
        prompt: Union[str, list],
        request_params: RequestParams
    ) -> list:
        """准备包含历史记录的消息列表"""
        messages = []

        # 添加系统提示
        system_prompt = self.instruction or request_params.systemPrompt
        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt
            })

        # 添加历史消息
        if request_params.use_history:
            history = self.history.get()
            for msg in history:
                if isinstance(msg, dict):
                    messages.append(msg)
                elif hasattr(msg, "role"):
                    msg_dict = {"role": msg.role}
                    if hasattr(msg, "content") and msg.content:
                        msg_dict["content"] = msg.content
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        msg_dict["tool_calls"] = msg.tool_calls
                    if hasattr(msg, "tool_call_id") and msg.tool_call_id:
                        msg_dict["tool_call_id"] = msg.tool_call_id
                    if hasattr(msg, "name") and msg.name:
                        msg_dict["name"] = msg.name
                    messages.append(msg_dict)

        # 添加当前用户消息
        if isinstance(prompt, str):
            messages.append({"role": "user", "content": prompt})
        elif isinstance(prompt, list):
            messages.extend(prompt)
        else:
            messages.append({"role": "user", "content": str(prompt)})

        return messages

    def _get_model(self, request_params: RequestParams) -> str:
        """获取模型名称 - 优先使用自定义配置"""
        # 优先级：自定义 model > request_params > 框架默认值
        if self._custom_model:
            return self._custom_model
        if request_params and request_params.model:
            return request_params.model
        # 尝试使用框架的 select_model
        if hasattr(self, 'select_model'):
            try:
                import asyncio
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # 如果在异步上下文中，使用 create_task
                    task = asyncio.create_task(self.select_model(request_params))
                    return task
            except Exception:
                pass
        # 降级到框架默认值
        if hasattr(self, 'default_request_params') and self.default_request_params:
            return self.default_request_params.model or "gpt-4o-mini"
        return "gpt-4o-mini"

    def _get_openai_client(self) -> AsyncOpenAI:
        """获取 OpenAI 客户端 - 优先使用自定义配置"""
        client_kwargs = {}

        # 优先使用自定义配置
        if self._custom_base_url:
            client_kwargs["base_url"] = self._custom_base_url
        elif self.context and hasattr(self.context, 'config'):
            config = self.get_provider_config(self.context)
            if config and config.base_url:
                client_kwargs["base_url"] = config.base_url

        if self._custom_api_key:
            client_kwargs["api_key"] = self._custom_api_key
        elif self.context and hasattr(self.context, 'config'):
            config = self.get_provider_config(self.context)
            if config and config.api_key:
                client_kwargs["api_key"] = config.api_key

        # 添加其他框架配置
        if self.context and hasattr(self.context, 'config'):
            config = self.get_provider_config(self.context)
            if config:
                if hasattr(config, "http_client") and config.http_client:
                    client_kwargs["http_client"] = config.http_client
                if hasattr(config, "default_headers") and config.default_headers:
                    client_kwargs["default_headers"] = config.default_headers

        return AsyncOpenAI(**client_kwargs)

    async def _simple_compress(self, content: str, request_params: RequestParams) -> Optional[str]:
        """简单的压缩辅助函数（使用 LLM）"""
        try:
            if not CONTEXT_MANAGER_AVAILABLE:
                return None

            context_manager = get_context_manager()
            prompt = context_manager.compression_prompt.format(content=content)

            # 获取模型和客户端
            model = self._get_model(request_params)
            client = self._get_openai_client()

            # 简化调用（非流式，低温度）
            response = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=3000
            )

            if response.choices and response.choices[0].message.content:
                return response.choices[0].message.content.strip()
        except Exception as e:
            logger = get_logger(__name__)
            logger.warning(f"压缩内容时出错: {e}")
        return None

    def _format_tool_result_content(self, result) -> str:
        """格式化工具执行结果（带长度限制）"""
        from src.config import get_app_config

        app_config = get_app_config()
        max_length = app_config.MAX_TOOL_RESULT_LENGTH

        # 提取结果内容
        if hasattr(result, "content"):
            if isinstance(result.content, list):
                content = "\n".join(
                    item.text if hasattr(item, "text") else str(item)
                    for item in result.content
                )
            elif isinstance(result.content, str):
                content = result.content
            else:
                content = str(result.content)
        else:
            content = str(result)

        # 截断过长的内容
        if len(content) > max_length:
            truncated = content[:max_length]
            chars_remaining = len(content) - max_length
            warning = f"\n\n[⚠️ 内容已截断] 工具返回内容过长（{len(content)} 字符），已截断为 {max_length} 字符。" \
                      f"剩余 {chars_remaining} 字符未显示。如需查看完整内容，请再次调用相同工具。"
            return truncated + warning

        return content


async def create_streaming_llm(
    agent,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
) -> StreamingOpenAIAugmentedLLM:
    """
    创建流式 LLM 实例的便捷函数

    Args:
        agent: MCP Agent 实例
        base_url: API base URL
        api_key: API key
        model: 模型名称

    Returns:
        StreamingOpenAIAugmentedLLM 实例
    """
    # 直接传递参数给构造函数
    llm = StreamingOpenAIAugmentedLLM(
        agent=agent,
        base_url=base_url,
        api_key=api_key,
        model=model,
    )

    return llm
