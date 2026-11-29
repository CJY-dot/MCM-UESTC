# Stage 04-B · LaTeX 中英文双版本论文模板交接

2026-11-29 · 分支 `stage04-b-latex-template` · 基线 `main` @ `17f0f78`（含 Q2-C 独立验收 PR #18）

本轮只做模板结构调整、双语化和编译验证，不改模型、数据、正式实验结果和已验收的 Stage 03 交付。

## 1. 修改的文件

新增：

- `paper/main_en.tex` — 英文版入口；
- `paper/preamble.tex` — 公共导言（页面、字体、标题层级、页眉、摘要页表单、结果接口）；
- `paper/commitment.tex` — 学校承诺书原文（从原 `main.tex` 原样迁移，文字未改）；
- `paper/frontmatter/summary_zh.tex`、`summary_en.tex` — 摘要页；
- `paper/sections/zh/01–09*.tex`、`paper/sections/en/01–09*.tex` — 九章正文占位；
- `paper/appendix/appendix_zh.tex`、`appendix_en.tex` — 附录 A/B；
- `paper/references.bib` — 共享文献库（当前只有说明，无条目）；
- `paper/README.md` — 模板使用说明；
- 本文件。

重写：

- `paper/main.tex` — 保留原接口，改为中文版入口，并按团队九章目录组织。

修改：

- `.gitignore` — 增加 `**/paper/main_en.pdf`，避免英文版 PDF 被误提交。

未改动：`code/`、`problem/`、`results/`、`stages/03_implementation/`、`.mathodology/config.json`。

## 2. 中英文入口

| 版本 | 入口 | 章节目录 | 语言名 |
| --- | --- | --- | --- |
| 中文（默认） | `paper/main.tex` | `paper/sections/zh/` | 目录、图、表、参考文献、附录 |
| 英文 | `paper/main_en.tex` | `paper/sections/en/` | Contents、Figure、Table、References、Appendix |

两版共用 `preamble.tex`、`commitment.tex`、`references.bib`、`results.tex`，章节层级和编号完全对应；`\paperentrue` 只在英文入口设置。

## 3. 编译方法

在项目根目录执行：

```powershell
python -B .agents/skills/mathodology-workbench/scripts/mtd.py sync
latexmk -xelatex -interaction=nonstopmode -halt-on-error paper/main.tex
latexmk -xelatex -interaction=nonstopmode -halt-on-error paper/main_en.tex
```

`results.tex` 由 Workbench 生成；新克隆必须先 `sync`，否则 `\input{results}` 不存在。目录、页码和交叉引用依赖多轮编译，latexmk 会自动处理；单跑一次 XeLaTeX 不作数。

## 4. 实验结果更新

- 保留原有 `\input{results}` 和 `\res{key}` / `\resci{key}` / `\resunit{key}` 宏，未改 Workbench 的生成逻辑。
- 重跑代码后执行 `mtd.py sync`，两版同时更新，不需要也不允许手改 `results.tex` 或 `paper/tables/`。
- 两版引用同一份结果数据，没有复制第二份。

## 5. 25 页计数范围

| 物理页 | 内容 | 计数页 |
| --- | --- | --- |
| 1 | 承诺书 | 不计数 |
| 2 | Summary Sheet | 第 1 页（不显示页码） |
| 3 | 目录 | 第 2 页 |
| 4–6 | 正文 | 第 3–5 页 |
| 7 | 参考文献 | 第 6 页 |
| 8 | 附录 | A-1（不计数） |

机制：

- 承诺书 `\pagenumbering{gobble}`；摘要页 `\pagenumbering{arabic}` 重置为 1 并 `\thispagestyle{empty}`，计入总数。
- 目录页在 `\tableofcontents` 之后显式 `\thispagestyle{schoolbody}`，显示 `Page X of Y`（ctex 的目录标题会把页面样式改成 plain，这一步不能删）。
- 页眉 `Page X of Y` 的 `Y` 是 `\pageref*{MainSolutionLastPage}`。
- 参考文献之后、`\appendix` 之前放置 `\label{MainSolutionLastPage}`；同处另放 `\label{SolutionLastPage}`，便于以后把 `.mathodology/config.json` 的 `contest` 切到 `mcm` 时直接使用其页数检查。
- 附录 `\clearpage` 后重置页码并改为 `A-\arabic{page}`，关闭 page anchor 防止重复锚点；页眉只显示 `A-1`，不再显示 `of Y`。

