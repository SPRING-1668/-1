// 生成实验报告 DOCX：首页封面（复制课程模板首页）+ 按《实验报告模板》章节排版 + 证据截图
// 用法：node build.js lab01   （不带参数则生成全部 01—08）
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun,
  AlignmentType, HeadingLevel, BorderStyle, WidthType, ShadingType, VerticalAlign,
  PageBreak, HeightRule, LevelFormat
} = require("docx");

const ROOT = "e:\\Desktop\\云计算课程\\BDP-main";
const OUTDIR = "实验报告";
const CONTENT_W = 9026; // A4 宽 11906 - 左右页边距 2×1440
// 报告开头统一标注的代码仓库地址；留空则不插入该行
const REPO_URL = process.env.REPO_URL || "https://gitee.com/REPLACE_ME/bdp-course";

// 统一样式：正文宋体、标题黑体、西文 Times New Roman、代码 Consolas（8 份报告完全一致）
const cover = (name) => ({
  name,
  date: "2026 年 10 月 14 日",
  major: "计算机科学与技术",
  className: "计科 2 班",
  studentId: "2410311208",
  studentName: "李天乐",
  teacher: ""
});

const CONF = {
  lab01: {
    id: "01", name: "lab01",
    out: "01. 云端数据接口与可复现环境.docx",
    md: "submissions/lab01/report.md",
    cover: cover("实验01　云端数据接口与可复现环境"),
    captions: [
      "Python 3.12.4 与 .venv 解释器路径（probe-01）",
      "pip check：No broken requirements（environment）",
      "主线 S3 对象存储往返成功，哈希一致（verify）",
      "student_object_roundtrip 基线运行：默认对象键 shared/raw/demo.json",
      "改对象键为 students/2410311208/… 后哈希不变",
      "改 payload 数值后哈希变化，上传-下载仍一致",
      "预期失败：连接 http://127.0.0.1:1 被拒（EndpointConnectionError）",
      "恢复后新一轮 Moto 临时服务往返成功，哈希一致",
      "最终身份登记（final）"
    ]
  },
  lab02: {
    id: "02", name: "lab02",
    out: "02. 数据湖与质量契约.docx",
    md: "outputs/_docxgen/src/lab02.md",
    cover: cover("实验02　数据湖与质量契约"),
    captions: [
      "实验 02 身份登记（start）",
      "环境探针：Python 版本与解释器路径（probe-01）",
      "基线运行 verify：20000/100/2 数量守恒，Silver + Gold 写出",
      "Parquet 结构探查：20000 行 / 5 行组 / Zstd 压缩（probe-02）",
      "Silver 与 Gold 总量核对：totals_match=true（inspect_gold）",
      "个人政策脚本基线 MAX_INPUT_TOKENS=2000（student_quality_policy）",
      "阈值改为 1200：13405/67/6630（student_quality_policy）",
      "清单哈希核验：三个 SHA-256 全部匹配（probe-03）",
      "实验 02 身份最终登记（final）"
    ]
  },
  lab03: {
    id: "03", name: "lab03",
    out: "03. 分布式批处理与性能分析.docx",
    md: "outputs/_docxgen/src/lab03.md",
    cover: cover("实验03　分布式批处理与性能分析"),
    realShots: true,
    captions: [
      "实验 03 身份登记（start）",
      "分区与聚合探针输出：skew_ratio=5.6032（probe-02）",
      "预期失败：workers=0 被教学限制拒绝（expected-failure）",
      "错误聚合独立核验：ERROR_EXTENSION_PASS total_errors=800（check_error_extension）"
    ]
  },
  lab04: {
    id: "04", name: "lab04",
    out: "04. 增量事件处理与故障恢复.docx",
    md: "outputs/_docxgen/src/lab04.md",
    cover: cover("实验04　增量事件处理与故障恢复"),
    realShots: true,
    captions: [
      "实验 04 身份登记（start）",
      "基线 verify：initial_inserted=20000，final_rows=20002（verify）",
      "真实数据库只读检查：rows=20002 / checkpoint=20002 / matches_gold=true（inspect_state）",
      "COMMIT_EARLY=True 失败版：rows_after_failure=1，offset=0，原子性不满足（student_atomicity）",
      "COMMIT_EARLY=False 修复版：rows_after_failure=0，原子性满足（student_atomicity）",
      "实验 04 身份最终登记（final）"
    ]
  },
  lab05: {
    id: "05", name: "lab05",
    out: "05. AI知识数据与混合检索.docx",
    md: "outputs/_docxgen/src/lab05.md",
    cover: cover("实验05　AI知识数据与混合检索"),
    realShots: true,
    captions: [
      "实验 05 身份登记（start）",
      "实验 05 提交阶段登记（final）",
      "环境探针：Python 版本与解释器路径（probe-01）",
      "probe-02：raw=16 → active=13 有效文档",
      "索引片段检查：chunks=13（probe-03）",
      "分词探针：字符二元组词项（probe-04）",
      "词法检索：缓存键查询 Top-1 cache 0.33291（probe-05）",
      "public 与 internal 检索差异（probe-06）",
      "改写查询与原始查询对照（query-rewrite）",
      "词法检索对照运行（retrieval，前一次）",
      "词法检索对照运行：index_version=e6a6b9a7…（retrieval）",
      "fail-closed 验证：未知 visibility 被过滤（probe-block-01）",
      "故障注入：StaleIndexError 与 version_changed=True（probe-block-02）",
      "提交清单生成（submission）"
    ]
  },
  lab06: {
    id: "06", name: "lab06",
    out: "06. 证据问答与系统评价.docx",
    md: "outputs/_docxgen/src/lab06.md",
    cover: cover("实验06　证据问答与系统评价"),
    captions: [
      "实验 06 运行证据 1（页面原生显示学号、实验号与 run_id）",
      "实验 06 运行证据 2（页面原生显示学号、实验号与 run_id）",
      "实验 06 运行证据 3（页面原生显示学号、实验号与 run_id）",
      "实验 06 运行证据 4（页面原生显示学号、实验号与 run_id）",
      "实验 06 运行证据 5（页面原生显示学号、实验号与 run_id）",
      "实验 06 运行证据 6（页面原生显示学号、实验号与 run_id）",
      "实验 06 运行证据 7（页面原生显示学号、实验号与 run_id）"
    ]
  },
  lab07: {
    id: "07", name: "lab07",
    out: "07. 云服务部署与推理可观测性.docx",
    md: "outputs/_docxgen/src/lab07.md",
    cover: cover("实验07　云服务部署与推理可观测性"),
    captions: [
      "实验 07 运行证据 1（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 2（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 3（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 4（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 5（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 6（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 7（页面原生显示学号、实验号与 run_id）",
      "实验 07 运行证据 8（页面原生显示学号、实验号与 run_id）"
    ]
  },
  lab08: {
    id: "08", name: "lab08",
    out: "08. 数据治理与可信发布.docx",
    md: "outputs/_docxgen/src/lab08.md",
    cover: cover("实验08　数据治理与可信发布"),
    captions: [
      "发布门控运行证据 1（页面原生显示学号、实验号与 run_id）",
      "发布门控运行证据 2（页面原生显示学号、实验号与 run_id）",
      "发布门控运行证据 3（页面原生显示学号、实验号与 run_id）"
    ]
  },
  lab99: {
    id: "99", name: "lab99",
    out: "99. 云服务用量看板与重发去重.docx",
    md: "outputs/_docxgen/src/lab99.md",
    base: "e:\\Desktop\\云计算课程\\BDP-99\\提交\\课程大作业99_2410311208_李天乐",
    cover: Object.assign(cover("课程大作业99　云服务用量看板与重发去重"),
      { date: "2026 年 12 月 23 日" }),
    captions: [
      "身份登记（start）：学号 2410311208、项目号 99 与 run_id 同屏",
      "生成样例日志（generate）：20000 条基准事件 + 100 条原样重发",
      "批处理基准（batch-reference）：三服务去重与不去重用量对照",
      "去重与不去重对照（naive-vs-dedup）：虚增 100 请求 / 96861 tokens，与基准逐项一致",
      "中断恢复（recovery）：第 8000 条注入故障、续跑与重放三段记录",
      "查询接口代价（http-query）：全量重扫 132.3 ms 与接口 p95 25.63 ms"
    ]
  }
};

