#!/usr/bin/env node
/**
 * MCP Agent CLI - uv 引导脚本
 *
 * 此脚本负责初始化 Python 环境：
 * 1. 确定 uv.exe 路径（优先使用 npm 包内置的）
 * 2. 设置虚拟环境路径为全局共享位置
 * 3. 使用 uv 创建虚拟环境（如不存在）
 * 4. 使用 uv 安装依赖
 * 5. 验证安装成功
 */

const { execSync, spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const os = require('os');

// 颜色输出
const colors = {
  reset: '\x1b[0m',
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  red: '\x1b[31m',
  blue: '\x1b[34m',
  cyan: '\x1b[36m',
  dim: '\x1b[2m',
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

function logDim(...args) {
  log(colors.dim, ...args);
}

// 获取项目根目录
const projectRoot = path.resolve(__dirname, '..');

// 确定 uv.exe 路径
function getUvPath() {
  // 优先使用 npm 包内置的 uv
  const bundledUv = path.join(projectRoot, 'runtime', 'uv.exe');
  if (fs.existsSync(bundledUv)) {
    return bundledUv;
  }

  // 尝试使用系统 PATH 中的 uv
  try {
    const uvPath = execSync('where uv', { encoding: 'utf-8' }).trim().split('\n')[0];
    if (fs.existsSync(uvPath)) {
      return uvPath;
    }
  } catch {
    // 忽略错误
  }

  return null;
}

// 获取全局虚拟环境路径
function getGlobalVenvPath() {
  // Windows: %APPDATA%\mcp-agent-cli\venv
  // Unix: ~/.local/share/mcp-agent-cli/venv

  if (process.platform === 'win32') {
    return path.join(os.homedir(), 'AppData', 'Roaming', 'mcp-agent-cli', 'venv');
  } else {
    return path.join(os.homedir(), '.local', 'share', 'mcp-agent-cli', 'venv');
  }
}

// 检查命令是否成功执行
function runCommand(command, options = {}) {
  try {
    const result = execSync(command, {
      encoding: 'utf-8',
      stdio: options.silent ? 'pipe' : 'inherit',
      ...options,
    });
    return { success: true, output: result };
  } catch (error) {
    return { success: false, error };
  }
}

// 主函数
function main() {
  console.log('');
  log(colors.cyan, '╔════════════════════════════════════════╗');
  log(colors.cyan, '║     Python 环境初始化                  ║');
  log(colors.cyan, '╚════════════════════════════════════════╝');
  console.log('');

  // 检查 uv
  logStep('检查 uv...');
  const uvPath = getUvPath();

  if (!uvPath) {
    logError('未找到 uv.exe');
    logInfo('');
    logInfo('请安装 uv：');
    logInfo('  Windows:  powershell -c "irm https://astral.sh/uv/install.ps1 | iex"');
    logInfo('  Linux/Mac: curl -LsSf https://astral.sh/uv/install.sh | sh');
    logInfo('');
    logInfo('或确保 npm 包已正确安装（应包含内置 uv）');
    logInfo('');
    process.exit(1);
  }

  const uvVersionResult = runCommand(`"${uvPath}" --version`, { silent: true });
  if (uvVersionResult.success) {
    logSuccess(`uv 版本: ${uvVersionResult.output.trim()}`);
    logDim(`  路径: ${uvPath}`);
  } else {
    logError('uv 无法执行');
    process.exit(1);
  }

  console.log('');

  // 确定虚拟环境路径
  const venvPath = getGlobalVenvPath();
  logInfo('虚拟环境路径:');
  logDim(`  ${venvPath}`);
  console.log('');

  // 创建虚拟环境
  logStep('创建/更新虚拟环境...');

  const venvPython = process.platform === 'win32'
    ? path.join(venvPath, 'Scripts', 'python.exe')
    : path.join(venvPath, 'bin', 'python');

  if (!fs.existsSync(venvPython)) {
    logInfo('创建新虚拟环境...');

    // 创建父目录
    fs.mkdirSync(path.dirname(venvPath), { recursive: true });

    // 使用 uv 创建虚拟环境
    const createResult = runCommand(`"${uvPath}" venv "${venvPath}" --python 3.14`);

    if (!createResult.success) {
      logError('虚拟环境创建失败');
      logInfo('尝试使用系统默认 Python 版本...');

      const fallbackResult = runCommand(`"${uvPath}" venv "${venvPath}"`);
      if (!fallbackResult.success) {
        logError('虚拟环境创建失败');
        process.exit(1);
      }
    }

    logSuccess('虚拟环境创建成功');
  } else {
    logSuccess('虚拟环境已存在');
  }

  console.log('');

  // 安装依赖
  logStep('安装 Python 依赖...');

  // 检查 pyproject.toml 是否存在
  const pyprojectPath = path.join(projectRoot, 'pyproject.toml');
  if (!fs.existsSync(pyprojectPath)) {
    logError('未找到 pyproject.toml');
    process.exit(1);
  }

  // 使用 uv pip 安装依赖
  logInfo('使用 uv 安装依赖（可能需要几分钟）...');

  const installResult = runCommand(`"${uvPath}" pip install -e "${projectRoot}"`, {
    env: {
      ...process.env,
      VIRTUAL_ENV: venvPath,
    },
  });

  if (!installResult.success) {
    logError('依赖安装失败');
    logInfo('');
    logInfo('您可以稍后手动安装：');
    logInfo(`  "${uvPath}" pip install -e "${projectRoot}"`);
    logInfo('');
    process.exit(1);
  }

  logSuccess('依赖安装成功');

  console.log('');

  // 验证安装
  logStep('验证安装...');

  // 测试导入 mcp_agent
  const testResult = runCommand(`"${venvPython}" -c "import mcp_agent; print('mcp-agent:', mcp_agent.__version__)"`, {
    env: {
      ...process.env,
      VIRTUAL_ENV: venvPath,
    },
    silent: true,
  });

  if (testResult.success) {
    logSuccess('mcp-agent 已安装');
    logDim(`  ${testResult.output.trim()}`);
  } else {
    logWarning('mcp-agent 验证失败，但可能仍可用');
  }

  // 检查其他依赖
  const checkDeps = runCommand(`"${venvPython}" -c "import rich, yaml; print('rich, yaml: OK')"`, {
    env: {
      ...process.env,
      VIRTUAL_ENV: venvPath,
    },
    silent: true,
  });

  if (checkDeps.success) {
    logSuccess('所有依赖已就绪');
    logDim(`  ${checkDeps.output.trim()}`);
  }

  console.log('');
  log(colors.green, '╔════════════════════════════════════════╗');
  log(colors.green, '║     Python 环境就绪！                   ║');
  log(colors.green, '╚════════════════════════════════════════╝');
  console.log('');
}

// 运行
try {
  main();
} catch (error) {
  logError('初始化失败:', error.message);
  console.log('');
  process.exit(1);
}