核对页数时以编译产物为准：`main.aux` 中 `MainSolutionLastPage` 的页码字段即计数页数，PDF 页眉的 `Page X of Y` 也可直接检查。空白模板当前计数 6 页，**不代表**填满正文后的页数。

## 6. 附录独立编号

- `\appendix` 后一级标题自动变为附录 A、B；
- 页码独立为 A-1、A-2……，与正文 `Page X of Y` 互不影响；
- 附录预置 A 核心算法与伪代码、B 关键代码片段两节，只放占位。

## 7. 已完成的编译与检查

两个版本均在本机 TeX Live 2026（XeLaTeX 3.141592653-2.6-0.999998）实际编译并逐页检查：

- 中文版 `paper/main.pdf`：8 页；承诺书 1 页；摘要独立 1 页；目录 1 页；正文 3 页；参考文献 1 页；附录 A-1。页眉、页码、字体（SimSun/SimHei，回退 Fandol）正常。
- 英文版 `paper/main_en.pdf`：8 页，结构与中文版逐页对应；Contents/Figure/Table/References/Appendix 名称正确。
- `main.aux` / `main_en.aux` 中 `MainSolutionLastPage` 页码均为 6，与 `Page 6 of 6` 一致；目录中章节页码与正文一致。
- 图表/公式/引用接口另做临时测试文档（已删除、未提交）：equation 自动编号与 `\eqref`、双图 `subfigure` 并排、booktabs 三线表、`table*` 宽表、`\cite` 生成 `[1]` 参考文献，均编译通过、交叉引用正确。
- Workbench 检查（本机 `D:\envs\ClaudeCode\python.exe`）：

```text
mtd.py check --no-sync   0 error(s), 0 warning(s), 0 note(s)
mtd.py check --compile   0 error(s), 0 warning(s), 0 note(s)
```

- 未提交 PDF、aux/log/toc 等生成物；`results.tex` 仍由 `.gitignore` 排除。

## 8. 尚存问题与限制

1. **学校 Word 原件不在本机。** `docs/校赛word模板/2027年校赛论文模板.docx` 被 `.gitignore` 排除，本机没有该文件，无法逐项复核页面尺寸、页边距、字体和行距。承诺书文字与版式按原 `main.tex`（此前从 Word 模板转录）原样保留；纸张沿用 letterpaper、页边距沿用 1in/0.75in。**需要负责人在有 Word 原件的机器上核对一次**，如校方要求 A4 或不同页边距，只需改 `preamble.tex` 的 geometry 一行。
2. **`contest` 仍为 `null`。** 这是团队原配置，本轮未改；25 页计数由模板自身机制保证，Workbench 的 MCM 页数检查暂未启用（`SolutionLastPage` 标签已预留）。
3. **空白模板页数不代表终稿。** 写作阶段必须重新编译核对 `MainSolutionLastPage`。
4. **参考文献库为空。** 未编造条目；加引用前参考文献页只有标题，`Empty thebibliography` 警告属正常。首次加条目后需重新编译。
5. **目录只有 1 页的余量有限。** 九章 33 个条目的目录已压缩到一页；不要新增一级章节，否则会溢出到两页并增加计数页数。
6. **英文版 PDF 名 `main_en.pdf` 已加入 .gitignore**，如后续改名需同步更新。
7. 承诺书签名、队号、真实姓名学号仍需在提交版 Word 中填写；模板中保持 `[Team number]` 占位。

## 9. PR

分支 `stage04-b-latex-template` 完成后提交 PR，不直接合并，等待负责人和 C 审查。
