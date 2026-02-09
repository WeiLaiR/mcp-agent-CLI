"""
自定义流式 AugmentedLLM 实现

mcp-agent 原生的 OpenAIAugmentedLLM 不支持流式输出，
这个模块通过继承并扩展来实现流式功能。
"""

import json
import asyncio
from typing import Any, Optional, Union

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion, ChatCompletionChunk

from mcp_agent.workflows.llm.augmented_llm_openai import OpenAIAugmentedLLM
from mcp_agent.workflows.llm.augmented_llm import RequestParams, MessageT
from mcp_agent.logging.logger import get_logger


class StreamingOpenAIAugmentedLLM(OpenAIAugmentedLLM):
    """
    支持流式输出的 OpenAI Augmented LLM

    扩展了原生 OpenAIAugmentedLLM，添加流式输出功能。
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
        # 保存自定义配置
        self._custom_base_url = base_url
        self._custom_api_key = api_key
        self._custom_model = model
        self._custom_client: Optional[AsyncOpenAI] = None

        # 调用父类初始化（传递 agent 参数）
        super().__init__(agent=agent, **kwargs)

        # 如果需要，覆盖 OpenAI 客户端
        if base_url or api_key:
            self._setup_custom_client(base_url, api_key)

        # 如果需要，覆盖模型
        if model:
            self._model = model

    def _setup_custom_client(self, base_url: Optional[str], api_key: Optional[str]):
        """设置自定义 OpenAI 客户端"""
        client_kwargs = {}
        if base_url:
            client_kwargs["base_url"] = base_url
        if api_key:
            client_kwargs["api_key"] = api_key

        self._custom_client = AsyncOpenAI(**client_kwargs)

        # 覆盖父类的 _openai_client
        if hasattr(self, "_openai_client"):
            self._openai_client = self._custom_client

    def _get_openai_client(self) -> AsyncOpenAI:
        """获取 OpenAI 客户端"""
        if self._custom_client:
            return self._custom_client
        # 使用父类的客户端
        if hasattr(self, "_openai_client"):
            return self._openai_client
        # 回退到创建新客户端
        return AsyncOpenAI()

    async def generate_str_with_callbacks(
        self,
        prompt: Union[str, list],
        request_params: Optional[RequestParams] = None,
        on_content: Optional[callable] = None,
        on_tool_call: Optional[callable] = None,
        on_tool_result: Optional[callable] = None,
    ) -> str:
        """
        生成响应，并通过回调函数处理流式输出

        Args:
            prompt: 用户输入提示
            request_params: 请求参数
            on_content: 内容回调函数，接收 (content: str)
            on_tool_call: 工具调用回调函数，接收 (tool_name: str, args: dict)
            on_tool_result: 工具结果回调函数，接收 (tool_name: str, result: str)

        Returns:
            str: 完整的响应内容
        """
        logger = get_logger(__name__)

        if request_params is None:
            request_params = RequestParams()

        # 获取工具列表（从 agent）
        tools = None
        if hasattr(self, "agent") and self.agent:
            try:
                tools_list = await self.agent.list_tools()
                if tools_list and tools_list.tools:
                    # 转换为 OpenAI 格式
                    tools = self._convert_tools_to_openai(tools_list.tools)
            except Exception as e:
                logger.warning(f"Failed to get tools: {e}")

        # 准备消息
        messages = self._prepare_messages(prompt)

        # 准备 API 参数
        model = getattr(self, "_model", None) or request_params.model or "gpt-4o-mini"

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

        client = self._get_openai_client()

        full_content = ""
        tool_calls_buffer = {}
        iterations = 0
        max_iterations = getattr(request_params, "max_iterations", 10)

        try:
            while iterations < max_iterations:
                iterations += 1

                stream = await client.chat.completions.create(**params)

                current_content = ""
                current_tool_calls = {}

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

                # 如果有工具调用，执行它们
                if current_tool_calls:
                    # 构建新的消息列表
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

                            # 回调通知工具调用（支持 async 回调）
                            if on_tool_call:
                                try:
                                    args = json.loads(tc_data["arguments"])
                                    # 检查是否是 async 函数
                                    import inspect
                                    if inspect.iscoroutinefunction(on_tool_call):
                                        await on_tool_call(tc_data["name"], args)
                                    else:
                                        on_tool_call(tc_data["name"], args)
                                except json.JSONDecodeError:
                                    pass

                    messages.append(assistant_message)

                    # 执行工具调用
                    for tc_data in current_tool_calls.values():
                        if tc_data["name"]:
                            try:
                                # 使用 agent 的 call_tool 方法
                                result = await self.agent.call_tool(
                                    tc_data["name"],
                                    json.loads(tc_data["arguments"]) if tc_data["arguments"] else {}
                                )

                                # 格式化结果
                                result_str = self._format_tool_result(result)

                                # 回调通知工具结果（支持 async 回调）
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
                    break

        except Exception as e:
            error_msg = f"\n[错误] LLM 调用失败: {str(e)}"
            if on_content:
                on_content(error_msg)
            full_content += error_msg

        return full_content

    def _convert_tools_to_openai(self, mcp_tools):
        """将 MCP 工具转换为 OpenAI 格式"""
        openai_tools = []
        for tool in mcp_tools:
            openai_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.inputSchema,
                }
            })
        return openai_tools

    def _format_tool_result(self, result) -> str:
        """格式化工具执行结果"""
        if hasattr(result, "content"):
            if isinstance(result.content, list):
                return "\n".join(
                    item.text if hasattr(item, "text") else str(item)
                    for item in result.content
                )
            return str(result.content)
        return str(result)

    def _prepare_messages(self, prompt: Union[str, list]) -> list:
        """准备 API 请求的消息列表"""
        if isinstance(prompt, str):
            return [{"role": "user", "content": prompt}]
        elif isinstance(prompt, list):
            return prompt
        else:
            return [{"role": "user", "content": str(prompt)}]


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
    # 直接传递 agent 给构造函数
    llm = StreamingOpenAIAugmentedLLM(
        agent=agent,
        base_url=base_url,
        api_key=api_key,
        model=model,
    )

    return llm
