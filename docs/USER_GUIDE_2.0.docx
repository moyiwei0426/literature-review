# ARIS-Lit 2.0 使用指南

Updated: 2026-04-05

## 这份指南适合谁

这份指南适合想直接使用当前 `2.0` 版本程序来生成范围综述的使用者。

如果你只想知道三件事：

1. 文献放哪里
2. 命令怎么跑
3. 结果去哪里看

那直接看下面这三个部分：

1. `准备文献`
2. `最常用命令`
3. `输出结果怎么看`

## 1. 2.0 版本在做什么

当前版本不是简单把 PDF 抽取成摘要，而是按 `Scoping Review` 思路运行整条链路：

1. 解析 PDF
2. charting 研究信息
3. 过滤离题文献
4. 生成 matrix 和 gaps
5. 选择 scoping-review 结构
6. 用 Shadow Workflow 写作
7. 终审并选择 `safe / polished / audited`
8. 导出 Markdown / LaTeX / DOCX

当前默认模型配置是：

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

## 2. 运行前准备

### 2.1 配置 API Key

在项目根目录 `.env` 中至少需要：

```env
MINIMAX_API_KEY=你的MiniMaxKey
```

当前默认路由文件是：

`config/llm_router.json`

如果你想检查路由是否可用，先运行：

```bash
python scripts/cli.py check-llm-router
```

看到各角色 `status = ok` 就说明可以继续。

### 2.2 准备 PDF

把你要综述的 PDF 放到一个目录下，目录里直接就是 PDF 文件，不要套很多层子目录。

例如：

```text
data/my_review_pdfs
```

要求：

1. 尽量是正常文本 PDF，不要全是扫描图像
2. 文件名尽量有基本可读性
3. 不要把 txt、url shortcut、假 PDF 放进去

## 3. 最常用命令

### 3.1 跑一版完整本地综述

这是最常用命令：

```bash
python scripts/run_local_review.py --pdf-dir data/my_review_pdfs --title "My Scoping Review" --no-compile
```

参数说明：

1. `--pdf-dir`
   你的 PDF 目录

2. `--title`
   综述标题

3. `--no-compile`
   不额外编译 LaTeX PDF，只生成 `review.md / review.tex / review.docx`

### 3.2 指定输出目录

如果你不想让系统自动生成时间戳目录，可以自己指定：

```bash
python scripts/run_local_review.py ^
  --pdf-dir data/my_review_pdfs ^
  --title "My Scoping Review" ^
  --output-dir data/generated/my_review_run ^
  --no-compile
```

### 3.3 只检查模型路由

```bash
python scripts/cli.py check-llm-router
```

### 3.4 基于已有 artifact 只跑写作

如果你已经有：

1. `matrix.json`
2. `verified_gaps.json`

可以只跑 workflow 写作：

```bash
python scripts/cli.py run-workflow-writing ^
  --matrix data/generated/some_run/matrix.json ^
  --gaps data/generated/some_run/verified_gaps.json ^
  --title "Workflow Review" ^
  --output-dir data/generated/workflow_only_run
```

## 4. 输出结果怎么看

每次成功运行后，会生成一个输出目录，例如：

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

### 4.1 最重要的三个文件

1. 成稿 Markdown
   `review.md`

2. Word 文件
   `review.docx`

3. 运行总结
   `summary.json`

### 4.2 如果你只想看最终正文

优先打开：

1. `review.docx`
2. `review.md`

### 4.3 如果你想判断这版结果稳不稳

优先看：

1. `summary.json`
2. `validation_report.json`
3. `workflow/audit_report.json`
4. `workflow/selection_report.json`

关键字段：

1. `selected_track`
2. `audit_status`
3. `validation.overall_status`
4. `warnings`

## 5. 2.0 版本会额外输出什么

相比旧版本，2.0 会多出几类重要 artifact。

### 5.1 Scoping Review 方法学 artifact

1. `protocol.json`
2. `review_decisions.json`
3. `information_sources.json`
4. `screening_metadata.json`
5. `eligibility_report.json`
6. `prisma_flow.json`
7. `prisma_scr_compliance.json`

### 5.2 Charting artifact

1. `charting_schema.json`
2. `charting_process.json`
3. `charted_studies.json`
4. `charted_studies.csv`

### 5.3 Workflow artifact

1. `workflow/global_plan.json`
2. `workflow/section_plans.json`
3. `workflow/paragraph_plans.json`
4. `workflow/revision_trace.json`
5. `workflow/audit_report.json`
6. `workflow/selection_report.json`

### 5.4 Bibliography 治理 artifact

1. `bib_quality_report.json`
2. `bib_review_queue.json`
3. `bib_autofix_report.json`
4. `bib_autofix_applied.json`

## 6. 推荐阅读顺序

如果你第一次看一版输出，建议按这个顺序看：

1. `review.docx`
2. `summary.json`
3. `workflow/audit_report.json`
4. `workflow/selection_report.json`
5. `validation_report.json`
6. `review_decisions.json`
7. `prisma_scr_compliance.json`

## 7. 怎么判断这版是否“可用”

### 7.1 可作为内部评审稿

一般满足下面几条就可以：

1. `status = success`
2. `validation.overall_status = pass`
3. `selected_track = polished` 或 `audited`

### 7.2 更适合作为最终交付稿

更理想的状态是：

1. `selected_track = audited`
2. `audit_status = accept`
3. `warnings` 很少
4. `bib_quality_report.json` 中需要人工核对的条目较少

## 8. 遇到问题先看什么

### 8.1 模型连不上

先看：

1. `.env`
2. `config/llm_router.json`
3. `python scripts/cli.py check-llm-router`

### 8.2 运行失败

先看：

1. `run.log`
2. `summary.json`
3. `charting_failure_diagnostics.json`
4. `llm_router_diagnostics.json`

### 8.3 终审没通过

先看：

1. `workflow/audit_report.json`
2. `workflow/selection_report.json`

通常会告诉你：

1. 是 section 级问题
2. 还是 citation/gap/语言问题
3. 最终为什么没有进 `audited`

### 8.4 参考文献不干净

先看：

1. `bib_quality_report.json`
2. `bib_review_queue.json`
3. `bib_autofix_report.json`
4. `bib_autofix_applied.json`

## 9. 当前默认使用建议

如果你现在要正式使用这个程序，我建议按下面流程：

1. 把 PDF 放到单独目录
2. 先跑 `check-llm-router`
3. 跑 `run_local_review.py`
4. 先看 `review.docx`
5. 再看 `summary.json` 和 `workflow/audit_report.json`
6. 如果 bibliography 风险高，再看 `bib_review_queue.json`

## 10. 当前验证通过的参考基线

当前最完整、最稳定的一次基线运行是：

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

该次结果：

1. `23` 篇 PDF 完成解析和 charting
2. eligibility 排除了 `1` 篇离题研究
3. 最终 manuscript 按 `19` 个 canonical included studies 生成
4. `selected_track = audited`
5. `audit_status = accept`

你可以直接把这次结果当作 2.0 版本的参考输出。
