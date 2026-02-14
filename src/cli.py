"""
CLI 交互界面模块

提供基于 Rich 的命令行交互界面，支持：
- 流式输出渲染
- 工具调用状态显示
- Markdown 格式渲染
- 彩色输出
- 用户友好的工具描述
"""

import asyncio
import sys
from typing import Optional, Callable, Any

from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.text import Text
from rich.prompt import Prompt
from rich.live import Live
from rich.spinner import Spinner
from rich.table import Table
from rich.box import ROUNDED, HEAVY
from rich.syntax import Syntax


class CLIInterface:
    """CLI 交互界面"""

    # 工具名称到用户友好描述的映射
    TOOL_DESCRIPTIONS = {
        # 文件系统工具
        "read_file": ("📄 读取文件", "blue"),
        "write_file": ("✏️ 写入文件", "green"),
        "create_directory": ("📁 创建目录", "cyan"),
        "list_directory": ("📋 列出目录", "cyan"),
        "delete_file": ("🗑️ 删除文件", "red"),
        "move_file": ("🔄 移动文件", "yellow"),
        "search_files": ("🔍 搜索文件", "blue"),
        "get_file_info": ("ℹ️ 获取文件信息", "cyan"),
        "filesystem_readfile": ("📄 读取文件", "blue"),
        "filesystem_writefile": ("✏️ 写入文件", "green"),
        "filesystem_listdirectory": ("📋 列出目录", "cyan"),
        "filesystem_createdirectory": ("📁 创建目录", "cyan"),
        "filesystem_getfileinfo": ("ℹ️ 获取文件信息", "cyan"),

        # 链式思考工具
        "sequential_thinking": ("🧠 链式思考", "magenta"),

        # 通用工具
        "execute": ("⚡ 执行命令", "yellow"),
        "analyze": ("🔬 分析内容", "purple"),
    }

    def __init__(self, show_welcome: bool = True):
        self.console = Console()
        self._line_buffer = ""
        self._content_displayed = False
        self._tool_calls_count = 0

        if show_welcome:
            self.show_welcome()

    def _get_tool_display_info(self, tool_name: str) -> tuple[str, str]:
        """
        获取工具的显示信息

        Returns:
            (显示名称, 颜色)
        """
        return self.TOOL_DESCRIPTIONS.get(
            tool_name,
            (f"🔧 {tool_name}", "yellow")  # 默认显示
        )

    def _format_args_for_display(self, args: dict, tool_name: str) -> str:
        """
        格式化工具参数用于显示

        Args:
            args: 工具参数
            tool_name: 工具名称

        Returns:
            格式化后的参数字符串
        """
        if not args:
            return "(无参数)"

        # 根据工具类型优化参数显示
        if "file" in tool_name.lower() or "directory" in tool_name.lower():
            # 文件相关工具，重点显示路径
            if "path" in args:
                return f"路径: {args['path']}"
            elif "directory" in args:
                return f"目录: {args['directory']}"

        # 默认格式：显示前几个参数
        items = list(args.items())[:3]
        formatted = []
        for key, value in items:
            value_str = str(value)
            if len(value_str) > 50:
                value_str = value_str[:50] + "..."
            formatted.append(f"{key}={value_str}")
        return ", ".join(formatted)

    def show_welcome(self, extra_info: str = "") -> None:
        """显示欢迎信息"""
        welcome_text = (
            "[bold magenta]MCP Agent 交互系统 (基于 mcp-agent 框架)[/bold magenta]\n"
        )

        config_info = (
            f"[dim]支持工作流: [bold cyan]Basic[/bold cyan] | [bold cyan]Orchestrator[/bold cyan] | [bold cyan]Parallel[/bold cyan] | [bold cyan]Router[/bold cyan][/dim]\n"
        )

        self.console.print(Panel(
            welcome_text + config_info + extra_info,
            expand=False
        ))
        self.console.print(
            "输入 [bold cyan]exit[/bold cyan] / [bold cyan]quit[/bold cyan] / [bold cyan]q[/bold cyan] 退出\n"
            "输入 [bold cyan]/workflow[/bold cyan] 切换工作流模式\n"
            "输入 [bold cyan]/help[/bold cyan] 查看更多命令\n"
        )
        self.console.print("─" * 70)

    def show_help(self) -> None:
        """显示帮助信息"""
        help_table = Table(title="可用命令")
        help_table.add_column("命令", style="cyan")
        help_table.add_column("说明")

        commands = [
            ("exit, quit, q", "退出程序"),
            ("/workflow", "切换工作流模式 (basic/orchestrator/parallel/router)"),
            ("/mode", "显示当前工作流模式"),
            ("/status", "显示系统状态"),
            ("/help", "显示此帮助信息"),
            ("/clear", "清屏"),
        ]

        for cmd, desc in commands:
            help_table.add_row(cmd, desc)

        self.console.print(help_table)

    def get_user_input(self) -> str:
        """获取用户输入 - 使用标准输入避免与日志冲突"""
        import sys
        try:
            # 使用标准 print 输出提示符，避免 Rich 的渲染问题
            sys.stdout.write("\r\033[K")  # 清除当前行
            sys.stdout.flush()
            # 直接使用 print 显示提示符
            print("You", end=": ", flush=True)
            user_input = sys.stdin.readline()
            if not user_input:  # EOF
                return "exit"
            return user_input.rstrip("\n\r")
        except (EOFError, KeyboardInterrupt):
            return "exit"
        except Exception as e:
            # 出错时返回空字符串
            return ""

    def print_thinking(self) -> None:
        """显示思考中状态"""
        self.console.print("\n[bold green]思考中...[/bold green]\n")

    def print_streaming_line(self, line: str) -> None:
        """
        打印流式输出的一行

        Args:
            line: 要输出的行内容
        """
        self.console.print(line)

    def print_streaming_chunk(self, chunk: str) -> None:
        """
        打印流式输出的文本块（不自动换行）

        Args:
            chunk: 要输出的文本块
        """
        self._line_buffer += chunk

        # 检测并输出完整的行
        while "\n" in self._line_buffer:
            line, self._line_buffer = self._line_buffer.split("\n", 1)
            self.console.print(line)
            self._content_displayed = True

    def flush_buffer(self) -> None:
        """输出缓冲区剩余内容"""
        if self._line_buffer:
            self.console.print(self._line_buffer)
            self._line_buffer = ""

    def print_tool_call_start(self) -> None:
        """显示工具调用开始"""
        self._tool_calls_count += 1
        # 添加分隔线，区分正文和工具调用
        self.console.print()

    def print_tool_call(self, tool_name: str, args: dict) -> None:
        """
        显示单个工具调用 - 用户友好的格式

        Args:
            tool_name: 工具名称
            args: 工具参数
        """
        # 获取友好的显示名称和颜色
        display_name, color = self._get_tool_display_info(tool_name)

        # 格式化参数
        args_display = self._format_args_for_display(args, tool_name)

        # 使用 Panel 显示工具调用信息
        self.console.print(Panel(
            f"[{color}]{display_name}[/]\n"
            f"[dim]参数: {args_display}[/dim]",
            title="[bold]🔧 工具调用[/bold]",
            title_align="left",
            border_style=color,
            box=ROUNDED,
            padding=(0, 1),
        ))

    def print_tool_result(self, result: str, max_display: int = 800) -> None:
        """
        显示工具执行结果 - 用户友好的格式

        Args:
            result: 结果字符串
            max_display: 最大显示字符数
        """
        # 如果结果过长，截断并提示
        if len(result) > max_display:
            display = result[:max_display]
            truncated = True
        else:
            display = result
            truncated = False

        # 清理结果中的控制字符
        import re
        display = re.sub(r'\x1b\[[0-9;]*m', '', display)  # 移除 ANSI 转义序列
        display = display.replace('\r\n', '\n').replace('\r', '\n')  # 统一换行符

        # 使用 Panel 显示结果
        result_text = display
        if truncated:
            result_text += f"\n\n[dim]... (结果已截断，共 {len(result)} 字符)[/dim]"

        self.console.print(Panel(
            result_text,
            title="[bold]📋 执行结果[/bold]",
            title_align="left",
            border_style="dim",
            box=ROUNDED,
            padding=(0, 1),
        ))

    def print_response_complete(self) -> None:
        """显示响应完成"""
        self.console.print("\n[dim]──[/dim] 响应完成 [dim]──[/dim]\n")

    def print_error(self, error: str) -> None:
        """显示错误信息"""
        from rich.text import Text
        text = Text()
        text.append("错误: ", style="bold red")
        text.append(error)
        self.console.print(text)

    def print_warning(self, warning: str) -> None:
        """显示警告信息"""
        from rich.text import Text
        text = Text()
        text.append("⚠️ ", style="bold yellow")
        text.append(warning)
        self.console.print(text)

    def print_info(self, info: str) -> None:
        """显示信息"""
        from rich.text import Text
        text = Text()
        text.append(info, style="dim")
        self.console.print(text)

    def print_success(self, message: str) -> None:
        """显示成功信息"""
        from rich.text import Text
        text = Text()
        text.append("✓ ", style="bold green")
        text.append(message)
        self.console.print(text)

    def print_markdown(self, markdown_text: str) -> None:
        """
        渲染并显示 Markdown 内容

        Args:
            markdown_text: Markdown 文本
        """
        md = Markdown(markdown_text)
        self.console.print(md)

    def clear(self) -> None:
        """清屏"""
        self.console.clear()

    def print_status(self, status_info: dict) -> None:
        """
        显示系统状态

        Args:
            status_info: 状态信息字典
        """
        status_table = Table(title="系统状态")
        status_table.add_column("项", style="cyan")
        status_table.add_column("值")

        for key, value in status_info.items():
            status_table.add_row(key, str(value))

        self.console.print(status_table)

    def print_workflow_mode(self, mode: str, current_mode: str = None) -> None:
        """显示当前工作流模式"""
        current = current_mode or mode
        self.console.print(f"[dim]当前工作流模式: [bold green]{current}[/bold green][/dim]\n")

    def show_workflow_menu(self, current_mode: str) -> Optional[str]:
        """
        显示工作流选择菜单

        Returns:
            选择的模式名称，如果用户取消则返回 None
        """
        modes = [
            ("basic", "基础模式", "单 Agent + 流式输出", "★"),
            ("orchestrator", "编排器", "动态规划 + 多 Agent", "★★"),
            ("parallel", "并行模式", "多 Agent 并行分析", "★★"),
            ("router", "路由模式", "智能任务分流", "★★"),
        ]

        self.console.print("\n[bold cyan]📋 选择工作流模式[/bold cyan]")

        for i, (mode_id, name, desc, stars) in enumerate(modes, 1):
            is_current = (mode_id == current_mode)
            current_mark = "[bold green]→[/bold green] " if is_current else "  "
            star_color = "yellow" if is_current else "dim"
            self.console.print(
                f"  {current_mark}[bold cyan]{i}.[/bold cyan] {name}\n"
                f"      [dim]{desc}[/dim]\n"
                f"      [{star_color}]{stars}[/{star_color}]"
            )

        self.console.print("\n[dim]使用 [bold cyan]1-4[/bold cyan] 数字键切换，[bold cyan]0/Q[/bold cyan] 取消[/dim]\n")

        import sys
        try:
            while True:
                sys.stdout.write("\033[K> ")  # 显示提示符
                sys.stdout.flush()
                choice = sys.stdin.readline().strip().lower()

                if not choice or choice in ('0', 'q', 'quit', 'exit'):
                    self.console.print("[dim]已取消[/dim]")
                    return None
                elif choice.isdigit() and '1' <= choice <= str(len(modes)):
                    selected_mode = modes[int(choice) - 1][0]
                    self.console.print(f"[bold green]✓ 已切换到: {selected_mode}[/bold green]\n")
                    return selected_mode
                else:
                    self.console.print("[yellow]⚠️ 无效选择，请输入 1-4 或 0 取消[/]")
        except (EOFError, KeyboardInterrupt):
            self.console.print("\n[dim]已取消[/dim]")
            return None

    def clear(self) -> None:
        """清屏"""
        self.console.clear()

    def print_goodbye(self) -> None:
        """显示告别信息"""
        self.console.print("[yellow]再见～[/yellow]")

    def print_context_compression(
        self,
        compression_type: str = "tool_messages",
        stats: Optional[dict] = None
    ) -> None:
        """
        显示上下文压缩通知 - 类似工具调用的样式

        Args:
            compression_type: 压缩类型 (tool_messages / conversation_history)
            stats: 压缩统计信息
        """
        if compression_type == "tool_messages":
            title = "[bold]📦 上下文压缩[/bold]"
            color = "yellow"
            content = (
                f"[{color}]⚡ 上下文过长，已自动压缩工具消息[/]\n\n"
                f"[dim]✓ 压缩过长的工具调用参数[/]\n"
                f"[dim]✓ 压缩较早的工具返回结果[/]\n"
                f"[dim]✓ 保留最近 {stats.get('retention_count', 2)} 次工具返回[/]\n\n"
                f"[cyan]💡 关键信息已保留，对话可正常继续[/]"
            )
        elif compression_type == "conversation_history":
            title = "[bold]🧹 对话清理[/bold]"
            color = "blue"
            content = (
                f"[{color}]🧹 新对话，已清理历史上下文[/]\n\n"
                f"[dim]✓ 移除所有工具调用/返回消息[/]\n"
                f"[dim]✓ 只保留用户问答历史[/]\n\n"
                f"[cyan]💡 节省 tokens，提升响应速度[/]"
            )
        else:
            title = "[bold]🔄 上下文管理[/bold]"
            color = "cyan"
            content = "[cyan]上下文已优化，继续对话...[/]"

        # 使用 Panel 显示压缩通知
        self.console.print(Panel(
            content,
            title=title,
            title_align="left",
            border_style=color,
            box=ROUNDED,
            padding=(0, 1),
        ))
