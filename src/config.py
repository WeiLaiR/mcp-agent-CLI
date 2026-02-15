"""
统一配置管理模块

配置加载优先级（从高到低）：
1. 环境变量（MCP_LLM_* > OPENAI_*）
2. mcp_agent.config.yaml
3. mcp_agent.secrets.yaml
4. 默认值（仅作为最后的降级方案）

精简说明：
- 移除了重复的环境变量检查逻辑
- 使用更简洁的配置查找方式
- 保留所有现有环境变量支持
- 保留 npm 全局安装场景的配置目录查找
"""

import os
from pathlib import Path
from typing import Optional


def _get_global_config_dir() -> Path:
    """获取全局配置目录（npm 全局安装时使用）"""
    if os.name == 'nt':  # Windows
        return Path(os.path.expanduser(r'~\AppData\Roaming\mcp-agent-cli'))
    else:  # Unix-like
        return Path(os.path.expanduser('~/.local/share/mcp-agent-cli'))


def _get_npm_package_dir() -> Path:
    """获取 npm 包安装目录"""
    module_file = Path(__file__).resolve()
    npm_package_root = module_file.parent.parent
    if (npm_package_root / "package.json").exists():
        return npm_package_root
    return Path()


def _locate_config_files() -> list[Path]:
    """定位所有配置文件路径（按优先级从低到高）

    返回: [(文件名, 目录), ...] 列表
    """
    config_files = []
    global_dir = _get_global_config_dir()
    npm_dir = _get_npm_package_dir()

    # 1. npm 包默认配置（基础配置，最低优先级）
    if npm_dir.exists():
        config_files.append(npm_dir / "mcp_agent.config.yaml")

    # 2. 全局用户配置
    config_files.append(global_dir / "mcp_agent.user.config.yaml")

    # 3. 当前目录及其父目录的项目配置
    current = Path.cwd()
    for parent in [current] + list(current.parents):
        if (parent / "mcp_agent.config.yaml").exists():
            config_files.append(parent / "mcp_agent.config.yaml")
            break
        if (parent / "mcp_agent.user.config.yaml").exists():
            config_files.append(parent / "mcp_agent.user.config.yaml")
            break

    # 4. 密钥配置（最高优先级）
    config_files.append(global_dir / "mcp_agent.secrets.yaml")
    # 项目密钥配置
    current = Path.cwd()
    for parent in [current] + list(current.parents):
        if (parent / "mcp_agent.secrets.yaml").exists():
            config_files.append(parent / "mcp_agent.secrets.yaml")
            break

    return [f for f in config_files if f.exists()]


def _load_yaml_config() -> dict:
    """加载并合并所有 YAML 配置文件"""
    import yaml

    result = {}
    for config_file in _locate_config_files():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f) or {}
                result = _deep_merge(result, config)
        except Exception:
            pass

    return result


def _deep_merge(base: dict, update: dict) -> dict:
    """深度合并两个字典"""
    result = base.copy()
    for key, value in update.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


class LLMConfig:
    """LLM 配置类（兼容层）

    提供统一的配置访问接口，支持：
    - MCP_LLM_* 环境变量（项目自定义，优先级最高）
    - OPENAI_* 环境变量（mcp-agent 标准）
    - YAML 配置文件（llm 节点或 openai 节点）
    """

    # 环境变量名称
    ENV_BASE_URL = "MCP_LLM_BASE_URL"
    ENV_MODEL = "MCP_LLM_MODEL"
    ENV_API_KEY = "MCP_LLM_API_KEY"

    # mcp-agent 标准环境变量（作为降级选项）
    ENV_OPENAI_BASE_URL = "OPENAI_BASE_URL"
    ENV_OPENAI_MODEL = "OPENAI_DEFAULT_MODEL"  # 注意：框架用的是 DEFAULT_MODEL
    ENV_OPENAI_API_KEY = "OPENAI_API_KEY"

    # 默认值（仅作为最后的降级方案）
    DEFAULT_BASE_URL = None
    DEFAULT_MODEL = "GPT‑5.3-Codex"
    DEFAULT_API_KEY = None

    def __init__(self):
        self._cached_config: Optional[dict] = None
        self._config_dir: Optional[Path] = None

    def _get_config_value(self, key: str, default=None):
        """获取配置值（统一入口）

        优先级：MCP_LLM_* > OPENAI_* > 配置文件 > 默认值
        """
        # 检查环境变量映射
        env_map = {
            "base_url": [self.ENV_BASE_URL, self.ENV_OPENAI_BASE_URL],
            "model": [self.ENV_MODEL, self.ENV_OPENAI_MODEL],
            "default_model": [self.ENV_MODEL, self.ENV_OPENAI_MODEL],  # 兼容框架字段名
            "api_key": [self.ENV_API_KEY, self.ENV_OPENAI_API_KEY],
        }

        if key in env_map:
            for env_var in env_map[key]:
                if env_var in os.environ:
                    return os.environ[env_var]

        # 从配置文件获取
        if self._cached_config is None:
            self._cached_config = _load_yaml_config()

        # 支持 llm 和 openai 两种节点名
        for section in ["llm", "openai"]:
            if section in self._cached_config and key in self._cached_config[section]:
                value = self._cached_config[section][key]
                if value is not None:
                    return value

        return default

    @property
    def base_url(self) -> Optional[str]:
        """获取 LLM Base URL"""
        return self._get_config_value("base_url", self.DEFAULT_BASE_URL)

    @property
    def model(self) -> str:
        """获取 LLM 模型名称"""
        return self._get_config_value("model") or self._get_config_value("default_model") or self.DEFAULT_MODEL

    @property
    def api_key(self) -> Optional[str]:
        """获取 LLM API Key"""
        return self._get_config_value("api_key", self.DEFAULT_API_KEY)

    def validate(self) -> bool:
        """验证配置是否完整"""
        return bool(self.base_url and self.api_key)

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

    @property
    def config_dir(self) -> Path:
        """获取配置目录（用于兼容性）"""
        if self._config_dir is None:
            global_dir = _get_global_config_dir()
            if (global_dir / "mcp_agent.user.config.yaml").exists():
                self._config_dir = global_dir
            else:
                # 检查当前目录
                current = Path.cwd()
                for parent in [current] + list(current.parents):
                    if (parent / "mcp_agent.config.yaml").exists():
                        self._config_dir = parent
                        break
                if self._config_dir is None:
                    self._config_dir = global_dir
        return self._config_dir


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
