import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const [inputPath, outputPath, previewDir] = process.argv.slice(2);
if (!inputPath || !outputPath) throw new Error('Usage: node build.mjs data.json output.xlsx [preview-dir]');
const input = JSON.parse(await fs.readFile(inputPath, 'utf8'));
if (input.some(item => item.sources.some(source => path.resolve(source.file) === path.resolve(outputPath)))) {
  throw new Error('输出路径不能覆盖源文件');
}
const column = number => {
  let label = '';
  while (number) {
    number--;
    label = String.fromCharCode(65 + number % 26) + label;
    number = Math.floor(number / 26);
  }
  return label;
};
const workbook = Workbook.create();
for (const item of input) {
  const company = item.sources[0];
  const departments = item.sources.slice(1);
  const size = departments.length + 4;
  const lastCol = column(2 + size * 2);
  const lastRow = 8 + company.rows.length;
  const sheet = workbook.worksheets.add(`${item.year}年${item.month}月`);
  sheet.showGridLines = false;
  const body = sheet.getRange(`B2:${lastCol}${lastRow}`);
  body.format.font = { name: 'Helvetica Neue', size: 10, color: '#222222' };
  body.format.verticalAlignment = 'center';
  body.format.rowHeight = 14;
  sheet.getRange(`A1:A${lastRow}`).format.columnWidth = 2.83203125;
  sheet.getRange(`B1:B${lastRow}`).format.columnWidth = 43;
  sheet.getRange(`C1:${lastCol}${lastRow}`).format.columnWidth = 18;
  sheet.getRange('B2').values = [[`${item.year}年${item.month}月费用报表数核对`]];
  sheet.getRange(`B2:${lastCol}2`).format.borders = { bottom: { style: 'thin', color: '#B7C9D6' } };
  sheet.getRange('B2').format.font = { name: 'Helvetica Neue', size: 14, bold: true, color: '#233B50' };
  sheet.getRange(`B2:${lastCol}2`).format.rowHeight = 24;
  sheet.getRange('B3').values = [[sheet.name]];
  sheet.getRange('B5').values = [['金额单位：人民币元。累计数直接取自各月原报表。']];
  sheet.getRange('B6').values = [['源表空白保留空白，核对时按0计。差额＝部门合计－公司数，保留两位小数。']];
  sheet.getRange('B5:B6').format.font.italic = true;
  const headers = ['预算科目'];
  for (const metric of ['当月报表数', '累计报表数']) {
    headers.push(...departments.map(source => `${source.name.replace('（', '\n（')}\n${metric}`));
    headers.push(`公司\n${metric}`, `部门合计\n${metric}`, '差额\n部门合计－公司', `部门合计是否\n等于公司（${metric}）`);
  }
  sheet.getRange(`B8:${lastCol}8`).values = [headers];
  const header = sheet.getRange(`B8:${lastCol}8`);
  header.format.fill = '#F2F2F2';
  header.format.font.bold = true;
  header.format.horizontalAlignment = 'center';
  header.format.wrapText = true;
  header.format.rowHeight = 56;
  sheet.getRange(`B9:${lastCol}${lastRow}`).values = company.rows.map((row, index) => [
    row.label,
    ...[0, 1].flatMap(metric => [
      ...departments.map(source => source.rows[index].values[metric]),
      row.values[metric], null, null, null,
    ]),
  ]);
  sheet.getRange(`C9:${lastCol}${lastRow}`).format.horizontalAlignment = 'right';
  sheet.getRange(`C9:${lastCol}${lastRow}`).setNumberFormat('#,##0.00;[Red](#,##0.00);"-"');
  for (const metric of [0, 1]) {
    const startIndex = 3 + metric * size;
    const start = column(startIndex);
    const end = column(startIndex + departments.length - 1);
    const companyCol = column(startIndex + departments.length);
    const sumCol = column(startIndex + departments.length + 1);
    const differenceCol = column(startIndex + departments.length + 2);
    const statusCol = column(startIndex + departments.length + 3);
    sheet.getRange(`${start}7`).values = [[['当月报表数', '累计报表数'][metric]]];
    sheet.getRange(`${start}7:${statusCol}7`).format.fill = '#DEE8EF';
    sheet.getRange(`${start}7:${statusCol}7`).format.font.bold = true;
    sheet.getRange(`${start}9:${companyCol}${lastRow}`).format.font.color = '#0000FF';
    sheet.getRange(`${sumCol}9:${statusCol}${lastRow}`).formulas = company.rows.map((row, index) => {
      const number = index + 9;
      return [`=SUM(${start}${number}:${end}${number})`,
        `=ROUND(${sumCol}${number}-${companyCol}${number},2)`,
        `=IF(${differenceCol}${number}=0,"是","否")`];
    });
    sheet.getRange(`${companyCol}8:${companyCol}${lastRow}`).format.borders = { left: { style: 'thin', color: '#B7C9D6' } };
    sheet.getRange(`${statusCol}9:${statusCol}${lastRow}`).conditionalFormats.add('containsText', {
      text: '否', format: { fill: '#FCE4E4', font: { color: '#A61B1B', bold: true } },
    });
    sheet.getRange(`${differenceCol}9:${differenceCol}${lastRow}`).conditionalFormats.add('cellIs', {
      operator: 'notEqual', formula: 0, format: { fill: '#FCE4E4', font: { color: '#A61B1B' } },
    });
    workbook.recalculate();
    const original = sheet.getRange(`${start}9`).values[0][0];
    const previousTotal = sheet.getRange(`${sumCol}9`).values[0][0];
    const previousDifference = sheet.getRange(`${differenceCol}9`).values[0][0];
    sheet.getRange(`${start}9`).values = [[(original ?? 0) + 1]];
    workbook.recalculate();
    const expectedDifference = Math.round((previousDifference + 1) * 100) / 100;
    if (Math.abs(sheet.getRange(`${sumCol}9`).values[0][0] - previousTotal - 1) > 0.000001
      || Math.abs(sheet.getRange(`${differenceCol}9`).values[0][0] - expectedDifference) > 0.000001
      || sheet.getRange(`${statusCol}9`).values[0][0] !== (expectedDifference === 0 ? '是' : '否')) {
      throw new Error(`输入联动验证失败：${sheet.name}`);
    }
    sheet.getRange(`${start}9`).values = [[original]];
  }
  for (const [index, row] of company.rows.entries()) {
    if (row.label.endsWith('合计')) {
      const total = sheet.getRange(`B${index + 9}:${lastCol}${index + 9}`);
      total.format.fill = '#E8EEF3';
      total.format.font.bold = true;
      total.format.borders = { top: { style: 'thin', color: '#A8BBC9' } };
    }
  }
  sheet.freezePanes.freezeRows(8);
  sheet.freezePanes.freezeColumns(2);
  sheet.tabColor = '#233B50';
  sheet.tables.add(`B8:${lastCol}${lastRow}`, true, `Report${item.year}M${item.month}`).style = 'TableStyleLight1';
}
workbook.recalculate();
console.log((await workbook.inspect({
  kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!',
  options: { useRegex: true, maxResults: 20 }, summary: 'Formula error scan',
})).ndjson);
await fs.mkdir(path.dirname(outputPath), { recursive: true });
await (await SpreadsheetFile.exportXlsx(workbook)).save(outputPath);
if (previewDir) {
  await fs.mkdir(previewDir, { recursive: true });
  for (const item of input) {
    const departmentCount = item.sources.length - 1;
    const lastRow = Math.min(16, 8 + item.sources[0].rows.length);
    for (const [label, range] of [
      ['部门', `B7:${column(Math.min(6, departmentCount + 3))}${lastRow}`],
      ['核对', `${column(departmentCount + 2)}7:${column(departmentCount + 6)}${lastRow}`],
    ]) {
      const preview = await workbook.render({ sheetName: `${item.year}年${item.month}月`, range, scale: 1.5, format: 'png' });
      await fs.writeFile(path.join(previewDir, `${item.year}-${item.month}-${label}.png`),
        new Uint8Array(await preview.arrayBuffer()));
    }
  }
}
console.log(outputPath);
