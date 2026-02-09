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
        """定位配置文件目录"""
        if self._config_dir is not None:
            return self._config_dir

        # 从当前目录向上查找配置文件
        current = Path.cwd()
        for parent in [current] + list(current.parents):
            if (parent / "mcp_agent.config.yaml").exists():
                self._config_dir = parent
                return parent

        # 如果找不到，使用当前目录
        self._config_dir = current
        return current

    def _load_yaml_config(self, filename: str) -> dict:
        """加载 YAML 配置文件"""
        import yaml

        config_path = self._locate_config_dir() / filename
        if not config_path.exists():
            return {}

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception:
            return {}

    def _get_from_config(self) -> dict:
        """从配置文件获取 LLM 配置"""
        config = self._load_yaml_config("mcp_agent.config.yaml")
        secrets = self._load_yaml_config("mcp_agent.secrets.yaml")

        # 合并配置（secrets 优先）
        llm_config = {}
        if "openai" in config:
            llm_config.update(config["openai"])
        if "llm" in config:
            llm_config.update(config["llm"])
        if "openai" in secrets:
            llm_config.update(secrets["openai"])
        if "llm" in secrets:
            llm_config.update(secrets["llm"])

        return llm_config

    @property
    def base_url(self) -> str:
        """获取 LLM Base URL"""
        if self._base_url is None:
            # 优先级 1: 环境变量
            if self.ENV_BASE_URL in os.environ:
                self._base_url = os.environ[self.ENV_BASE_URL]
            else:
                # 优先级 2: 配置文件
                config = self._get_from_config()
                self._base_url = config.get("base_url") or self.DEFAULT_BASE_URL

        return self._base_url

    @property
    def model(self) -> str:
        """获取 LLM 模型名称"""
        if self._model is None:
            # 优先级 1: 环境变量
            if self.ENV_MODEL in os.environ:
                self._model = os.environ[self.ENV_MODEL]
            else:
                # 优先级 2: 配置文件
                config = self._get_from_config()
                self._model = config.get("model") or config.get("default_model") or self.DEFAULT_MODEL

        return self._model

    @property
    def api_key(self) -> Optional[str]:
        """获取 LLM API Key"""
        if self._api_key is None:
            # 优先级 1: 环境变量
            if self.ENV_API_KEY in os.environ:
                self._api_key = os.environ[self.ENV_API_KEY]
            else:
                # 优先级 2: 配置文件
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


# 全局单例
_app_config = AppConfig()


def get_app_config() -> AppConfig:
    """获取应用配置单例"""
    return _app_config
