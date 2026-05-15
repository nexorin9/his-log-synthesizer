#!/usr/bin/env node

import { Command } from 'commander';
import chalk from 'chalk';
import { createGenerateCommand } from './commands/generate';
import { createValidateCommand } from './commands/validate';
import { createFaultCommand } from './commands/fault';
import { createDiffCommand } from './commands/diff';
import { createWizardCommand } from './commands/wizard';

const program = new Command();

program
  .name('his-log-synthesizer')
  .description('HIS接口合成日志生成器 - 基于接口Schema和业务语义约束自动生成合成日志')
  .version('1.0.0');

// 注册子命令
program.addCommand(createGenerateCommand());
program.addCommand(createValidateCommand());
program.addCommand(createFaultCommand());
program.addCommand(createDiffCommand());
program.addCommand(createWizardCommand());

// 默认显示帮助
if (process.argv.length === 2) {
  program.help();
}

program.parse(process.argv);