#!/usr/bin/env node

import { Command } from 'commander';
import inquirer from 'inquirer';
import * as fs from 'fs';
import * as path from 'path';
import chalk from 'chalk';

interface WizardAnswers {
  schemaPath: string;
  messageTypes: string[];
  constraintsPath: string;
  outputFormat: 'json' | 'jsonl' | 'csv';
  outputPath: string;
  recordCount: number;
  faultRate: number;
  template: string;
  saveConfig: boolean;
}

interface ConfigTemplate {
  name: string;
  description: string;
  schema: string;
  constraints: string;
}

const TEMPLATES: ConfigTemplate[] = [
  {
    name: '门诊HIS',
    description: '门诊挂号、就诊、收费、发药完整流程',
    schema: 'data/schemas/outpatient_register.json',
    constraints: 'data/constraints/default.yaml'
  },
  {
    name: '住院HIS',
    description: '住院患者入出转与医嘱计费流程',
    schema: 'data/schemas/inpatient_register.json',
    constraints: 'data/constraints/default.yaml'
  },
  {
    name: 'LIS检验',
    description: '检验科样本接收、检测、报告流程',
    schema: 'data/schemas/lis_order.json',
    constraints: 'data/constraints/default.yaml'
  },
  {
    name: 'PACS影像',
    description: '影像检查申请、拍摄、报告流程',
    schema: 'data/schemas/pacs_order.json',
    constraints: 'data/constraints/default.yaml'
  },
  {
    name: '自定义',
    description: '手动配置 Schema 和约束文件路径',
    schema: '',
    constraints: ''
  }
];

export function createWizardCommand(): Command {
  const cmd = new Command('wizard');
  cmd
    .description('交互式配置向导 - 引导用户配置合成日志生成参数')
    .option('-o, --output <path>', '保存配置文件路径', '.synthesizerrc')
    .action(async (opts) => {
      await executeWizard(opts);
    });

  return cmd;
}