const CJK = "宋体";
const CJK_HEAD = "黑体";
const ASCII = "Times New Roman";
const MONO = "Consolas";
const FONT = { ascii: ASCII, hAnsi: ASCII, eastAsia: CJK };

function run(text, opts = {}) {
  return new TextRun({
    text,
    font: opts.mono ? { ascii: MONO, hAnsi: MONO, eastAsia: CJK } : FONT,
    size: opts.size || 24,
    bold: !!opts.bold,
    italics: !!opts.italics,
    color: opts.color
  });
}

// 行内解析：**粗体** 与 `代码`
function inlineRuns(text, opts = {}) {
  const baseSize = opts.size || 24;
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter((s) => s !== "");
  return parts.map((p) => {
    if (p.startsWith("**") && p.endsWith("**")) {
      return run(p.slice(2, -2), { ...opts, size: baseSize, bold: true });
    }
    if (p.startsWith("`") && p.endsWith("`")) {
      return run(p.slice(1, -1), { ...opts, size: baseSize - 2, mono: true });
    }
    return run(p, { ...opts, size: baseSize });
  });
}

function coverPage(cfg) {
  const b = { style: BorderStyle.SINGLE, size: 6, color: "000000" };
  const borders = { top: b, bottom: b, left: b, right: b, insideHorizontal: b, insideVertical: b };
  const rowsData = [
    ["实验名称", cfg.name],
    ["实验日期", cfg.date],
    ["专业", cfg.major],
    ["班级", cfg.className],
    ["学号", cfg.studentId],
    ["姓名", cfg.studentName],
    ["指导教师", cfg.teacher]
  ];
  const label = (t) => new TableCell({
    borders,
    width: { size: 2223, type: WidthType.DXA },
    verticalAlign: VerticalAlign.CENTER,
    margins: { top: 60, bottom: 60, left: 80, right: 80 },
    children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [run(t, { bold: true, size: 32 })] })]
  });
  const value = (t) => new TableCell({
    borders,
    width: { size: 5994, type: WidthType.DXA },
    verticalAlign: VerticalAlign.CENTER,
    margins: { top: 60, bottom: 60, left: 160, right: 80 },
    children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [run(t || " ", { size: 30 })] })]
  });

  return [
    new Paragraph({ spacing: { before: 1200 }, children: [] }),
    new Paragraph({ spacing: { before: 600 }, children: [] }),
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { before: 400, after: 200 },
      children: [run("《云计算与大数据处理》", { bold: true, size: 52 })]
    }),
    new Paragraph({
      alignment: AlignmentType.CENTER,
      spacing: { after: 900 },
      children: [run("实验报告", { bold: true, size: 64 })]
    }),
    new Table({
      width: { size: 8217, type: WidthType.DXA },
      columnWidths: [2223, 5994],
      alignment: AlignmentType.CENTER,
      rows: rowsData.map(([k, v]) => new TableRow({
        height: { value: 547, rule: HeightRule.ATLEAST },
        cantSplit: true,
        children: [label(k), value(v)]
      }))
    }),
    new Paragraph({ spacing: { before: 1200 }, children: [] }),
    new Paragraph({ children: [new PageBreak()] })
  ];
}

