#!/usr/bin/env node

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface DiffOptions {
  schemaA: string;
  schemaB: string;
  outputFormat?: 'text' | 'json';
  verbose?: boolean;
}

export function createDiffCommand(): Command {
  const cmd = new Command('diff');
  cmd
    .description('对比两个 Schema 文件的差异')
    .requiredOption('--schema-a <path>', '第一个 Schema 文件路径 (较旧版本)')
    .requiredOption('--schema-b <path>', '第二个 Schema 文件路径 (较新版本)')
    .option('--output-format <format>', '输出格式 (text|json)', 'text')
    .option('-v, --verbose', '详细输出')
    .action(async (opts: DiffOptions) => {
      await executeDiff(opts);
    });

  return cmd;
}

async function executeDiff(opts: DiffOptions): Promise<number> {
  const startTime = Date.now();

  // 验证 Schema A 文件存在
  if (!fs.existsSync(opts.schemaA)) {
    console.error(chalk.red(`✗ Schema A 文件不存在: ${opts.schemaA}`));
    return 1;
  }

  // 验证 Schema B 文件存在
  if (!fs.existsSync(opts.schemaB)) {
    console.error(chalk.red(`✗ Schema B 文件不存在: ${opts.schemaB}`));
    return 1;
  }

  // 构建 Python 命令参数
  const pythonArgs: string[] = ['-m', 'src.cli', 'diff',
    '--schema-a', opts.schemaA,
    '--schema-b', opts.schemaB
  ];

  if (opts.outputFormat) {
    pythonArgs.push('--output-format', opts.outputFormat);
  }
  if (opts.verbose) {
    pythonArgs.push('--verbose');
  }

  // 确定 Python 解释器和工作目录
  const workDir = findProjectRoot();
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

  return new Promise((resolve) => {
    console.log(chalk.cyan('开始对比 Schema 文件...'));

    const childProcess = spawn(pythonCmd, pythonArgs, {
      cwd: workDir,
      env: { ...process.env },
      stdio: ['pipe', 'pipe', 'pipe'],
    });

    let stdoutData = '';
    let stderrData = '';

    childProcess.stdout?.on('data', (data: Buffer) => {
      const text = data.toString();
      stdoutData += text;
      process.stdout.write(text);
    });

    childProcess.stderr?.on('data', (data: Buffer) => {
      const text = data.toString();
      stderrData += text;
      process.stderr.write(chalk.red(text));
    });

    childProcess.on('error', (err) => {
      console.error(chalk.red(`✗ 启动 Python 引擎失败: ${err.message}`));
      resolve(1);
    });

    childProcess.on('close', (code) => {
      const duration = Date.now() - startTime;

      if (code === 0) {
        console.log(chalk.green(`\n✓ Schema 对比完成`) + chalk.dim(` (${duration}ms)`));
        resolve(0);
      } else {
        console.error(chalk.red(`\n✗ 对比失败 (退出码: ${code})`));
        if (stderrData && !opts.verbose) {
          console.error(chalk.dim(stderrData));
        }
        resolve(code || 1);
      }
    });
  });
}

function findProjectRoot(): string {
  const cliDir = __dirname;
  const projectRoot = path.dirname(path.dirname(path.dirname(cliDir)));
  return projectRoot;
}