async function executeWizard(opts: { output?: string }): Promise<number> {
  console.log(chalk.bold('\n=== HIS日志合成器 - 配置向导 ===\n'));
  console.log(chalk.dim('本向导将引导您配置合成日志生成参数\n'));

  try {
    const answers = await inquirer.prompt<WizardAnswers>([
      {
        type: 'list',
        name: 'template',
        message: '请选择配置模板：',
        choices: TEMPLATES.map(t => ({
          name: `${t.name} - ${t.description}`,
          value: t.name
        })),
        default: '门诊HIS'
      },
      {
        type: 'input',
        name: 'schemaPath',
        message: '请输入 Schema 文件路径：',
        default: (answers: WizardAnswers) => {
          const template = TEMPLATES.find(t => t.name === answers.template);
          return template?.schema || 'data/schemas/outpatient_register.json';
        },
        validate: (input) => {
          if (!input.trim()) {
            return 'Schema 文件路径不能为空';
          }
          return true;
        }
      },
      {
        type: 'input',
        name: 'constraintsPath',
        message: '请输入约束规则文件路径：',
        default: (answers: WizardAnswers) => {
          const template = TEMPLATES.find(t => t.name === answers.template);
          return template?.constraints || 'data/constraints/default.yaml';
        },
        validate: (input) => {
          if (!input.trim()) {
            return '约束规则文件路径不能为空';
          }
          return true;
        }
      },
      {
        type: 'checkbox',
        name: 'messageTypes',
        message: '请选择要包含的消息类型（留空则包含所有）：',
        choices: [
          { name: '挂号 (register)', value: 'register', checked: true },
          { name: '分诊 (triage)', value: 'triage', checked: true },
          { name: '就诊 (examine)', value: 'examine', checked: true },
          { name: '医嘱 (order)', value: 'order', checked: true },
          { name: '收费 (charge)', value: 'charge', checked: true },
          { name: '发药 (dispense)', value: 'dispense', checked: true },
          { name: '检验 (lab)', value: 'lab' },
          { name: '影像 (radiology)', value: 'radiology' },
          { name: '报告 (report)', value: 'report' },
          { name: '出院结算 (checkout)', value: 'checkout' }
        ]
      },
      {
        type: 'list',
        name: 'outputFormat',
        message: '请选择输出格式：',
        choices: [
          { name: 'JSON（数组格式）', value: 'json' },
          { name: 'JSON Lines（每行一条记录）', value: 'jsonl' },
          { name: 'CSV（逗号分隔值）', value: 'csv' }
        ],
        default: 'jsonl'
      },
      {
        type: 'input',
        name: 'outputPath',
        message: '请输入输出文件路径（默认输出到 stdout）：',
        default: 'output/synthetic_logs.jsonl'
      },
      {
        type: 'number',
        name: 'recordCount',
        message: '请输入要生成的记录数：',
        default: 100,
        validate: (input) => {
          if (input < 1) {
            return '记录数必须大于0';
          }
          if (input > 1000000) {
            return '记录数不能超过1000000';
          }
          return true;
        }
      },
      {
        type: 'number',
        name: 'faultRate',
        message: '请输入故障注入率 (0.0-1.0)：',
        default: 0,
        validate: (input) => {
          if (input < 0 || input > 1) {
            return '故障注入率必须在 0.0 到 1.0 之间';
          }
          return true;
        }
      },
      {
        type: 'confirm',
        name: 'saveConfig',
        message: '是否将配置保存到文件？',
        default: true
      }
    ]);

    // 构建配置对象
    const config = {
      schema: answers.schemaPath,
      constraints: answers.constraintsPath,
      message_types: answers.messageTypes.length > 0 ? answers.messageTypes : undefined,
      output: answers.outputPath || undefined,
      format: answers.outputFormat,
      count: answers.recordCount,
      fault_rate: answers.faultRate > 0 ? answers.faultRate : undefined
    };

    // 移除 undefined 值
    const cleanConfig: Record<string, any> = {};
    Object.entries(config).forEach(([key, value]) => {
      if (value !== undefined) {
        cleanConfig[key] = value;
      }
    });

    // 保存配置文件
    if (answers.saveConfig) {
      const configPath = opts.output || '.synthesizerrc';
      const absolutePath = path.resolve(configPath);

      // 确保目录存在
      const dir = path.dirname(absolutePath);
      if (!fs.existsSync(dir)) {
        fs.mkdirSync(dir, { recursive: true });
      }

      fs.writeFileSync(absolutePath, JSON.stringify(cleanConfig, null, 2), 'utf-8');
      console.log(chalk.green(`\n✓ 配置已保存到: ${absolutePath}`));
    }

    // 显示配置摘要
    console.log(chalk.bold('\n=== 配置摘要 ===\n'));
    console.log(`  Schema 文件: ${chalk.cyan(answers.schemaPath)}`);
    console.log(`  约束规则: ${chalk.cyan(answers.constraintsPath)}`);
    if (answers.messageTypes.length > 0) {
      console.log(`  消息类型: ${chalk.yellow(answers.messageTypes.join(', '))}`);
    } else {
      console.log(`  消息类型: ${chalk.dim('全部')}`);
    }
    console.log(`  输出格式: ${chalk.magenta(answers.outputFormat)}`);
    if (answers.outputPath) {
      console.log(`  输出路径: ${chalk.cyan(answers.outputPath)}`);
    }
    console.log(`  记录数: ${chalk.yellow(String(answers.recordCount))}`);
    if (answers.faultRate > 0) {
      console.log(`  故障注入率: ${chalk.red(String(answers.faultRate))}`);
    }

    console.log(chalk.bold('\n=== 下一步 ===\n'));
    console.log(chalk.dim('使用以下命令生成合成日志：'));
    if (answers.saveConfig) {
      console.log(chalk.cyan(`  his-log-synthesizer generate --config ${opts.output || '.synthesizerrc'}`));
    } else {
      const args = [
        `his-log-synthesizer generate`,
        `--schema "${answers.schemaPath}"`,
        `--constraints "${answers.constraintsPath}"`,
        `--format ${answers.outputFormat}`,
        `--count ${answers.recordCount}`
      ].filter(Boolean).join(' \\\n    ');
      console.log(chalk.cyan(args));
    }

    console.log();
    return 0;
  } catch (err: any) {
    if (err?.name === 'CancelledError') {
      console.log(chalk.yellow('\n向导已取消'));
      return 0;
    }
    throw err;
  }
}