function heading(level, text) {
  const sizes = { 1: 32, 2: 28, 3: 26 };
  const sz = sizes[level] || 26;
  const clean = String(text).replace(/[`*]/g, "").trim();
  return new Paragraph({
    heading: level === 1 ? HeadingLevel.HEADING_1 : level === 2 ? HeadingLevel.HEADING_2 : HeadingLevel.HEADING_3,
    spacing: { before: level === 1 ? 320 : 240, after: 140 },
    children: [new TextRun({
      text: clean, size: sz, bold: true,
      font: { ascii: CJK_HEAD, hAnsi: CJK_HEAD, eastAsia: CJK_HEAD }
    })]
  });
}

function para(text, opts = {}) {
  return new Paragraph({
    spacing: { after: 100, line: 300 },
    indent: opts.indent ? { firstLine: 480 } : undefined,
    alignment: opts.align,
    children: inlineRuns(text)
  });
}

function bullet(text) {
  return new Paragraph({
    numbering: { reference: "bullets", level: 0 },
    spacing: { after: 80, line: 300 },
    children: inlineRuns(text)
  });
}

function codeBlock(lines) {
  return lines.map((l) => new Paragraph({
    spacing: { after: 0, line: 240 },
    shading: { fill: "F4F5F7", type: ShadingType.CLEAR },
    children: [new TextRun({
      text: l === "" ? " " : l,
      font: { ascii: MONO, hAnsi: MONO, eastAsia: CJK },
      size: 18
    })]
  }));
}

function colWidths(n) {
  const presets = {
    2: [2600, 6426],
    3: [1900, 3600, 3526],
    4: [1500, 2500, 2500, 2526],
    5: [1400, 1900, 1900, 1900, 1926],
    6: [1150, 850, 1330, 1440, 1400, 2856]
  };
  if (presets[n]) return presets[n];
  const w = Math.floor(CONTENT_W / n);
  const arr = new Array(n).fill(w);
  arr[n - 1] = CONTENT_W - w * (n - 1);
  return arr;
}

function buildTable(rows) {
  const n = Math.max(...rows.map((r) => r.length));
  const widths = colWidths(n);
  const border = { style: BorderStyle.SINGLE, size: 4, color: "A6A6A6" };
  const borders = { top: border, bottom: border, left: border, right: border, insideHorizontal: border, insideVertical: border };
  const fontSize = n >= 5 ? 17 : 19;

  const tableRows = rows.map((cells, ri) => {
    const isHead = ri === 0;
    const madeCells = [];
    for (let ci = 0; ci < n; ci++) {
      const txt = cells[ci] == null ? "" : cells[ci];
      madeCells.push(new TableCell({
        borders,
        width: { size: widths[ci], type: WidthType.DXA },
        margins: { top: 60, bottom: 60, left: 90, right: 90 },
        verticalAlign: VerticalAlign.CENTER,
        shading: isHead ? { fill: "DCE6F1", type: ShadingType.CLEAR } : undefined,
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          spacing: { after: 0, line: 240 },
          children: inlineRuns(txt, { size: fontSize, bold: isHead })
        })]
      }));
    }
    return new TableRow({ cantSplit: true, children: madeCells });
  });

  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA },
    columnWidths: widths,
    rows: tableRows
  });
}

const isTableLine = (l) => l.trim().startsWith("|") && l.trim().endsWith("|");
const isSepLine = (l) => /^\|[\s:\-|]+\|$/.test(l.trim());
const splitRow = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((s) => s.trim());

function renderMarkdown(md) {
  const lines = md.split(/\r?\n/);
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const t = line.trim();
    if (!t) { i++; continue; }
    if (/^#\s/.test(t) && !/^##/.test(t)) { i++; continue; }

    if (/^#{2,4}\s/.test(t)) {
      const level = t.match(/^#+/)[0].length - 1;
      out.push(heading(Math.min(level, 3), t.replace(/^#+\s*/, "")));
      i++; continue;
    }

    if (t.startsWith("```")) {
      const buf = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) { buf.push(lines[i]); i++; }
      i++;
      out.push(...codeBlock(buf));
      out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
      continue;
    }

    if (isTableLine(line)) {
      const rows = [];
      while (i < lines.length && isTableLine(lines[i])) {
        if (!isSepLine(lines[i])) rows.push(splitRow(lines[i]));
        i++;
      }
      out.push(buildTable(rows));
      out.push(new Paragraph({ spacing: { after: 140 }, children: [] }));
      continue;
    }

    if (/^[-*]\s+/.test(t)) {
      out.push(bullet(t.replace(/^[-*]\s+/, "").replace(/^\[\s?x\s?\]\s*/, "✔ ")));
      i++; continue;
    }

    if (/^>\s+/.test(t)) {
      out.push(new Paragraph({
        spacing: { after: 100, line: 300 },
        indent: { left: 420 },
        children: inlineRuns(t.replace(/^>\s+/, ""), { italics: true })
      }));
      i++; continue;
    }

    out.push(para(t));
    i++;
  }
  return out;
}

