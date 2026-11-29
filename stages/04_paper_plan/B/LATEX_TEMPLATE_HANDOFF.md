# Stage 04-B · LaTeX 中英文双版本论文模板交接

2026-11-29 · 分支 `stage04-b-latex-template` · 基线 `main` @ `17f0f78`（含 Q2-C 独立验收 PR #18）；提交前已合并 `origin/main` @ `17fa1b9`（PR #17、#19）

本轮只做模板结构调整、双语化和编译验证，不改模型、数据、正式实验结果和已验收的 Stage 03 交付。本版已按成员 B 提供的学校 Word 原件 `2027年校赛论文模板.docx` 逐项核对承诺书、摘要页和页面参数。

## 1. 修改的文件

新增：

- `paper/main_en.tex` — 英文版入口；
- `paper/preamble.tex` — 公共导言（页面、字体、标题层级、页眉、摘要页表单、结果接口）；
- `paper/commitment.tex` — 学校承诺书（按 Word 原件重排，文字与原件一致）；
- `paper/frontmatter/summary_zh.tex`、`summary_en.tex` — 摘要页；
- `paper/sections/zh/01–09*.tex`、`paper/sections/en/01–09*.tex` — 九章正文占位；
- `paper/appendix/appendix_zh.tex`、`appendix_en.tex` — 附录 A/B；
- `paper/references.bib` — 共享文献库（当前只有说明，无条目）；
- `paper/README.md` — 模板使用说明；
- 本文件。

重写：

- `paper/main.tex` — 保留原接口，改为中文版入口，并按团队九章目录组织。

修改：

- `.gitignore` — 增加 `**/paper/main_en.pdf`。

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

`results.tex` 由 Workbench 生成；新克隆必须先 `sync`。目录、页码和交叉引用依赖多轮编译，latexmk 会自动处理。

## 4. 实验结果更新

- 保留原有 `\input{results}` 和 `\res{key}` / `\resci{key}` / `\resunit{key}` 宏，未改 Workbench 的生成逻辑。
- 重跑代码后执行 `mtd.py sync`，两版同时更新；不得手改 `results.tex` 或 `paper/tables/`。
- 两版引用同一份结果数据，没有复制第二份。

## 5. 25 页计数范围

| 物理页 | 内容 | 中文版计数 | 英文版计数 |
| --- | --- | --- | --- |
| 1 | 承诺书 | 不计数 | 不计数 |
| 2 | Summary Sheet | 第 1 页（不显示页码） | 第 1 页（不显示页码） |
| 3 | 目录 | 第 2 页 | 第 2 页 |
| 4–6 / 4–7 | 正文 | 第 3–5 页 | 第 3–6 页 |
| 7 / 8 | 参考文献 | 第 6 页 | 第 7 页 |
| 8 / 9 | 附录 | A-1（不计数） | A-1（不计数） |

英文版第 6 章标题较长（Arial 17 pt），在空白模板中折行，正文比中文版多一页；两版计数机制相同。

机制：

- 承诺书 `\pagenumbering{gobble}`；摘要页 `\pagenumbering{arabic}` 重置为 1 并 `\thispagestyle{empty}`，计入总数。
- 目录页在 `\tableofcontents` 之后显式 `\thispagestyle{schoolbody}`（目录标题会把页面样式改成 plain，这一步不能删）。
- 页眉 `Page X of Y` 的 `Y` 是 `\pageref*{MainSolutionLastPage}`。
- 参考文献之后、`\appendix` 之前放置 `\label{MainSolutionLastPage}`；同处另放 `\label{SolutionLastPage}`，便于以后把 `contest` 切到 `mcm` 时使用 Workbench 的页数检查。
- 附录 `\clearpage` 后重置页码并改为 `A-\arabic{page}`，关闭 page anchor 防止重复锚点。

核对页数时以编译产物为准：`main.aux` 中 `MainSolutionLastPage` 的页码字段即计数页数，PDF 页眉的 `Page X of Y` 也可直接检查。空白模板当前计数：中文 6 页、英文 7 页，**不代表**填满正文后的页数。

## 6. 附录独立编号

- `\appendix` 后一级标题自动变为附录 A、B；
- 页码独立为 A-1、A-2……，与正文 `Page X of Y` 互不影响；
- 附录预置 A 核心算法与伪代码、B 关键代码片段两节，只放占位。

## 7. 与学校 Word 原件的核对

用 Word 将 `2027年校赛论文模板.docx` 导出为 PDF，与两版 LaTeX 的第 1、2 页逐项比对；同时读取 `word/document.xml`、`word/styles.xml` 的版面参数。

