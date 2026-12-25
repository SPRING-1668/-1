// 把 lab02 的 report.md 重排为模板 9 章：必答分析题并入第 5 章，新增第 7 章 AI 使用说明
const fs = require("fs");
const path = require("path");
const ROOT = "e:\\Desktop\\云计算课程\\BDP-main";
const src = path.join(ROOT, "submissions/lab02/report.md");
const dst = path.join(ROOT, "outputs/_docxgen/src/lab02.md");

const raw = fs.readFileSync(src, "utf8").replace(/\r\n/g, "\n");
const chunks = raw.split(/\n(?=## )/);
const find = (prefix) => chunks.find((c) => c.startsWith(prefix));

const c1 = find("## 1."), c2 = find("## 2."), c3 = find("## 3."), c4 = find("## 4."),
      c5 = find("## 5."), c6 = find("## 6."), c7 = find("## 7."), c8 = find("## 8."), c9 = find("## 9.");
if (!c1 || !c9 || !c7) throw new Error("section split failed");

// 必答分析题并入第 5 章：7.1..7.6 -> 5.6.1..5.6.6
let qa = c7.replace(/^## 7\. 必答分析题/, "### 5.6 必答分析题（逐题作答）");
qa = qa.replace(/^### 7\.(\d+)/gm, "#### 5.6.$1");
qa = qa.replace(/\n### /g, "\n#### ");

const ai = `## 7. AI 使用与独立完成说明

本节说明 AI 助手在本实验中的实际用途：整理 PowerShell 命令与 diff 格式、协助报告排版与章节归并。运行前的六行小表手算、阈值 1200 的三项预测、布尔探针改字符串的改动与结果解释均由本人独立完成，并由本人逐项复核。

本人用于核实建议的检查：按第 5 章守恒式核算 13405（合法独特）+ 67（重复）+ 6628（policy_input_limit 拒绝）+ 1（负数）+ 1（无时区）= 20102，确认 \"valid_unique 减少 6595\" 与 \"阈值拒绝 6628\" 是两个不同口径的数字，报告中分别表述，未混用。

本报告的结果数值、截图与运行 JSON 均来自本人实际运行，AI 未生成任何实验数字，也未补写未运行的过程。`;

const out = [c1.trimEnd(), c2.trimEnd(), c3.trimEnd(), c4.trimEnd(),
  c5.trimEnd() + "\n\n" + qa.trimEnd(), c6.trimEnd(), ai, c8.trimEnd(), c9.trimEnd()].join("\n\n") + "\n";
fs.writeFileSync(dst, out, "utf8");
console.log("written " + dst + "  " + out.length + " chars");
console.log("H2 count=" + (out.match(/\n## /g) || []).length);
