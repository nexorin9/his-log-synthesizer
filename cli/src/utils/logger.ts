import chalk, { Chalk } from 'chalk';

/**
 * 日志级别
 */
export enum LogLevel {
  DEBUG = 0,
  INFO = 1,
  WARN = 2,
  ERROR = 3,
}

/**
 * Logger 配置
 */
interface LoggerConfig {
  level: LogLevel;
  timestamps: boolean;
}

/**
 * 创建 logger 实例
 */
export function createLogger(config: Partial<LoggerConfig> = {}): Logger {
  const logger = new Logger(config);
  return logger;
}

class Logger {
  private level: LogLevel;
  private timestamps: boolean;

  constructor(config: Partial<LoggerConfig> = {}) {
    this.level = config.level ?? LogLevel.INFO;
    this.timestamps = config.timestamps ?? true;
  }

  setLevel(level: LogLevel): void {
    this.level = level;
  }

  debug(message: string, ...args: any[]): void {
    if (this.level <= LogLevel.DEBUG) {
      this.log('DEBUG', chalk.gray, message, args);
    }
  }

  info(message: string, ...args: any[]): void {
    if (this.level <= LogLevel.INFO) {
      this.log('INFO', chalk.blue, message, args);
    }
  }

  warn(message: string, ...args: any[]): void {
    if (this.level <= LogLevel.WARN) {
      this.log('WARN', chalk.yellow, message, args);
    }
  }

  error(message: string, ...args: any[]): void {
    if (this.level <= LogLevel.ERROR) {
      this.log('ERROR', chalk.red, message, args);
    }
  }

  success(message: string, ...args: any[]): void {
    this.log('SUCCESS', chalk.green, message, args);
  }

  private log(level: string, color: Chalk, message: string, args: any[]): void {
    const timestamp = this.timestamps ? chalk.dim(`[${new Date().toISOString()}] `) : '';
    const prefix = color(`[${level}]`);
    const msg = args.length > 0 ? `${message} ${args.join(' ')}` : message;
    console.log(`${timestamp}${prefix} ${msg}`);
  }
}

export const logger = createLogger();