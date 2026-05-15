#!/usr/bin/env node

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';
import { createProgressBar } from '../utils/progress';
import { formatBytes, formatDuration } from '../utils/formatters';

interface GenerateOptions {
  schema?: string;
  constraints?: string;
  output?: string;
  count?: number;
  format?: 'json' | 'jsonl' | 'csv';
  seed?: number;
  faultRate?: number;
  faultTypes?: string;
  startTime?: string;
  verbose?: boolean;
  summary?: boolean;
  validateOnly?: boolean;
}

export function createGenerateCommand(): Command {
  const cmd = new Command('generate');
  cmd
    .description('生成合成日志')
    .option('-s, --schema <path>', 'Schema 文件路径 (JSON/YAML/XSD)')
    .option('-c, --constraints <path>', '约束规则文件路径 (YAML/JSON)')
    .option('-o, --output <path>', '输出文件路径 (默认输出到 stdout)')
    .option('-n, --count <number>', '生成记录数', (val) => parseInt(val, 10), 100)
    .option('-f, --format <format>', '输出格式 (json|jsonl|csv)', 'json')
    .option('--seed <number>', '随机种子 (用于可复现)', (val) => parseInt(val, 10))
    .option('--fault-rate <rate>', '故障注入率 (0.0-1.0)', (val) => parseFloat(val))
    .option('--fault-types <types>', '故障类型 (逗号分隔)', '')
    .option('--start-time <iso>', '起始时间 (ISO 格式)')
    .option('-v, --verbose', '详细输出')
    .option('--summary', '输出生成统计摘要')
    .option('--validate-only', '仅验证 Schema 和约束，不生成日志')
    .action(async (opts: GenerateOptions) => {
      await executeGenerate(opts);
    });

  return cmd;
}

async function executeGenerate(opts: GenerateOptions): Promise<number> {
  const startTime = Date.now();

  // 验证 Schema 文件存在
  if (opts.schema) {
    if (!fs.existsSync(opts.schema)) {
      console.error(chalk.red(`✗ Schema 文件不存在: ${opts.schema}`));
      return 1;
    }
  }

  // 验证约束文件存在
  if (opts.constraints) {
    if (!fs.existsSync(opts.constraints)) {
      console.error(chalk.red(`✗ 约束文件不存在: ${opts.constraints}`));
      return 1;
    }
  }

  // 构建 Python 命令参数
  const pythonArgs: string[] = ['-m', 'src.cli', 'generate'];

  if (opts.schema) {
    pythonArgs.push('--schema', opts.schema);
  }
  if (opts.constraints) {
    pythonArgs.push('--constraints', opts.constraints);
  }
  if (opts.output) {
    pythonArgs.push('--output', opts.output);
  }
  pythonArgs.push('--count', String(opts.count || 100));
  if (opts.format) {
    pythonArgs.push('--format', opts.format);
  }
  if (opts.seed !== undefined) {
    pythonArgs.push('--seed', String(opts.seed));
  }
  if (opts.faultRate !== undefined) {
    pythonArgs.push('--fault-rate', String(opts.faultRate));
  }
  if (opts.startTime) {
    pythonArgs.push('--start-time', opts.startTime);
  }
  if (opts.verbose) {
    pythonArgs.push('--verbose');
  }
  if (opts.summary) {
    pythonArgs.push('--summary');
  }
  if (opts.validateOnly) {
    pythonArgs.push('--validate-only');
  }

  // 确定 Python 解释器和工作目录
  const workDir = findProjectRoot();
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

  return new Promise((resolve) => {
    console.log(chalk.cyan('开始生成合成日志...'));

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
      if (opts.verbose) {
        process.stdout.write(text);
      }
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
        console.log(chalk.green(`✓ 日志生成完成`) + chalk.dim(` (${formatDuration(duration)})`));

        // 验证输出文件
        if (opts.output && fs.existsSync(opts.output)) {
          const stats = fs.statSync(opts.output);
          console.log(chalk.dim(`  输出文件: ${opts.output}`));
          console.log(chalk.dim(`  文件大小: ${formatBytes(stats.size)}`));

          // 读取并显示摘要统计
          if (opts.summary || opts.verbose) {
            displaySummary(opts.output, opts.format || 'json');
          }
        }

        resolve(0);
      } else {
        console.error(chalk.red(`✗ 生成失败 (退出码: ${code})`));
        if (stderrData) {
          console.error(chalk.dim(stderrData));
        }
        resolve(code || 1);
      }
    });
  });
}

function findProjectRoot(): string {
  // 从 CLI 目录向上一级找 src 目录
  const cliDir = __dirname; // his-log-synthesizer/cli/src/commands
  const projectRoot = path.dirname(path.dirname(path.dirname(cliDir))); // his-log-synthesizer/
  return projectRoot;
}

function displaySummary(outputPath: string, format: string): void {
  try {
    let content = fs.readFileSync(outputPath, 'utf-8');
    let entries: any[] = [];

    if (format === 'jsonl') {
      entries = content.split('\n').filter(line => line.trim()).map(line => JSON.parse(line));
    } else {
      entries = JSON.parse(content);
    }

    if (Array.isArray(entries)) {
      console.log(chalk.bold('\n生成摘要:'));
      console.log(`  总记录数: ${chalk.yellow(String(entries.length))}`);

      // 消息类型分布
      const typeCounts: Record<string, number> = {};
      entries.forEach((e: any) => {
        const type = e.message_type || 'unknown';
        typeCounts[type] = (typeCounts[type] || 0) + 1;
      });

      console.log(chalk.bold('  消息类型分布:'));
      Object.entries(typeCounts).forEach(([type, count]) => {
        console.log(chalk.cyan(`    ${type}: ${count}`));
      });

      // 异常记录
      const anomalyCount = entries.filter((e: any) => e.is_anomaly).length;
      if (anomalyCount > 0) {
        console.log(chalk.bold(`  异常记录数: ${chalk.red(String(anomalyCount))}`));
      }
    }
  } catch (err) {
    // 忽略读取错误
  }
}