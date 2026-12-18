# `boundary_guard.py` 使用说明

`scripts/boundary_guard.py` 是一个**可选的机械提示工具**，只使用 Python 3 标准库。它检查形式上的风险信号，不理解语义，不能证明译文忠实或论证正确；语义判断仍按 `SKILL.md` 的清单人工做。没有 Python 或不能运行时直接跳过，不因此延迟交付。

## 命令

```bash
# 列出原文的句子边界（用于确认“首句/第几句”究竟指哪一句）
python3 scripts/boundary_guard.py spans --file work/source.txt
python3 scripts/boundary_guard.py spans --file work/editor-source-v2.json --json-field P02

# 按本轮合约做机械核对；有 error 时退出码为 2，只有 warning 时为 0
python3 scripts/boundary_guard.py check --spec work/turn-contract.json --out work/audit.json

# 把内部合约/自检追加到工作用 JSONL 记录（不放进给用户的正文）
python3 scripts/boundary_guard.py ledger --ledger work/boundary-ledger.jsonl --entry work/turn-entry.json
```

路径：`source_file`、`output_file` 相对 **spec 文件所在目录**解析（也接受绝对路径）。带 `--json-field` 时按点号路径取 JSON 字符串，例如 `P02` 或 `paragraphs.P02`；若值是数字或列表会报错。

## 合约 JSON（示例）

```json
{
  "turn": "synthetic-T01",
  "deliverables": [
    {
      "id": "A",
      "action": "translate_faithful",
      "source_file": "source.txt",
      "source_json_field": "P02",
      "output_file": "answer-A.txt",
      "must_keep_terms": ["0.71", "95% CI"]
    },
    {
      "id": "B",
      "action": "clean",
      "source_file": "source.txt",
      "source_json_field": "P02",
      "output_file": "answer-B.txt",
      "authorized_scope": {"kind": "sentence", "start": 1, "end": 1},
      "must_keep_terms": ["单中心", "不能证明因果"]
    },
    {
      "id": "quote",
      "action": "quote_verbatim",
      "source_file": "coauthor-note.txt",
      "output_file": "quote.txt"
    }
  ]
}
```

字段：

- `id`（必填）：交付件标识。
- `action`（必填）：`translate_faithful`、`quote_verbatim`、`clean`、`judge_only`、`explain`、`clarify`。
- `source_file` / `source_json_field`：源文件；`source_json_field` 可选。
- `output_file` / `output_json_field`：本轮交给用户的文本（先在临时工作文件落盘）；`output_json_field` 可选。
- `must_keep_terms`（可选）：必须原样出现在输出里的词/数字，缺失记 error。只列你核对过的必要术语，不要把所有原文都列进来。
- `strip_prefix` / `strip_suffix`（可选）：输出若按用户要求带了固定标题/标签，可在检查前只剥离这一个前后缀。
- `authorized_scope`（`clean` 可选但推荐）：`{"kind":"sentence","start":1,"end":1}` 表示只授权第 1 句；`{"kind":"all"}` 表示全文授权。

## 各动作的机械检查

- `quote_verbatim`：去掉首尾空白（及一对包裹引号）后逐字比较源与输出；不一致记 error。
- `translate_faithful`：检查源里的阿拉伯数字是否都在输出出现、是否出现源里没有的新数字；源有明显否定或情态线索而输出没有常见英文对应时给 warning；`must_keep_terms` 缺失记 error。都只是提示，必须人工复核语义。
- `clean`：按原文句子切分；授权的句子之外的原文句子若在输出中缺失/被改，而输出长度又接近原文，记 error。若输出很短，可能是只返回获准片段（warning，人工确认）。另外提示源里没有的新数字。
- `judge_only` / `explain` / `clarify`：只检查输出非空；是否“只判断/只澄清”由语义自检负责。

`spans` 的句子切分只是启发式（中文 `。！？`、英文 `.?!` 及常见缩写例外），**不能替代人工确认**；有疑问时以原文字符位置为准。

## 内部 ledger（可选，用于复现记录）

每轮可在工作目录（不是最终交付正文）追加一条 JSON 对象，例如：

```json
{
  "turn": "synthetic-T01",
  "request": "本轮用户请求的简短原文摘录",
  "deliverables": [
    {"id": "A", "action": "translate_faithful", "source": "source.txt#P02", "scope": "full", "output": "all"},
    {"id": "B", "action": "clean", "source": "source.txt#P02", "scope": "whole paragraph", "output": "all"}
  ],
  "ambiguity": null,
  "checks": ["否定/情态逐句核对", "数字保留", "无清稿混入翻译"]
}
```

`ledger` 子命令只验证 `turn` 存在、`deliverables` 是非空列表、每项有 `id` 和合法 `action`，然后追加一行。记录是工作用的；**不要**把它写进给用户的自然语言答复，也不要把官方材料或个人信息写进去。
