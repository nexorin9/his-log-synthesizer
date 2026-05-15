import chalk from 'chalk';

interface ProgressBarOptions {
  total: number;
  width?: number;
  completeChar?: string;
  incompleteChar?: string;
}

export function createProgressBar(options: ProgressBarOptions) {
  const { total, width = 40, completeChar = '█', incompleteChar = '░' } = options;

  let current = 0;

  function update(currentValue: number): void {
    current = currentValue;
    render();
  }

  function render(): void {
    const progress = Math.min(current / total, 1);
    const filledWidth = Math.floor(progress * width);
    const emptyWidth = width - filledWidth;

    const bar = completeChar.repeat(filledWidth) + incompleteChar.repeat(emptyWidth);
    const percent = (progress * 100).toFixed(0);

    process.stdout.write(`\r${chalk.cyan('[')}${chalk.green(bar)}${chalk.cyan(']')} ${percent}% (${current}/${total})`);
  }

  function complete(): void {
    process.stdout.write('\n');
  }

  return { update, complete };
}

export function createSimpleProgress(label: string = '进度') {
  let completed = 0;
  const total = 100;

  function tick(step: number = 1): void {
    completed += step;
    const percent = Math.min((completed / total) * 100, 100);
    process.stdout.write(`\r${chalk.cyan(label)}: ${percent.toFixed(0)}%`);
    if (completed >= total) {
      process.stdout.write('\n');
    }
  }

  return { tick, complete: () => process.stdout.write('\n') };
}