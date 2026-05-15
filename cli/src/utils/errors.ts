import chalk from 'chalk';
import { logger } from './logger';

/**
 * CLI 错误类型
 */
export enum CliErrorType {
  VALIDATION_ERROR = 'VALIDATION_ERROR',
  FILE_ERROR = 'FILE_ERROR',
  PYTHON_ENGINE_ERROR = 'PYTHON_ENGINE_ERROR',
  SCHEMA_ERROR = 'SCHEMA_ERROR',
  CONSTRAINT_ERROR = 'CONSTRAINT_ERROR',
  GENERATION_ERROR = 'GENERATION_ERROR',
  UNKNOWN_ERROR = 'UNKNOWN_ERROR',
}

/**
 * CLI 错误配置
 */
interface CliErrorConfig {
  type: CliErrorType;
  code: number;
  message: string;
  hint?: string;
  details?: string;
}

/**
 * 自定义 CLI 错误
 */
export class CliError extends Error {
  public readonly type: CliErrorType;
  public readonly code: number;
  public readonly hint?: string;
  public readonly details?: string;

  constructor(config: CliErrorConfig) {
    super(config.message);
    this.name = 'CliError';
    this.type = config.type;
    this.code = config.code;
    this.hint = config.hint;
    this.details = config.details;
  }

  toString(): string {
    let output = chalk.red(`[${this.type}] ${this.message}`);
    if (this.hint) {
      output += chalk.dim(`\n  提示: ${this.hint}`);
    }
    if (this.details) {
      output += chalk.dim(`\n  详情: ${this.details}`);
    }
    return output;
  }
}

/**
 * 创建验证错误
 */
export function validationError(message: string, hint?: string): CliError {
  return new CliError({
    type: CliErrorType.VALIDATION_ERROR,
    code: 1,
    message,
    hint,
  });
}

/**
 * 创建文件错误
 */
export function fileError(path: string, operation: string, details?: string): CliError {
  return new CliError({
    type: CliErrorType.FILE_ERROR,
    code: 2,
    message: `文件操作失败: ${operation} "${path}"`,
    hint: '请检查文件路径是否正确，以及是否具有读写权限',
    details,
  });
}

/**
 * 创建 Python 引擎错误
 */
export function pythonEngineError(message: string, details?: string): CliError {
  return new CliError({
    type: CliErrorType.PYTHON_ENGINE_ERROR,
    code: 3,
    message: `Python 引擎错误: ${message}`,
    hint: '请检查 Python 环境是否正确安装，以及依赖是否完整',
    details,
  });
}

/**
 * 创建 Schema 错误
 */
export function schemaError(message: string, hint?: string, details?: string): CliError {
  return new CliError({
    type: CliErrorType.SCHEMA_ERROR,
    code: 4,
    message: `Schema 错误: ${message}`,
    hint,
    details,
  });
}

/**
 * 创建约束错误
 */
export function constraintError(message: string, hint?: string, details?: string): CliError {
  return new CliError({
    type: CliErrorType.CONSTRAINT_ERROR,
    code: 5,
    message: `约束规则错误: ${message}`,
    hint,
    details,
  });
}

/**
 * 创建生成错误
 */
export function generationError(message: string, hint?: string, details?: string): CliError {
  return new CliError({
    type: CliErrorType.GENERATION_ERROR,
    code: 6,
    message: `日志生成错误: ${message}`,
    hint,
    details,
  });
}

/**
 * 统一错误处理
 */
export function handleCliError(error: unknown): number {
  if (error instanceof CliError) {
    console.error(error.toString());
    return error.code;
  }

  if (error instanceof Error) {
    console.error(chalk.red(`[${CliErrorType.UNKNOWN_ERROR}] ${error.message}`));
    if (process.env.DEBUG) {
      console.error(chalk.dim(error.stack));
    }
    return 1;
  }

  console.error(chalk.red(`[${CliErrorType.UNKNOWN_ERROR}] 未知错误: ${String(error)}`));
  return 1;
}

/**
 * Python 进程错误处理
 */
export function handlePythonProcessError(
  stderr: string,
  code: number | null,
  verbose: boolean = false
): number {
  if (stderr && verbose) {
    console.error(chalk.red('Python 引擎错误输出:'));
    console.error(chalk.dim(stderr));
  }

  // 解析常见错误
  if (stderr.includes('Schema') && stderr.includes('parse')) {
    console.error(schemaError('Schema 解析失败', '请检查 Schema 文件格式是否正确', stderr).toString());
  } else if (stderr.includes('Constraint') && stderr.includes('error')) {
    console.error(constraintError('约束规则加载失败', '请检查约束规则 YAML/JSON 格式', stderr).toString());
  } else if (stderr.includes('ModuleNotFoundError')) {
    console.error(pythonEngineError('找不到必要的 Python 模块', stderr).toString());
  } else if (stderr.includes('FileNotFoundError')) {
    console.error(fileError('文件未找到', stderr).toString());
  } else if (stderr) {
    console.error(pythonEngineError(stderr).toString());
  } else {
    console.error(chalk.red(`进程异常退出 (代码: ${code})`));
  }

  return code || 1;
}