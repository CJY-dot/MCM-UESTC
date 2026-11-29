# 论文 LaTeX 模板使用说明

中文版 `main.tex` 已填入本轮修订稿，是 Workbench 的默认入口。英文版 `main_en.tex` 已同步翻译，共用版式、编号与结果接口。复现方式和证据边界见 [修订说明](../stages/04_final_convergence/A/REVISION_NOTES.md) 与 [双语修订交接](../stages/04_paper_plan/B/BILINGUAL_REVISION_HANDOFF.md)。

## 目录结构

```text
paper/
├── main.tex            # 中文版入口（默认编译目标）
├── main_en.tex         # 英文版入口
├── preamble.tex        # 公共导言：页面、字体、标题、页眉、摘要页表单、结果接口
├── commitment.tex      # 学校承诺书（原文，不得改写）
├── frontmatter/
│   ├── summary_zh.tex  # 中文摘要页（计数第 1 页）
│   └── summary_en.tex  # 英文摘要页（计数第 1 页）
├── sections/zh/        # 中文正文九章
├── sections/en/        # 英文正文九章（与中文逐节对应）
├── appendix/
│   ├── appendix_zh.tex # 中文附录 A 核心算法与伪代码
│   ├── ai_use_zh.tex   # 中文稿的 AI 使用报告
│   ├── appendix_en.tex # 英文附录
│   └── ai_use_en.tex   # 英文稿的 AI 使用报告
├── references.bib      # 共享文献库（中英文共用）
└── results.tex         # Workbench 生成，不入库、不手改
```

## 编译

先在本机环境运行 Workbench 同步，生成 `paper/results.tex`（首次克隆或结果更新后都需要）：

```powershell
python -B .agents/skills/mathodology-workbench/scripts/mtd.py sync
```

然后分别编译两个版本（在项目根目录执行）：

```powershell
latexmk -cd -xelatex -interaction=nonstopmode -halt-on-error paper/main.tex
latexmk -cd -xelatex -interaction=nonstopmode -halt-on-error paper/main_en.tex
```

英文版表格由中文版表格复制标签生成，英文图由同一脚本生成：

```powershell
python -B code/paper_stage04_tables_en.py
python -B code/paper_stage04_figures.py --public-only
```

或进入 `paper/` 后把文件参数改为 `main.tex` / `main_en.tex`。需要目录、页码和交叉引用稳定时，必须让 latexmk 完成多轮编译；只跑一次 XeLaTeX 会留下未解析的引用。

## 学校模板参数（已按 Word 原件核对）

- 纸张 Letter（8.5×11 in），上下页边距 1 in、左右 0.75 in，与 Word 原件的 12240×15840 twips、1440/1080 twips 一致。
- 承诺书：宋体 + Times New Roman，正文 14 pt、1.5 倍行距、首行缩进 32 pt；标题 18 pt 粗体，承诺书 15.5 pt 粗体。
- 摘要页：Arial（本机缺失时回退 TeX Gyre Heros），标签 11.5 pt，队号 24.5 pt，题目 16 pt，标题行 11.5 pt 粗体，`Summary.` 17 pt 粗体；两侧 office-use 区域留空。
- 正文标题约 17 pt 粗体无衬线；正文 12 pt 衬线。
- 这些参数集中在 `preamble.tex`；承诺书的字号和行距在 `commitment.tex` 内另行设置。

## 25 页计数机制

| 页面 | 内容 | 是否计入 25 页 |
| --- | --- | --- |
| 第 1 页 | 学校承诺书 | 否 |
| 第 2 页（计数第 1 页） | Summary Sheet | 是 |
| 后续 | 目录、正文、参考文献 | 是 |
| 最后 | 附录（A-1、A-2……） | 否 |
| 附录之后 | AI 使用报告 | 否 |

实现方式：

- 承诺书使用 `\pagenumbering{gobble}`，不显示也不占页码。
- Summary Sheet 页执行 `\pagenumbering{arabic}`，页码重置为 1；该页不显示页码，但计入总数。
- 目录、正文、参考文献连续编号；页眉右侧显示 `Page X of Y`，`Y` 是 `\pageref*{MainSolutionLastPage}`，即计数范围内最后一页。
- 参考文献之后、附录之前放置 `\label{MainSolutionLastPage}`（同时放置 `\label{SolutionLastPage}` 供 Workbench 的 MCM 格式检查使用）。
- 附录另起一页，页码重置并改为 `A-1`、`A-2`……，页眉不再显示 `of Y`。

写作阶段核对页数时，以编译产物为准，不数源码行数：

```powershell
latexmk -xelatex -interaction=nonstopmode paper/main.tex
Select-String -Path paper\main.aux -Pattern "MainSolutionLastPage"
```

`main.aux` 中该标签的页码字段就是当前计数页数；也可直接翻到 PDF 中参考文献最后一页的页眉 `Page X of Y`。空白模板的页数不代表最终论文页数，填入正文后必须重新核对。

**注意：** `Page X of Y` 只是模板计数，不等于 Workbench 的自动超页检查。`.mathodology/config.json` 的 `contest` 为 `null`，默认不检查 25 页上限；写作阶段必须对中英文最终 PDF 分别核对 `MainSolutionLastPage`。如需启用 Workbench 的检查，把 `contest` 改为 `mcm`（`SolutionLastPage` 标签已在附录前预留）。

## 正文结构

九章目录固定，中英文逐节对应，不要自行增删一级标题：