function imageParagraph(file, maxW) {
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16);
  const h = buf.readUInt32BE(20);
  let px = maxW;
  let py = Math.round(maxW * h / w);
  if (py > 400) { py = 400; px = Math.round(400 * w / h); }
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: 120, after: 60 },
    children: [new ImageRun({ type: "png", data: buf, transformation: { width: px, height: py } })]
  });
}

function caption(text) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { after: 220 },
    children: [run(text, { size: 19, color: "444444" })]
  });
}

// 截图来源：realShots 的实验优先取 evidence/屏幕截图*.png（按文件名时间排序，即取图时间顺序）；
// 其余以 submission-manifest.json 登记的 screenshots 为准，避免把未登记图片混入
function manifestImages(name, cfg) {
  const dir = cfg.base || path.join(ROOT, "submissions", name);
  const evid = path.join(dir, "evidence");
  if (cfg.realShots && fs.existsSync(evid)) {
    const real = fs.readdirSync(evid)
      .filter((f) => f.toLowerCase().endsWith(".png") && f.startsWith("屏幕截图"))
      .sort((a, b) => a.localeCompare(b, "zh"));
    if (real.length) return real.map((f) => path.join(evid, f));
  }
  const mf = path.join(dir, "submission-manifest.json");
  if (!fs.existsSync(mf)) return [];
  const data = JSON.parse(fs.readFileSync(mf, "utf8"));
  return (data.screenshots || [])
    .map((s) => s.file)
    .filter((f) => f.toLowerCase().endsWith(".png"))
    .map((f) => path.join(dir, f))
    .filter((p) => fs.existsSync(p));
}

