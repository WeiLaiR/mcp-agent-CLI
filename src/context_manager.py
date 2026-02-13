"""
上下文管理器

管理对话历史，防止上下文过长：
- 自动压缩工具调用/返回消息
- 自动清理历史对话
- Token 计数和阈值控制
"""

import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field


@dataclass
class ConversationStats:
    """对话统计信息"""
    total_messages: int = 0
    user_messages: int = 0
    assistant_messages: int = 0
    tool_call_messages: int = 0
    tool_result_messages: int = 0
    compressed_messages: int = 0
    retention_count: int = 2  # 保留次数


class ContextManager:
    """上下文管理器"""

    def __init__(
        self,
        max_tokens: int = 150000,
        tool_compression_threshold: int = 500,
        retention_count: int = 2
    ):
        """
        初始化上下文管理器

        Args:
            max_tokens: 最大 token 数（超过则压缩）
            tool_compression_threshold: 工具消息压缩阈值（字符数）
            retention_count: 保留最近N次工具返回不压缩
        """
        self.max_tokens = max_tokens
        self.tool_compression_threshold = tool_compression_threshold
        self.retention_count = retention_count
        self.stats = ConversationStats()

        # 压缩提示词
        self.compression_prompt = """请将以下消息压缩为简洁的摘要，保留所有关键信息：

【压缩要求】
1. 保留所有关键数据、事实、结论
2. 省略细节、冗余描述
3. 使用简洁的语言
4. 保持原文的语言风格（中文保持中文）
5. 不要添加任何解释性文字，直接输出摘要

【原始消息】
{content}

【压缩后的摘要】"""

    def estimate_tokens(self, messages: List[Dict[str, Any]]) -> int:
        """
        估算消息列表的 token 数量

        使用简化估算：
- 中文：约 1.5 tokens/字符
- 英文：约 0.25 tokens/单词（或 0.3 tokens/字符）

        Args:
            messages: 消息列表

        Returns:
            估算的 token 数
        """
        total_chars = 0
        for msg in messages:
            if "content" in msg and msg["content"]:
                total_chars += len(str(msg["content"]))
            # 工具调用也计算
            if "tool_calls" in msg and msg["tool_calls"]:
                for tc in msg["tool_calls"]:
                    if "function" in tc:
                        fn = tc["function"]
                        if "arguments" in fn:
                            total_chars += len(str(fn["arguments"]))

        # 简化估算：假设 1 字符 = 1.5 tokens（保守估算）
        return int(total_chars * 1.5)

    def should_compress(self, messages: List[Dict[str, Any]]) -> bool:
        """判断是否需要压缩"""
        estimated_tokens = self.estimate_tokens(messages)
        return estimated_tokens > self.max_tokens

    def compress_tool_messages(
        self,
        messages: List[Dict[str, Any]],
        llm_compress_func: Optional[callable] = None
    ) -> List[Dict[str, Any]]:
        """
        压缩工具相关的消息

        压缩策略：
        1. 所有的 tool call message：如果长度超过阈值，标记为可压缩
        2. tool result message：保留最近的 retention_count 个，压缩更早的

        Args:
            messages: 消息列表
            llm_compress_func: 用于压缩的 LLM 函数（可选）

        Returns:
            压缩后的消息列表
        """
        if not llm_compress_func:
            # 没有提供压缩函数，直接返回原消息
            return messages

        new_messages = []
        tool_result_count = 0
        tool_result_indices = []  # 记录 tool result 消息的位置

        # 第一遍：识别 tool result 消息
        for i, msg in enumerate(messages):
            if msg.get("role") == "tool":
                tool_result_indices.append(i)

        # 计算需要保留的 tool result（最近的 retention_count 个）
        keep_tool_results = set()
        if tool_result_indices:
            keep_count = min(self.retention_count, len(tool_result_indices))
            keep_tool_results = set(tool_result_indices[-keep_count:])

        # 第二遍：处理消息
        for i, msg in enumerate(messages):
            role = msg.get("role", "")

            # 处理 tool call message（assistant 消息包含 tool_calls）
            if role == "assistant" and "tool_calls" in msg and msg["tool_calls"]:
                # 检查是否需要压缩
                should_compress_this = False
                for tc in msg["tool_calls"]:
                    if "function" in tc:
                        args = tc["function"].get("arguments", "")
                        if len(str(args)) > self.tool_compression_threshold:
                            should_compress_this = True
                            break

                if should_compress_this and llm_compress_func:
                    # 压缩 tool call 消息
                    compressed = self._compress_message(
                        json.dumps(msg, ensure_ascii=False),
                        llm_compress_func
                    )
                    if compressed:
                        new_msg = {
                            "role": "system",
                            "content": f"[工具调用摘要] {compressed}"
                        }
                        new_messages.append(new_msg)
                        self.stats.compressed_messages += 1
                        continue

            # 处理 tool result message
            elif role == "tool":
                # 检查是否在保留列表中
                if i in keep_tool_results:
                    # 保留原始消息
                    new_messages.append(msg)
                else:
                    # 需要压缩
                    content = str(msg.get("content", ""))
                    if len(content) > self.tool_compression_threshold and llm_compress_func:
                        compressed = self._compress_message(content, llm_compress_func)
                        if compressed:
                            new_msg = msg.copy()
                            new_msg["content"] = f"[工具返回摘要] {compressed}"
                            new_messages.append(new_msg)
                            self.stats.compressed_messages += 1
                            continue

                    # 如果内容不长或压缩失败，也保留（但标记）
                    new_messages.append(msg)

            # 其他消息保留
            else:
                new_messages.append(msg)

        return new_messages

    def clean_conversation_history(
        self,
        messages: List[Dict[str, Any]],
        llm_compress_func: Optional[callable] = None
    ) -> List[Dict[str, Any]]:
        """
        清理对话历史

        清理策略：
        1. 移除所有 tool call 和 tool result 消息
        2. 只保留 user 和 assistant 内容消息
        3. 如果还是太长，移除最早的对话

        Args:
            messages: 消息列表
            llm_compress_func: 用于压缩的 LLM 函数（可选）

        Returns:
            清理后的消息列表
        """
        # 第一步：只保留 user 和 assistant 的内容消息（移除 tool 相关）
        clean_messages = []
        for msg in messages:
            role = msg.get("role", "")
            if role in ["user", "assistant"]:
                # 移除 tool_calls 字段（如果有）
                if "tool_calls" in msg:
                    msg_copy = msg.copy()
                    msg_copy.pop("tool_calls", None)
                    # 如果没有 content 了，跳过
                    if "content" in msg_copy and msg_copy["content"]:
                        clean_messages.append(msg_copy)
                else:
                    clean_messages.append(msg)

        # 第二步：如果还是太长，逐步移除最早的对话
        max_iterations = 10  # 防止无限循环
        iteration = 0

        while (
            llm_compress_func
            and self.should_compress(clean_messages)
            and iteration < max_iterations
        ):
            iteration += 1

            # 找到最早的 user-assistant 对话对并移除
            removed = False
            new_clean = []

            # 跳过第一个对话对
            first_user_removed = False

            for i in range(0, len(clean_messages) - 1, 2):
                if not first_user_removed and i + 1 < len(clean_messages):
                    # 跳过这对（第一个 user 和对应的 assistant）
                    first_user_removed = True
                    removed = True
                    continue
                # 保留后续消息
                new_clean.extend(clean_messages[i:i+2])

            if removed:
                clean_messages = new_clean
            else:
                # 没有可移除的了，退出
                break

        return clean_messages

    def _compress_message(self, content: str, llm_compress_func: callable) -> Optional[str]:
        """
        使用 LLM 压缩单条消息

        Args:
            content: 要压缩的内容
            llm_compress_func: LLM 压缩函数

        Returns:
            压缩后的内容，失败返回 None
        """
        try:
            prompt = self.compression_prompt.format(content=content)
            result = llm_compress_func(prompt)
            if result:
                return result.strip()
        except Exception as e:
            print(f"压缩消息时出错: {e}")
        return None

    def get_stats(self) -> ConversationStats:
        """获取统计信息"""
        return self.stats


def get_context_manager() -> ContextManager:
    """获取全局上下文管理器实例"""
    from src.config import get_app_config

    app_config = get_app_config()

    # 创建或返回全局实例
    if not hasattr(get_context_manager, "_instance"):
        get_context_manager._instance = ContextManager(
            max_tokens=getattr(app_config, "MAX_CONTEXT_TOKENS", 150000),
            tool_compression_threshold=getattr(app_config, "TOOL_MESSAGE_COMPRESSION_THRESHOLD", 500),
            retention_count=getattr(app_config, "CONTEXT_RETENTION_COUNT", 2)
        )

    return get_context_manager._instance
