# ARIS-Lit 2.0 Quick Start

Updated: 2026-04-05

## 1. 先准备什么

你只需要准备两样东西：

1. `MINIMAX_API_KEY`
2. 一批要综述的 `PDF`

## 2. 配置 Key

在项目根目录 `.env` 里写：

```env
MINIMAX_API_KEY=你的MiniMaxKey
```

## 3. 放 PDF

把 PDF 放到一个目录里，例如：

```text
data/my_review_pdfs
```

要求：

1. 目录里直接就是 PDF
2. 尽量是可复制文本的 PDF
3. 不要混入 txt、url shortcut、假 PDF

## 4. 先做连通性检查

```bash
python scripts/cli.py check-llm-router
```

如果看到各角色 `status = ok`，就可以继续。

## 5. 跑完整综述

```bash
python scripts/run_local_review.py --pdf-dir data/my_review_pdfs --title "My Scoping Review" --no-compile
```

## 6. 输出会在哪

系统会生成一个输出目录，例如：

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

你最常看的文件是：

1. `review.docx`
2. `review.md`
3. `summary.json`
4. `workflow/audit_report.json`

## 7. 怎么判断这版能不能用

优先看 `summary.json` 里的：

1. `status = success`
2. `selected_track = audited` 或 `polished`
3. `audit_status = accept`
4. `validation.overall_status = pass`

## 8. 当前推荐阅读顺序

1. 先看 `review.docx`
2. 再看 `summary.json`
3. 再看 `workflow/audit_report.json`
4. 如果参考文献有问题，再看 `bib_review_queue.json`

## 9. 当前验证通过的参考基线

参考这次已跑通的完整结果：

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

结果摘要：

1. `23` 篇 PDF 完成解析和 charting
2. eligibility 排除 `1` 篇离题文献
3. 最终按 `19` 个 canonical included studies 生成综述
4. `selected_track = audited`
5. `audit_status = accept`

## 10. 进一步看完整说明

完整说明文档：

1. `docs/USER_GUIDE_2.0.md`
2. `docs/USER_GUIDE_2.0.docx`
3. `docs/ARCHITECTURE_2.0.md`
