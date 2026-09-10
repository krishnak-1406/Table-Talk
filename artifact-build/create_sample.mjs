import fs from "node:fs/promises";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const outputDir = "outputs/tabletalk-sample-20260909";
await fs.mkdir(outputDir, { recursive: true });

const workbook = Workbook.create();
const sheet = workbook.worksheets.add("Employees");
sheet.showGridLines = false;

const rows = [
  ["employee_id", "name", "city", "department", "age", "salary", "sales", "joining_date", "performance_rating"],
  ["E001", "Asha Mehta", "Delhi", "Engineering", 28, 92000, 145000, new Date("2022-04-18"), 4.5],
  ["E002", "Ravi Sharma", "Indore", "Sales", 33, 78000, 238000, new Date("2020-08-03"), 4.2],
  ["E003", "Neha Verma", "Bhopal", "Marketing", 26, 68000, 98000, new Date("2023-01-10"), 4.0],
  ["E004", "Arjun Patel", "Delhi", "Sales", 31, 85000, 265000, new Date("2021-06-21"), 4.7],
  ["E005", "Priya Nair", "Indore", "Engineering", 29, 105000, 172000, new Date("2019-11-14"), 4.8],
  ["E006", "Kabir Singh", "Mumbai", "Finance", 37, 96000, 121000, new Date("2018-02-06"), 4.3],
  ["E007", "Isha Gupta", "Bhopal", "Sales", 24, 62000, 189000, new Date("2024-03-27"), 3.9],
  ["E008", "Vikram Rao", "Delhi", "Engineering", 35, 112000, 201000, new Date("2017-09-09"), 4.9],
  ["E009", "Sana Khan", "Indore", "Marketing", 27, 71000, 115000, new Date("2022-07-12"), 4.1],
  ["E010", "Dev Kapoor", "Mumbai", "Sales", 30, 81000, 246000, new Date("2021-12-01"), 4.4],
  ["E011", "Meera Joshi", "Delhi", "Finance", 32, 89000, 131000, new Date("2020-05-19"), 4.6],
  ["E012", "Rohan Das", "Bhopal", "Engineering", 25, 65000, 109000, new Date("2023-09-04"), 3.8],
];
sheet.getRange("A1:I13").values = rows;
sheet.tables.add("A1:I13", true, "EmployeesTable");

sheet.getRange("A1:I1").format = {
  fill: "#11251F",
  font: { name: "Arial", size: 10, bold: true, color: "#FFFFFF" },
  horizontalAlignment: "center",
  verticalAlignment: "center",
};
sheet.getRange("A2:I13").format = { font: { name: "Arial", size: 10, color: "#11251F" }, verticalAlignment: "center" };
sheet.getRange("E2:E13").format.numberFormat = "#,##0";
sheet.getRange("F2:G13").format.numberFormat = "#,##0";
sheet.getRange("H2:H13").format.numberFormat = "yyyy-mm-dd";
sheet.getRange("I2:I13").format.numberFormat = "0.0";
sheet.getRange("A1:I13").format.autofitColumns();
sheet.getRange("A1:I13").format.autofitRows();
sheet.getRange("B1:B13").format.columnWidth = 18;
sheet.getRange("D1:D13").format.columnWidth = 15;
sheet.getRange("H1:H13").format.columnWidth = 14;
sheet.getRange("A1:I13").format.borders = { preset: "outside", style: "thin", color: "#D9D9D9" };
sheet.freezePanes.freezeRows(1);

workbook.recalculate();
const check = await workbook.inspect({ kind: "table", range: "Employees!A1:I13", include: "values,formulas", tableMaxRows: 15, tableMaxCols: 10 });
console.log(check.ndjson);
const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!", options: { useRegex: true, maxResults: 50 }, summary: "formula error scan" });
console.log(errors.ndjson);
const preview = await workbook.render({ sheetName: "Employees", range: "A1:I13", scale: 1.5, format: "png" });
await fs.writeFile(`${outputDir}/preview.png`, new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(`${outputDir}/tabletalk_employee_sample.xlsx`);
