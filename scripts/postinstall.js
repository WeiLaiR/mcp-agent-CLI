#!/usr/bin/env node
/**
 * MCP Agent CLI - 安装后检查脚本
 *
 * 此脚本在 npm install 后运行，检查：
 * 1. Node.js 环境（npm 用户必有，但检查版本）
 * 2. Python 环境（必需）
 * 3. Python 依赖安装状态
 */

const { execSync } = require('child_process');
const path = require('path');
const fs = require('fs');

// 颜色输出
const colors = {
  reset: '\x1b[0m',
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  red: '\x1b[31m',
  blue: '\x1b[34m',
  cyan: '\x1b[36m',
};

function log(color, ...args) {
  console.log(color + args.join(' ') + colors.reset);
}

function logStep(...args) {
  log(colors.cyan, '→', ...args);
}

function logSuccess(...args) {
  log(colors.green, '✓', ...args);
}

function logWarning(...args) {
  log(colors.yellow, '⚠', ...args);
}

function logError(...args) {
  log(colors.red, '✗', ...args);
}

function logInfo(...args) {
  log(colors.blue, 'ℹ', ...args);
}

// 检查命令是否存在
function commandExists(cmd) {
  try {
    execSync(
      process.platform === 'win32' ? `where ${cmd}` : `which ${cmd}`,
      { stdio: 'ignore' }
    );
    return true;
  } catch {
    return false;
  }
}

// 获取命令版本
function getVersion(cmd, versionFlag = '--version') {
  try {
    return execSync(`${cmd} ${versionFlag}`, { encoding: 'utf-8' }).trim();
  } catch {
    return null;
  }
}

// 检查 Node.js
function checkNode() {
  logStep('检查 Node.js 环境...');

  const version = process.version;
  logSuccess(`Node.js 版本: ${version}`);

  // 检查是否满足最低版本要求
  const majorVersion = parseInt(version.slice(1).split('.')[0]);
  if (majorVersion < 18) {
    logWarning('建议使用 Node.js 18 或更高版本');
  }

  return true;
}

// 检查 Python
function checkPython() {
  logStep('检查 Python 环境...');

  let pythonCmd = null;
  let pythonVersion = null;

  // 尝试不同的 Python 命令
  const pythonCommands = ['python', 'python3'];
  for (const cmd of pythonCommands) {
    if (commandExists(cmd)) {
      try {
        const version = execSync(`${cmd} --version`, { encoding: 'utf-8' }).trim();
        pythonCmd = cmd;
        pythonVersion = version;
        break;
      } catch {
        continue;
      }
    }
  }

  if (!pythonCmd) {
    logError('未找到 Python 环境');
    logInfo('');
    logInfo('请安装 Python 3.14 或更高版本:');
    logInfo('  Windows: https://www.python.org/downloads/');
    logInfo('  macOS:   brew install python@3.14');
    logInfo('  Linux:   sudo apt install python3.14');
    logInfo('');
    return false;
  }

  logSuccess(`Python 版本: ${pythonVersion}`);

  // 检查 Python 版本是否满足要求
  const versionMatch = pythonVersion.match(/Python (\d+)\.(\d+)/);
  if (versionMatch) {
    const major = parseInt(versionMatch[1]);
    const minor = parseInt(versionMatch[2]);
    if (major < 3 || (major === 3 && minor < 14)) {
      logWarning('建议使用 Python 3.14 或更高版本');
    }
  }

  return true;
}

// 检查 Python 依赖
function checkPythonDependencies() {
  logStep('检查 Python 依赖...');

  const projectRoot = path.resolve(__dirname, '..');

  // 检查全局虚拟环境是否存在
  let globalVenvPath;
  if (process.platform === 'win32') {
    globalVenvPath = path.join(os.homedir(), 'AppData', 'Roaming', 'mcp-agent-cli', 'venv');
  } else {
    globalVenvPath = path.join(os.homedir(), '.local', 'share', 'mcp-agent-cli', 'venv');
  }

  const venvPython = process.platform === 'win32'
    ? path.join(globalVenvPath, 'Scripts', 'python.exe')
    : path.join(globalVenvPath, 'bin', 'python');

  if (fs.existsSync(venvPython)) {
    logSuccess('全局虚拟环境已存在');
    logDim(`  ${globalVenvPath}`);
  } else {
    logWarning('未找到全局虚拟环境');
    logInfo('');
    logInfo('将在后续步骤中自动创建...');
  }

  return true;
}

// 显示配置提示
function showConfigInstructions() {
  logInfo('');
  logInfo('='.repeat(50));
  logInfo('安装完成！请配置 LLM 后使用:');
  logInfo('='.repeat(50));
  logInfo('');
  logInfo('方式 1: 使用环境变量（推荐）');
  logInfo('  Windows:');
  logInfo('    set MCP_LLM_BASE_URL=your_base_url');
  logInfo('    set MCP_LLM_MODEL=your_model');
  logInfo('    set MCP_LLM_API_KEY=your_api_key');
  logInfo('');
  logInfo('  Linux/Mac:');
  logInfo('    export MCP_LLM_BASE_URL=your_base_url');
  logInfo('    export MCP_LLM_MODEL=your_model');
  logInfo('    export MCP_LLM_API_KEY=your_api_key');
  logInfo('');
  logInfo('方式 2: 编辑配置文件');
  logInfo('  1. 编辑 mcp_agent.config.yaml 添加 base_url 和 model');
  logInfo('  2. 复制 mcp_agent.secrets.yaml.example 为 mcp_agent.secrets.yaml');
  logInfo('  3. 在 mcp_agent.secrets.yaml 中添加 api_key');
  logInfo('');
  logInfo('运行: mcp-cli');
  logInfo('='.repeat(50));
}

// 主函数
function main() {
  console.log('');
  log(colors.cyan, '╔════════════════════════════════════════╗');
  log(colors.cyan, '║     MCP Agent CLI 安装检查            ║');
  log(colors.cyan, '╚════════════════════════════════════════╝');
  console.log('');

  let allPassed = true;

  // 运行检查
  if (!checkNode()) {
    allPassed = false;
  }

  console.log('');

  if (!checkPython()) {
    allPassed = false;
  }

  console.log('');

  if (!checkPythonDependencies()) {
    allPassed = false;
  }

  console.log('');

  // 初始化 Python 环境（使用 uv）
  if (checkNode() && checkPython()) {
    logStep('初始化 Python 环境...');

    try {
      // 调用 uv-bootstrap.js
      const bootstrapPath = path.join(__dirname, 'uv-bootstrap.js');
      if (fs.existsSync(bootstrapPath)) {
        require('./uv-bootstrap.js');
      } else {
        logWarning('未找到 uv-bootstrap.js，跳过 Python 环境初始化');
      }
    } catch (error) {
      logWarning('Python 环境初始化失败: ' + error.message);
      logInfo('您可以在稍后手动初始化：');
      logInfo('  node ' + path.join(__dirname, 'uv-bootstrap.js'));
    }
  }

  console.log('');

  // 显示配置提示
  showConfigInstructions();

  if (!allPassed) {
    process.exit(1);
  }
}

// 运行
main();