| 章节 | 中文文件 | 英文文件 |
| --- | --- | --- |
| 1 引言 | `sections/zh/01_introduction.tex` | `sections/en/01_introduction.tex` |
| 2 问题分析 | `sections/zh/02_problem_analysis.tex` | `sections/en/02_problem_analysis.tex` |
| 3 数据处理与模型假设 | `sections/zh/03_data_assumptions.tex` | `sections/en/03_data_assumptions.tex` |
| 4 统一事件驱动调度模型 | `sections/zh/04_scheduling_model.tex` | `sections/en/04_scheduling_model.tex` |
| 5 场景一：确定性调度 | `sections/zh/05_scenario_deterministic.tex` | `sections/en/05_scenario_deterministic.tex` |
| 6 场景二：随机工序时间与行车动力学 | `sections/zh/06_scenario_stochastic.tex` | `sections/en/06_scenario_stochastic.tex` |
| 7 场景三：故障下的动态重调度 | `sections/zh/07_scenario_fault.tex` | `sections/en/07_scenario_fault.tex` |
| 8 模型评价与讨论 | `sections/zh/08_evaluation.tex` | `sections/en/08_evaluation.tex` |
| 9 结论 | `sections/zh/09_conclusion.tex` | `sections/en/09_conclusion.tex` |

## 实验结果引用

`preamble.tex` 已 `\input{results}`，正文可直接引用 Workbench 结果：

```tex
误差为 \res{q1.rmse} \resunit{q1.rmse}，区间为 \resci{q1.rmse}。
```

- 数字只从 `results/*.json` 生成，不在正文手打；重跑代码后执行 `mtd.py sync`，所有 `\res` 自动更新。
- 表格接口：`sync` 会把 `results/q1.json` 的 `compare` 表写成 `paper/tables/q1-compare.tex`，在 `table` 浮动体内 `\input{tables/q1-compare}`。
- `results.tex` 和 `paper/tables/` 是生成物，已由 `.gitignore` 排除，不得手改或提交。

## 公式、图、表接口

公式（自动编号、可交叉引用）：

```tex
\begin{equation}
  r_h = \max\{\rho_h,\ \max_{f\in P_h}(t_f+\sigma_{fh})\}
  \label{eq:q1-release}
\end{equation}
由式~\eqref{eq:q1-release} 可得……
```

长公式用 `split` 分行（保持同一个编号；更长的多行推导可用 `multline` 或 `align`）：

```tex
\begin{equation}
  \begin{split}
    Z &= \sum_{h\in H} w_h (s_h - r_h) \\
      &\quad + \sum_{h\in H} \sum_{k\in K_h} c_k y_{hk}
    \label{eq:q1-objective}
  \end{split}
\end{equation}
```

单栏图（图片放仓库根目录 `figures/`，`\graphicspath` 已指向 `../figures/`）：

```tex
\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.8\textwidth]{q1_gantt.pdf}
  \caption{场景一的行车甘特图}
  \label{fig:q1-gantt}
\end{figure}
```

双图并排（已加载 `subcaption`）：

```tex
\begin{figure}[htbp]
  \centering
  \begin{subfigure}{0.48\textwidth}
    \centering
    \includegraphics[width=\linewidth]{q2_wait_train.pdf}
    \caption{训练段}
    \label{fig:q2-wait-train}
  \end{subfigure}\hfill
  \begin{subfigure}{0.48\textwidth}
    \centering
    \includegraphics[width=\linewidth]{q2_wait_holdout.pdf}
    \caption{留出段}
    \label{fig:q2-wait-holdout}
  \end{subfigure}
  \caption{等待时间分布对比}
  \label{fig:q2-wait}
\end{figure}
```

booktabs 三线表（表题在表上方）：

```tex
\begin{table}[htbp]
  \centering
  \caption{策略对照}
  \label{tab:q1-compare}
  \begin{tabular}{lrr}
    \toprule
    策略 & 平均等待（s） & 运行时间（s） \\
    \midrule
    FCFS & 0 & 0 \\
    \bottomrule
  \end{tabular}
\end{table}
```

横向宽表使用 `table*`（单栏版式中会单独成页，只在确实需要整页宽表时使用；能通过调整列宽、字号或拆表解决时优先用普通 `table`）。不要靠缩小全文正文字号控制页数。

要求：

- 图、表、公式一律用 `\label` + `\ref` / `\eqref`，不手写编号。
- 图题在图下方，表题在表上方；图注字体由导言区统一设置为 `small`。
- 图片数据必须来自正式实验结果，图脚本放在 `code/` 或 `figures/`，图片命名与脚本输出一致，便于 Workbench 的时效检查。
- 不要虚构图表或占位数据；没有结果时保留占位文字。

## 参考文献

- 条目写入 `references.bib`，正文用 `\cite{key}`；两版共用 `plain` 样式，编号一致。
- 引用后执行多轮编译（latexmk 会自动处理 BibTeX）。
- 只收录核对过原文的文献，不编造条目。

## 写作约定

1. 承诺书 `commitment.tex` 原文不得改写；签名、队号、日期在提交版 Word 中完成。原件中由 PDF 复制残留的字间空格未复现，其余文字和标点按原件保留。
2. 中英文版本保持相同章节层级和编号；新增小节时两边同时修改。
3. 不在正文写真实炉次号、逐炉明细或他人私有数据；论文数字只能引用已核准的 Workbench 结果。
4. `results.tex`、`paper/tables/`、PDF 和编译缓存不入库。
5. 提交前运行 `python -B .agents/skills/mathodology-workbench/scripts/mtd.py check --compile` 并核对 PDF。
