import chalk from 'chalk';

interface Column {
  header: string;
  width: number;
  align?: 'left' | 'center' | 'right';
}

interface TableOptions {
  columns: Column[];
  showHeader?: boolean;
  borderStyle?: 'single' | 'double' | 'none';
}

/**
 * 创建表格格式化器
 */
export function createTable(options: TableOptions) {
  const { columns, showHeader = true, borderStyle = 'single' } = options;

  function getBorder(): { top: string; mid: string; bottom: string } {
    switch (borderStyle) {
      case 'double':
        return { top: '╔', mid: '╠', bottom: '║' };
      case 'none':
        return { top: '', mid: '', bottom: '' };
      default:
        return { top: '┌', mid: '├', bottom: '└' };
    }
  }

  function pad(text: string, width: number, align: 'left' | 'center' | 'right' = 'left'): string {
    const str = String(text);
    const len = str.length;
    if (len >= width) return str.substring(0, width);

    const padding = width - len;
    switch (align) {
      case 'center': {
        const left = Math.floor(padding / 2);
        const right = padding - left;
        return ' '.repeat(left) + str + ' '.repeat(right);
      }
      case 'right':
        return ' '.repeat(padding) + str;
      default:
        return str + ' '.repeat(padding);
    }
  }

  function renderRow(values: string[], isHeader: boolean = false): string {
    const cells = columns.map((col, i) => {
      const value = values[i] ?? '';
      const aligned = pad(value, col.width, col.align || 'left');
      return isHeader ? chalk.bold(aligned) : aligned;
    });
    return cells.join(' │ ');
  }

  function renderSeparator(char: string): string {
    return columns.map(col => char.repeat(col.width)).join('─┼─');
  }

  const border = getBorder();

  function toString(rows: string[][]): string {
    const lines: string[] = [];

    if (borderStyle !== 'none') {
      lines.push(`${border.top}─${renderSeparator('─')}─${border.top.includes('╔') ? '╗' : '┐'}`);
    }

    if (showHeader) {
      const headerRow = columns.map(col => pad(col.header, col.width, col.align || 'left'));
      lines.push(`${border.top.includes('╔') ? '║' : '│'} ${renderRow(columns.map(c => c.header), true)} ${border.top.includes('╔') ? '║' : '│'}`);
      lines.push(`${border.mid}─${renderSeparator('─')}─${border.mid.includes('╠') ? '╣' : '┤'}`);
    }

    for (const row of rows) {
      lines.push(`${border.bottom.includes('║') ? '║' : '│'} ${renderRow(row)} ${border.bottom.includes('║') ? '║' : '│'}`);
    }

    if (borderStyle !== 'none') {
      const bottomChar = borderStyle === 'double' ? '╩' : '┴';
      const topChar = borderStyle === 'double' ? '╧' : '┴';
      lines.push(`${bottomChar}─${renderSeparator('─')}─${topChar}`);
    }

    return lines.join('\n');
  }

  return { toString };
}

/**
 * 打印简单的两列表格
 */
export function printSimpleTable(left: string, right: string | number): void {
  console.log(`  ${chalk.cyan(left.padEnd(30))} ${chalk.dim(':')} ${right}`);
}

/**
 * 打印统计摘要表格
 */
export function printSummaryTable(stats: Record<string, string | number>): void {
  const rows = Object.entries(stats).map(([key, value]) => [key, String(value)]);
  const table = createTable({
    columns: [
      { header: '指标', width: 30, align: 'left' },
      { header: '值', width: 20, align: 'right' },
    ],
  });
  console.log(table.toString(rows));
}