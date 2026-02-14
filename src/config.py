"""
统一配置管理模块

配置加载优先级（从高到低）：
1. 环境变量
2. mcp_agent.config.yaml
3. mcp_agent.secrets.yaml
4. 默认值（仅作为最后的降级方案）
"""

import os
from pathlib import Path
from typing import Optional


class LLMConfig:
    """LLM 配置类"""

    # 环境变量名称
    ENV_BASE_URL = "MCP_LLM_BASE_URL"
    ENV_MODEL = "MCP_LLM_MODEL"
    ENV_API_KEY = "MCP_LLM_API_KEY"

    # 默认值（仅作为降级方案，不应依赖）
    DEFAULT_BASE_URL = None
    DEFAULT_MODEL = "GPT‑5.3-Codex"
    DEFAULT_API_KEY = None

    def __init__(self):
        self._base_url: Optional[str] = None
        self._model: Optional[str] = None
        self._api_key: Optional[str] = None
        self._config_dir: Optional[Path] = None

    def _locate_config_dir(self) -> Path:
        """定位配置文件目录

        对于 npm 全局安装：
        1. 首先尝试全局用户配置目录
        2. 如果没有，尝试从当前工作目录向上查找（开发环境）
        3. 最后返回当前目录

        注意：npm 包中的默认配置（mcp_agent.config.yaml）始终会被加载
        """
        if self._config_dir is not None:
            return self._config_dir

        import os

        # 1. 检查全局用户配置目录（npm 全局安装时的用户配置）
        if os.name == 'nt':  # Windows
            global_config = Path(os.path.expanduser(r'~\AppData\Roaming\mcp-agent-cli'))
        else:  # Unix-like
            global_config = Path(os.path.expanduser('~/.local/share/mcp-agent-cli'))

        # 检查全局用户配置目录是否存在用户配置文件
        if (global_config / "mcp_agent.user.config.yaml").exists():
            self._config_dir = global_config
            return global_config

        # 2. 从当前目录向上查找配置文件（开发环境）
        current = Path.cwd()
        for parent in [current] + list(current.parents):
            if (parent / "mcp_agent.config.yaml").exists() or \
               (parent / "mcp_agent.user.config.yaml").exists():
                self._config_dir = parent
                return parent

        # 3. 如果都找不到，使用全局配置目录（用户可以在那里创建配置）
        self._config_dir = global_config
        return global_config

    def _get_npm_package_dir(self) -> Path:
        """获取 npm 包安装目录（用于加载默认配置）"""
        import os
        import sys

        # 尝试从模块路径定位
        # 如果是从 npm 安装的，模块应该在 npm 包目录中
        module_file = Path(__file__).resolve()
        npm_package_root = module_file.parent.parent

        # 验证是否是 npm 包目录（检查是否有 package.json）
        if (npm_package_root / "package.json").exists():
            return npm_package_root

        # 如果找不到，返回空路径
        return Path()

    def _load_yaml_config(self, filename: str) -> dict:
        """加载 YAML 配置文件

        配置加载优先级（从低到高，后面的覆盖前面的）：
        1. npm 包默认配置（mcp_agent.config.yaml）- 基础配置
        2. 全局用户配置（~/.local/share/mcp-agent-cli/mcp_agent.user.config.yaml）
        3. 项目配置（当前工作目录的 mcp_agent.config.yaml 或 mcp_agent.user.config.yaml）
        4. 密钥配置（mcp_agent.secrets.yaml）- 最高优先级
        """
        import yaml
        import os

        # 确保 _config_dir 已初始化
        if self._config_dir is None:
            self._locate_config_dir()

        result = {}

        # 1. 加载 npm 包默认配置（基础配置）
        npm_package_dir = self._get_npm_package_dir()
        if npm_package_dir.exists():
            npm_config = npm_package_dir / "mcp_agent.config.yaml"
            if npm_config.exists():
                try:
                    with open(npm_config, "r", encoding="utf-8") as f:
                        config = yaml.safe_load(f) or {}
                        result = self._deep_merge(result, config)
                except Exception:
                    pass

        # 2. 加载全局用户配置
        if os.name == 'nt':  # Windows
            global_config_dir = Path(os.path.expanduser(r'~\AppData\Roaming\mcp-agent-cli'))
        else:  # Unix-like
            global_config_dir = Path(os.path.expanduser('~/.local/share/mcp-agent-cli'))

        global_user_config = global_config_dir / "mcp_agent.user.config.yaml"
        if global_user_config.exists():
            try:
                with open(global_user_config, "r", encoding="utf-8") as f:
                    config = yaml.safe_load(f) or {}
                    result = self._deep_merge(result, config)
            except Exception:
                pass

        # 3. 加载项目配置（如果与 npm 包配置不同）
        # 注意：在开发环境中，_config_dir 和 npm_package_dir 可能相同
        # 但仍然需要加载配置文件
        project_config = self._config_dir / filename
        if project_config.exists():
            try:
                with open(project_config, "r", encoding="utf-8") as f:
                    config = yaml.safe_load(f) or {}
                    result = self._deep_merge(result, config)
            except Exception:
                pass

        # 4. 加载密钥配置（最高优先级）
        # 先检查全局配置目录
        global_secrets = global_config_dir / "mcp_agent.secrets.yaml"
        if global_secrets.exists():
            try:
                with open(global_secrets, "r", encoding="utf-8") as f:
                    config = yaml.safe_load(f) or {}
                    result = self._deep_merge(result, config)
            except Exception:
                pass

        # 再检查项目配置目录
        project_secrets = self._config_dir / "mcp_agent.secrets.yaml"
        if project_secrets.exists():
            try:
                with open(project_secrets, "r", encoding="utf-8") as f:
                    config = yaml.safe_load(f) or {}
                    result = self._deep_merge(result, config)
            except Exception:
                pass

        return result

    def _deep_merge(self, base: dict, update: dict) -> dict:
        """深度合并两个字典"""
        result = base.copy()
        for key, value in update.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        return result

    def _get_from_config(self) -> dict:
        """从配置文件获取 LLM 配置"""
        config = self._load_yaml_config("mcp_agent.config.yaml")
        secrets = self._load_yaml_config("mcp_agent.secrets.yaml")

        # 合并配置（secrets 优先，跳过 null 值）
        def update_without_null(target: dict, source: dict) -> None:
            """更新字典，跳过 null 值"""
            for key, value in source.items():
                if value is not None:
                    target[key] = value

        llm_config = {}
        if "openai" in config:
            update_without_null(llm_config, config["openai"])
        if "llm" in config:
            update_without_null(llm_config, config["llm"])
        if "openai" in secrets:
            update_without_null(llm_config, secrets["openai"])
        if "llm" in secrets:
            update_without_null(llm_config, secrets["llm"])

        return llm_config

    @property
    def base_url(self) -> str:
        """获取 LLM Base URL"""
        if self._base_url is None:
            # 优先级 1: MCP_LLM_* 环境变量（向后兼容）
            if self.ENV_BASE_URL in os.environ:
                self._base_url = os.environ[self.ENV_BASE_URL]
            # 优先级 2: OPENAI_* 环境变量（mcp-agent 标准）
            elif self.ENV_OPENAI_BASE_URL in os.environ:
                self._base_url = os.environ[self.ENV_OPENAI_BASE_URL]
            else:
                # 优先级 3: 配置文件
                config = self._get_from_config()
                self._base_url = config.get("base_url") or self.DEFAULT_BASE_URL

        return self._base_url

    @property
    def model(self) -> str:
        """获取 LLM 模型名称"""
        if self._model is None:
            # 优先级 1: MCP_LLM_* 环境变量（向后兼容）
            if self.ENV_MODEL in os.environ:
                self._model = os.environ[self.ENV_MODEL]
            # 优先级 2: OPENAI_* 环境变量（mcp-agent 标准）
            elif self.ENV_OPENAI_MODEL in os.environ:
                self._model = os.environ[self.ENV_OPENAI_MODEL]
            else:
                # 优先级 3: 配置文件
                config = self._get_from_config()
                self._model = config.get("model") or config.get("default_model") or self.DEFAULT_MODEL

        return self._model

    @property
    def api_key(self) -> Optional[str]:
        """获取 LLM API Key"""
        if self._api_key is None:
            # 优先级 1: MCP_LLM_* 环境变量（向后兼容）
            if self.ENV_API_KEY in os.environ:
                self._api_key = os.environ[self.ENV_API_KEY]
            # 优先级 2: OPENAI_* 环境变量（mcp-agent 标准）
            elif self.ENV_OPENAI_API_KEY in os.environ:
                self._api_key = os.environ[self.ENV_OPENAI_API_KEY]
            else:
                # 优先级 3: 配置文件
                config = self._get_from_config()
                self._api_key = config.get("api_key") or self.DEFAULT_API_KEY

        return self._api_key

    def validate(self) -> bool:
        """验证配置是否完整"""
        errors = []

        if not self.base_url:
            errors.append("LLM Base URL 未配置")
        if not self.api_key:
            errors.append("LLM API Key 未配置")

        if errors:
            return False

        return True

    def get_validation_errors(self) -> list[str]:
        """获取配置验证错误信息"""
        errors = []

        if not self.base_url:
            errors.append("LLM Base URL 未配置")
        if not self.api_key:
            errors.append("LLM API Key 未配置")

        return errors

    def __repr__(self) -> str:
        return f"LLMConfig(base_url={self.base_url!r}, model={self.model!r}, api_key=***)"


