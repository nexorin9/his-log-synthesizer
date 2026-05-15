#!/usr/bin/env node

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface ValidateOptions {
  schema?: string;
  constraints?: string;
  verbose?: boolean;
}

export function createValidateCommand(): Command {
  const cmd = new Command('validate');
  cmd
    .description('验证 Schema 文件和约束规则文件的合法性')
    .option('-s, --schema <path>', 'Schema 文件路径 (JSON/YAML/XSD)')
    .option('-c, --constraints <path>', '约束规则文件路径 (YAML/JSON)')
    .option('-v, --verbose', '详细输出')
    .action(async (opts: ValidateOptions) => {
      await executeValidate(opts);
    });

  return cmd;
}

async function executeValidate(opts: ValidateOptions): Promise<number> {
  // 验证至少提供了 schema 或 constraints 之一
  if (!opts.schema && !opts.constraints) {
    console.error(chalk.red('✗ 请提供 --schema 或 --constraints 参数'));
    console.error(chalk.dim('用法: his-log-synthesizer validate --schema <path> --constraints <path>'));
    return 1;
  }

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
  const pythonArgs: string[] = ['-m', 'src.cli', 'validate'];

  if (opts.schema) {
    pythonArgs.push('--schema', opts.schema);
  }
  if (opts.constraints) {
    pythonArgs.push('--constraints', opts.constraints);
  }
  if (opts.verbose) {
    pythonArgs.push('--verbose');
  }

  // 确定 Python 解释器和工作目录
  const workDir = findProjectRoot();
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

  return new Promise((resolve) => {
    console.log(chalk.cyan('开始验证 Schema 和约束...'));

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
      if (code === 0) {
        // 解析 Python 输出，获取验证报告
        try {
          const result = JSON.parse(stdoutData);
          displayValidationReport(result, opts.verbose || false);
          console.log(chalk.green('✓ 验证通过'));
          resolve(0);
        } catch {
          // 输出不是 JSON，直接显示
          if (stdoutData) {
            console.log(stdoutData);
          }
          if (code === 0) {
            console.log(chalk.green('✓ 验证通过'));
            resolve(0);
          } else {
            console.error(chalk.red(`✗ 验证失败 (退出码: ${code})`));
            resolve(code || 1);
          }
        }
      } else {
        console.error(chalk.red(`✗ 验证失败 (退出码: ${code})`));
        if (stderrData) {
          console.error(chalk.dim(stderrData));
        }
        if (stdoutData && opts.verbose) {
          console.log(chalk.dim(stdoutData));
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

function displayValidationReport(report: any, verbose: boolean): void {
  console.log(chalk.bold('\n验证报告:'));

  // Schema 信息
  if (report.schema) {
    console.log(chalk.bold('  Schema 信息:'));
    console.log(`    文件: ${chalk.cyan(report.schema.file_path || 'N/A')}`);
    console.log(`    消息类型数: ${chalk.yellow(String(report.schema.message_type_count || 0))}`);
    console.log(`    总字段数: ${chalk.yellow(String(report.schema.field_count || 0))}`);

    if (verbose && report.schema.message_types) {
      console.log(chalk.bold('    消息类型列表:'));
      report.schema.message_types.forEach((mt: any) => {
        console.log(chalk.cyan(`      - ${mt.name} (${mt.field_count} 字段)`));
      });
    }

    if (report.schema.errors && report.schema.errors.length > 0) {
      console.log(chalk.red(`    解析错误: ${report.schema.errors.length}`));
      report.schema.errors.forEach((err: any) => {
        console.log(chalk.red(`      - ${err}`));
      });
    }
  }

  // 约束规则信息
  if (report.constraints) {
    console.log(chalk.bold('  约束规则信息:'));
    console.log(`    文件: ${chalk.cyan(report.constraints.file_path || 'N/A')}`);
    console.log(`    约束规则数: ${chalk.yellow(String(report.constraints.rule_count || 0))}`);

    if (verbose && report.constraints.rules) {
      console.log(chalk.bold('    约束规则列表:'));
      report.constraints.rules.forEach((rule: any) => {
        const typeLabel = rule.type || 'unknown';
        console.log(chalk.cyan(`      - [${typeLabel}] ${rule.description || rule.name || 'N/A'}`));
      });
    }

    if (report.constraints.errors && report.constraints.errors.length > 0) {
      console.log(chalk.red(`    加载错误: ${report.constraints.errors.length}`));
      report.constraints.errors.forEach((err: any) => {
        console.log(chalk.red(`      - ${err}`));
      });
    }
  }

  // 冲突检测
  if (report.conflicts && report.conflicts.length > 0) {
    console.log(chalk.bold(chalk.red('\n  检测到约束冲突:')));
    report.conflicts.forEach((conflict: any) => {
      console.log(chalk.red(`    - ${conflict.description || JSON.stringify(conflict)}`));
    });
  } else if (report.conflicts !== undefined) {
    console.log(chalk.dim('  约束冲突: 无'));
  }

  // 总结
  const hasErrors = (report.schema?.errors?.length || 0) > 0 ||
                    (report.constraints?.errors?.length || 0) > 0 ||
                    (report.conflicts?.length || 0) > 0;

  if (hasErrors) {
    console.log(chalk.red('\n✗ 验证未通过 - 发现错误或冲突'));
  }
}