@echo off
REM ============================================================================
REM MCP Agent CLI - Windows 启动脚本
REM ============================================================================
REM 此脚本使用 uv 运行程序，自动处理 Python 环境
REM 虚拟环境存放在全局位置： %APPDATA%\mcp-agent-cli\venv
REM ============================================================================

setlocal enabledelayedexpansion

REM 获取脚本和项目路径
set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%.."
set "UV_PATH=%PROJECT_ROOT%\runtime\uv.exe"

REM 全局虚拟环境路径
set "VENV_PATH=%APPDATA%\mcp-agent-cli\venv"

REM 设置虚拟环境环境变量
set "VIRTUAL_ENV=%VENV_PATH%"
set "PATH=%VENV_PATH%\Scripts;%PATH%"

REM 虚拟环境中的 Python 路径
set "PYTHON_CMD=%VENV_PATH%\Scripts\python.exe"

REM ============================================================================
REM 检查 uv.exe 是否存在
REM ============================================================================
if not exist "%UV_PATH%" (
    echo [错误] 未找到 uv.exe
    echo.
    echo 预期位置: %UV_PATH%
    echo.
    echo 请重新安装 mcp-agent-cli：
    echo   npm uninstall -g mcp-agent-cli
    echo   npm install -g mcp-agent-cli
    echo.
    exit /b 1
)

REM ============================================================================
REM 检查虚拟环境是否存在
REM ============================================================================
if not exist "%PYTHON_CMD%" (
    echo [错误] 未找到 Python 虚拟环境
    echo.
    echo 预期位置: %VENV_PATH%
    echo.
    echo 正在初始化 Python 环境...
    echo.

    REM 调用 uv-bootstrap.js 初始化环境
    node "%PROJECT_ROOT%\scripts\uv-bootstrap.js"
    if %ERRORLEVEL% NEQ 0 (
        echo.
        echo [错误] Python 环境初始化失败
        echo.
        exit /b 1
    )

    echo.
)

REM ============================================================================
REM 检查 mcp_demo.py 是否存在
REM ============================================================================
if not exist "%PROJECT_ROOT%\src\mcp_demo.py" (
    echo [错误] 找不到 mcp_demo.py
    echo 预期位置: %PROJECT_ROOT%\src\mcp_demo.py
    echo.
    echo 请确保 mcp-agent-cli 已正确安装
    exit /b 1
)

REM ============================================================================
REM 使用 uv run 运行程序
REM ============================================================================
"%UV_PATH%" run python "%PROJECT_ROOT%\src\mcp_demo.py" %*

endlocal
