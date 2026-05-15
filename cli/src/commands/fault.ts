#!/usr/bin/env node

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';
import { formatBytes, formatDuration } from '../utils/formatters';

interface FaultInjectOptions {
  input?: string;
  output?: string;
  faultConfig?: string;
  rate?: number;
  scenario?: string;
  verbose?: boolean;
}

export function createFaultCommand(): Command {
  const cmd = new Command('fault-inject');
  cmd
    .description('对已有日志文件进行故障注入，生成带标注的测试数据集')
    .option('-i, --input <path>', '输入日志文件路径 (JSON/JSONL)')
    .option('-o, --output <path>', '输出文件路径 (JSON/JSONL)')
    .option('--fault-config <path>', '故障注入配置文件路径 (YAML/JSON)')
    .option('-r, --rate <rate>', '故障注入率 (0.0-1.0)', (val) => parseFloat(val))
    .option('-s, --scenario <name>', '预设故障场景 (time-reversal|missing-patient-id|duplicate-order-id|invalid-amount|type-confusion)')
    .option('-v, --verbose', '详细输出')
    .action(async (opts: FaultInjectOptions) => {
      await executeFaultInject(opts);
    });

  return cmd;
}

async function executeFaultInject(opts: FaultInjectOptions): Promise<number> {
  const startTime = Date.now();

  // 验证输入文件存在
  if (!opts.input) {
    console.error(chalk.red('✗ 请提供 --input 参数指定输入日志文件'));
    return 1;
  }

  if (!fs.existsSync(opts.input)) {
    console.error(chalk.red(`✗ 输入文件不存在: ${opts.input}`));
    return 1;
  }

  // 验证输出文件
  if (!opts.output) {
    console.error(chalk.red('✗ 请提供 --output 参数指定输出文件'));
    return 1;
  }

  const inputFile = opts.input as string;
  const outputFile = opts.output as string;

  // 构建 Python 命令参数
  const pythonArgs: string[] = ['-m', 'src.cli', 'fault-inject'];

  pythonArgs.push('--input', inputFile);
  pythonArgs.push('--output', outputFile);

  if (opts.faultConfig) {
    pythonArgs.push('--fault-config', opts.faultConfig);
  }

  if (opts.rate !== undefined) {
    pythonArgs.push('--rate', String(opts.rate));
  }

  if (opts.scenario) {
    pythonArgs.push('--scenario', opts.scenario);
  }

  if (opts.verbose) {
    pythonArgs.push('--verbose');
  }

  // 确定 Python 解释器和工作目录
  const workDir = findProjectRoot();
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

  return new Promise((resolve) => {
    console.log(chalk.cyan('开始故障注入...'));

    if (opts.scenario) {
      console.log(chalk.dim(`  预设场景: ${opts.scenario}`));
    }

    if (opts.rate !== undefined) {
      console.log(chalk.dim(`  故障率: ${opts.rate}`));
    }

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
        console.log(chalk.green(`✓ 故障注入完成`) + chalk.dim(` (${formatDuration(duration)})`));

        // 验证输出文件
        if (fs.existsSync(outputFile)) {
          const stats = fs.statSync(outputFile);
          console.log(chalk.dim(`  输出文件: ${outputFile}`));
          console.log(chalk.dim(`  文件大小: ${formatBytes(stats.size)}`));
        }

        // 解析并显示故障清单
        try {
          const result = JSON.parse(stdoutData);
          if (result.fault_manifest) {
            displayFaultManifest(result.fault_manifest);
          }
        } catch {
          // 输出不是 JSON，忽略
        }

        resolve(0);
      } else {
        console.error(chalk.red(`✗ 故障注入失败 (退出码: ${code})`));
        if (stderrData) {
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

interface FaultManifest {
  total_entries: number;
  entries_with_faults: number;
  fault_rate: number;
  faults: Array<{
    position: number;
    fault_type: string;
    target_field: string;
    original_value: any;
    injected_value: any;
    severity: string;
  }>;
  scenarios_applied: string[];
}

function displayFaultManifest(manifest: FaultManifest): void {
  console.log(chalk.bold('\n故障注入报告:'));
  console.log(`  总记录数: ${chalk.yellow(String(manifest.total_entries))}`);
  console.log(`  含故障记录数: ${chalk.red(String(manifest.entries_with_faults))}`);
  console.log(`  故障率: ${chalk.yellow((manifest.fault_rate * 100).toFixed(1) + '%')}`);

  if (manifest.scenarios_applied && manifest.scenarios_applied.length > 0) {
    console.log(chalk.bold('  应用场景:'));
    manifest.scenarios_applied.forEach((scenario) => {
      console.log(chalk.cyan(`    - ${scenario}`));
    });
  }

  if (manifest.faults && manifest.faults.length > 0) {
    console.log(chalk.bold('  故障详情:'));
    manifest.faults.slice(0, 10).forEach((fault) => {
      const severityColor = fault.severity === 'severe' ? chalk.red :
                           fault.severity === 'moderate' ? chalk.yellow : chalk.dim;
      console.log(severityColor(`    [${fault.fault_type}] 位置 ${fault.position}: ${fault.target_field}`));
    });

    if (manifest.faults.length > 10) {
      console.log(chalk.dim(`    ... 还有 ${manifest.faults.length - 10} 个故障`));
    }
  }
}