# 全局单例
_llm_config = LLMConfig()


def get_llm_config() -> LLMConfig:
    """获取 LLM 配置单例"""
    return _llm_config


class AppConfig:
    """应用配置类"""

    # 工作目录
    WORKING_DIR: str = os.getcwd()

    # 最大工具调用轮次
    MAX_TOOL_ROUNDS: int = 20

    # 流式输出超时检测（秒）
    STREAM_TIMEOUT: int = 12

    # 工具返回最大字符长度（默认 20000 字符，约 3 万 tokens）
    # 可通过环境变量 MCP_MAX_TOOL_RESULT_LENGTH 覆盖
    MAX_TOOL_RESULT_LENGTH: int = int(os.environ.get("MCP_MAX_TOOL_RESULT_LENGTH", "20000"))

    # 上下文管理配置
    # 最大上下文 token 数（超过则触发压缩）
    MAX_CONTEXT_TOKENS: int = int(os.environ.get("MCP_MAX_CONTEXT_TOKENS", "150000"))

    # 工具消息压缩阈值（字符数，超过则可能被压缩）
    TOOL_MESSAGE_COMPRESSION_THRESHOLD: int = int(os.environ.get("MCP_TOOL_COMPRESSION_THRESHOLD", "500"))

    # 保留最近 N 次工具返回不压缩
    CONTEXT_RETENTION_COUNT: int = int(os.environ.get("MCP_CONTEXT_RETENTION_COUNT", "2"))


# 全局单例
_app_config = AppConfig()


def get_app_config() -> AppConfig:
    """获取应用配置单例"""
    return _app_config