| 项目 | Word 原件 | LaTeX 模板 | 结果 |
| --- | --- | --- | --- |
| 纸张 | 12240×15840 twips（Letter 8.5×11 in） | `letterpaper` | 一致 |
| 页边距 | 上下 1440 twips（1 in），左右 1080 twips（0.75 in） | 1 in / 0.75 in | 一致 |
| 承诺书字体 | 中文宋体，西文 Times New Roman；正文 14 pt，标题 18 pt 粗体，承诺书 15.5 pt 粗体，1.5 倍行距 | 宋体 + Times New Roman（缺失时 TeX Gyre Termes），14/18/15.5 pt，24 pt 行距 | 一致（粗体用宋体合成加粗） |
| 承诺书缩进 | 首行 638 twips（约 32 pt） | `\parindent=32pt` | 一致 |
| 队员/指导教师/日期行 | 2.0 倍行距（line=480） | 32 pt 行距 | 一致 |
| 摘要页字体 | Arial（Normal 样式） | `\sffamily` → Arial（缺失时 TeX Gyre Heros） | 一致 |
| 摘要页字号 | 标签 11.5 pt，队号 24.5 pt，题目 16 pt，标题行 11.5 pt 粗体，Summary 17 pt 粗体 | 同左 | 一致 |
| 正文标题 | Arial 17 pt 粗体 | `\Large\bfseries\sffamily`（Arial，约 17.3 pt） | 一致 |
| 页眉 | Team # 队号 + Page X of Y | 同左 | 对应 |

承诺书文字按原件逐句核对，保留了原件中的英文句点 `.`（第一句）和半角括号 `(包括网上查到的资料)`；原件中由早期 PDF 复制残留的字间空格（如「电子 邮 件」「在正 文」「如有违 反」）没有在 LaTeX 中复现，其余文字未改。这一点写在 `commitment.tex` 文件头注释里。

Word 原件没有正文文字（只有九节旧标题），因此正文正文字体无法从原件核对；模板按任务要求使用 12 pt 衬线英文正文，中文正文使用宋体。

## 8. 已完成的编译与检查

两个版本均在本机 TeX Live 2026（XeLaTeX 3.141592653-2.6-0.999998）实际编译并逐页检查：

- 中文版 `paper/main.pdf`：8 页；承诺书 1 页；摘要独立 1 页；目录 1 页；正文 3 页；参考文献 1 页；附录 A-1。页眉、页码、字体正常。
- 英文版 `paper/main_en.pdf`：9 页；承诺书 1 页；摘要独立 1 页；目录 1 页；正文 4 页；参考文献 1 页；附录 A-1；Contents/Figure/Table/References/Appendix 名称正确。
- `main.aux` 中 `MainSolutionLastPage` 为第 6 页（`Page 6 of 6`）；`main_en.aux` 中为第 7 页（`Page 7 of 7`）。
- 图表/公式/引用接口另做临时测试文档（已删除、未提交）：equation 自动编号与 `\eqref`、双图 `subfigure` 并排、booktabs 三线表、`table*` 宽表、`\cite` 生成 `[1]` 参考文献，均编译通过、交叉引用正确。
- Workbench 检查（本机 `D:\envs\ClaudeCode\python.exe`）：

```text
mtd.py check --no-sync   0 error(s), 0 warning(s), 0 note(s)
mtd.py check --compile   0 error(s), 0 warning(s), 0 note(s)
```

- 未提交 PDF、aux/log/toc 等生成物；`results.tex` 仍由 `.gitignore` 排除。
- 上述 Workbench 检查在 `contest=null` 下运行，**不包含**自动 25 页超限检查；超页仍需按第 9 节第 2 条人工核对。

## 9. 尚存问题

1. 英文正文使用 Times New Roman（本机有则用，无则回退 TeX Gyre Termes），中文正文宋体；Word 原件的 Normal 样式是 Arial 10.5 pt，但原件没有正文样本，正文以任务要求的「至少 12 pt、英文衬线」为准。
2. **25 页自动超页检查尚未启用。** `.mathodology/config.json` 的 `contest` 仍为 `null`；模板只实现计数和 `Page X of Y` 显示，不等于 Workbench 的页数超限检查。`SolutionLastPage` 标签已放在附录前；如团队决定启用，把 `contest` 改为 `mcm` 后 `mtd.py check` 就会读取该标签。启用前，写作阶段必须对中英文最终 PDF 分别核对 `MainSolutionLastPage`（两版分别检查）。
3. 空白模板页数不代表终稿，写作阶段必须重新核对 `MainSolutionLastPage`。
4. 参考文献库为空（未编造条目）；加引用前参考文献页只有标题，`Empty thebibliography` 警告属正常。
5. 目录一页的余量有限；不要新增一级章节，否则会溢出到两页并增加计数页数。
6. 承诺书签名、队号、真实姓名学号仍需在提交版 Word 中填写；模板中保持 `[Team number]` 占位。
7. 队员姓名行按下划线留空；Word 原件中的示例姓名（张三等）未保留。

## 10. 提交状态

分支已推送；PR 已创建为 #21（#20 因分支 force push 后无法重开，保持关闭）。PR #21 通过审查后合并；不在模板分支内直接向 `main` 提交。
