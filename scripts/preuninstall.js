#!/usr/bin/env node
/**
 * MCP Agent CLI - 卸载前清理脚本
 *
 * 此脚本在 npm uninstall 前运行，可选地清理：
 * 1. 配置文件（询问用户）
 * 2. 虚拟环境（询问用户）
 * 3. 缓存文件
 */

const fs = require('fs');
const path = require('path');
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

function logInfo(...args) {
  log(colors.blue, 'ℹ', ...args);
}

function logDim(...args) {
  log(colors.dim, ...args);
}

// 递归删除目录
function removeDirectory(dirPath) {
  if (!fs.existsSync(dirPath)) {
    return false;
  }

  try {
    fs.rmSync(dirPath, { recursive: true, force: true });
    return true;
  } catch (error) {
    return false;
  }
}

// 删除单个文件
function removeFile(filePath) {
  if (!fs.existsSync(filePath)) {
    return false;
  }

  try {
    fs.unlinkSync(filePath);
    return true;
  } catch (error) {
    return false;
  }
}

// 获取目录大小
function getDirectorySize(dirPath) {
  let totalSize = 0;

  function calculateSize(currentPath) {
    try {
      const stats = fs.statSync(currentPath);
      if (stats.isDirectory()) {
        const files = fs.readdirSync(currentPath);
        files.forEach((file) => {
          calculateSize(path.join(currentPath, file));
        });
      } else {
        totalSize += stats.size;
      }
    } catch {
      // 忽略无法访问的文件
    }
  }

  calculateSize(dirPath);
  return totalSize;
}

// 格式化字节大小
function formatBytes(bytes) {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

// 显示卸载信息
function showUninstallInfo() {
  console.log('');
  log(colors.cyan, '╔════════════════════════════════════════╗');
  log(colors.cyan, '║     MCP Agent CLI 卸载                ║');
  log(colors.cyan, '╚════════════════════════════════════════╝');
  console.log('');
}

// 清理虚拟环境
function cleanVenv(projectRoot) {
  // 检查旧版项目虚拟环境
  const oldVenvPath = path.join(projectRoot, '.venv');

  if (fs.existsSync(oldVenvPath)) {
    const size = getDirectorySize(oldVenvPath);
    logDim(`  旧版虚拟环境大小: ${formatBytes(size)}`);
    logInfo('');
    logInfo('旧版虚拟环境未自动删除');
    logInfo('如需删除，请手动运行:');
    logInfo(`  rmdir /s /q "${oldVenvPath}"`);

    if (process.platform !== 'win32') {
      logInfo(`  rm -rf "${oldVenvPath}"`);
    }
  }

  // 检查全局虚拟环境
  let globalVenvPath;
  if (process.platform === 'win32') {
    globalVenvPath = path.join(os.homedir(), 'AppData', 'Roaming', 'mcp-agent-cli', 'venv');
  } else {
    globalVenvPath = path.join(os.homedir(), '.local', 'share', 'mcp-agent-cli', 'venv');
  }

  if (fs.existsSync(globalVenvPath)) {
    const size = getDirectorySize(globalVenvPath);
    logDim('');
    logDim('全局虚拟环境:');
    logDim(`  路径: ${globalVenvPath}`);
    logDim(`  大小: ${formatBytes(size)}`);
    logInfo('');
    logInfo('全局虚拟环境未自动删除（可能被其他项目共享）');
    logInfo('如需删除，请手动运行:');
    if (process.platform === 'win32') {
      logInfo(`  rmdir /s /q "${globalVenvPath}"`);
    } else {
      logInfo(`  rm -rf "${globalVenvPath}"`);
    }
  } else {
    logInfo('全局虚拟环境不存在');
  }
}

// 检查配置文件
function checkConfigFiles(projectRoot) {
  const configFiles = [
    { name: 'MCP 配置', path: path.join(projectRoot, 'mcp_agent.config.yaml') },
    {
      name: '密钥配置',
      path: path.join(projectRoot, 'mcp_agent.secrets.yaml'),
      sensitive: true,
    },
    { name: '用户配置', path: path.join(projectRoot, 'mcp_agent.user.config.yaml') },
  ];

  logInfo('项目配置文件:');
  logInfo('');

  for (const file of configFiles) {
    if (fs.existsSync(file.path)) {
      logDim(`  ✓ ${file.name}: ${file.path}`);
      if (file.sensitive) {
        logWarning('    (包含敏感信息，卸载后请手动删除)');
      }
    } else {
      logDim(`  - ${file.name}: 不存在`);
    }
  }

  // 检查全局配置文件
  let globalConfigDir;
  if (process.platform === 'win32') {
    globalConfigDir = path.join(os.homedir(), 'AppData', 'Roaming', 'mcp-agent-cli');
  } else {
    globalConfigDir = path.join(os.homedir(), '.local', 'share', 'mcp-agent-cli');
  }

  const globalConfigFiles = [
    { name: '全局用户配置', path: path.join(globalConfigDir, 'mcp_agent.user.config.yaml') },
    { name: '全局密钥配置', path: path.join(globalConfigDir, 'mcp_agent.secrets.yaml'), sensitive: true },
  ];

  logInfo('');
  logInfo('全局配置文件:');
  logInfo('');

  if (fs.existsSync(globalConfigDir)) {
    for (const file of globalConfigFiles) {
      if (fs.existsSync(file.path)) {
        logDim(`  ✓ ${file.name}: ${file.path}`);
        if (file.sensitive) {
          logWarning('    (包含敏感信息，卸载后请手动删除)');
        }
      } else {
        logDim(`  - ${file.name}: 不存在`);
      }
    }
  } else {
    logDim(`  全局配置目录不存在: ${globalConfigDir}`);
  }
}

// 主函数
function main() {
  showUninstallInfo();

  const projectRoot = path.resolve(__dirname, '..');

  logStep('检查项目文件...');
  logInfo('');

  // 检查虚拟环境
  logInfo('虚拟环境:');
  cleanVenv(projectRoot);
  logInfo('');

  // 检查配置文件
  checkConfigFiles(projectRoot);
  logInfo('');

  // 显示完成信息
  log(colors.dim, '─'.repeat(40));
  logInfo('');
  logInfo('npm 包已卸载');
  logInfo('');
  logInfo('如需完全删除项目，请手动删除项目目录:');
  logDim(`  ${projectRoot}`);
  logInfo('');
}

// 运行
main();