function imageBlock(name, cfg) {
  const files = manifestImages(name, cfg);
  if (!files.length) return [];
  const label = cfg.id === "99" ? "项目号" : "实验号";
  const nodes = [heading(2, "证据截图（原生学号、" + label + "与真实结果同屏）")];
  nodes.push(para("下列截图按运行（取图）时间顺序排列，页面顶部原生显示学号 "
    + cfg.cover.studentId + "、" + label + " " + cfg.id + " 与 run_id，未做任何后期叠字；"
    + "逐张清单见本章证据索引表。"));
  files.forEach((f, idx) => {
    nodes.push(imageParagraph(f, 600));
    nodes.push(caption("图 " + cfg.id + "-" + (idx + 1) + "　" + (cfg.captions[idx] || path.basename(f))));
  });
  return nodes;
}

function buildBody(md, name, cfg) {
  const parts = md.split(/\r?\n(?=##\s)/);
  const out = [];
  if (REPO_URL) {
    out.push(new Paragraph({
      spacing: { before: 0, after: 240 },
      children: [
        new TextRun({ text: "项目仓库：", bold: true, font: FONT, size: 24 }),
        new TextRun({ text: REPO_URL, font: FONT, size: 24 })
      ]
    }));
  }
  for (const sec of parts) {
    if (/^#\s/.test(sec.trim())) continue; // 原 H1 标题丢弃
    const firstLine = sec.split(/\r?\n/)[0];
    const isSection1 = /^##\s+1\./.test(firstLine.trim());
    out.push(...renderMarkdown(sec));
    if (isSection1) out.push(...imageBlock(name, cfg));
  }
  return out;
}

async function main() {
  const arg = process.argv[2];
  const names = arg ? [arg] : Object.keys(CONF);
  for (const name of names) {
    const cfg = CONF[name];
    if (!cfg) throw new Error("unknown lab: " + name);
    const mdPath = path.join(ROOT, cfg.md);
    if (!fs.existsSync(mdPath)) throw new Error("missing markdown: " + mdPath);
    const md = fs.readFileSync(mdPath, "utf8");

    const doc = new Document({
      styles: {
        default: { document: { run: { font: FONT, size: 24 } } },
        paragraphStyles: [
          { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
            run: { size: 32, bold: true, font: { ascii: CJK_HEAD, hAnsi: CJK_HEAD, eastAsia: CJK_HEAD } },
            paragraph: { spacing: { before: 320, after: 140 }, outlineLevel: 0, keepNext: false, keepLines: false } },
          { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
            run: { size: 28, bold: true, font: { ascii: CJK_HEAD, hAnsi: CJK_HEAD, eastAsia: CJK_HEAD } },
            paragraph: { spacing: { before: 240, after: 120 }, outlineLevel: 1, keepNext: false, keepLines: false } },
          { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
            run: { size: 26, bold: true, font: { ascii: CJK_HEAD, hAnsi: CJK_HEAD, eastAsia: CJK_HEAD } },
            paragraph: { spacing: { before: 200, after: 100 }, outlineLevel: 2, keepNext: false, keepLines: false } }
        ]
      },
      numbering: {
        config: [{
          reference: "bullets",
          levels: [{
            level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
            style: { paragraph: { indent: { left: 480, hanging: 240 } } }
          }]
        }]
      },
      sections: [{
        properties: {
          page: {
            size: { width: 11906, height: 16838 },
            margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 }
          }
        },
        children: [...coverPage(cfg.cover), ...buildBody(md, name, cfg)]
      }]
    });

    const buffer = await Packer.toBuffer(doc);
    const outPath = path.join(ROOT, OUTDIR, cfg.out);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.writeFileSync(outPath, buffer);
    console.log("written: " + outPath + "  " + Math.round(buffer.length / 1024) + " KB");
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
