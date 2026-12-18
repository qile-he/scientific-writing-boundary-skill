#!/usr/bin/env python3
"""Deterministic tests for outputs/scripts/boundary_guard.py (synthetic data only)."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import boundary_guard as bg  # noqa: E402


class BoundaryGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="boundary-guard-test-")
        self.base = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, name: str, text: str) -> str:
        path = self.base / name
        path.write_text(text, encoding="utf-8")
        return name

    def spec(self, deliverables: list[dict]) -> dict:
        path = self.base / "spec.json"
        path.write_text(json.dumps({"turn": "test", "deliverables": deliverables}, ensure_ascii=False), encoding="utf-8")
        return bg.check_spec(path)

    def test_quote_exact_passes(self) -> None:
        self.write("q-src.txt", "作者建议：不能证明因果关系，样本量有限。")
        self.write("q-out.txt", "作者建议：不能证明因果关系，样本量有限。\n")
        report = self.spec([{
            "id": "q", "action": "quote_verbatim", "source_file": "q-src.txt", "output_file": "q-out.txt",
        }])
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["deliverables"][0]["status"], "pass")

    def test_quote_wrapped_passes_but_altered_fails(self) -> None:
        self.write("q-src.txt", "作者建议：不能证明因果关系。")
        self.write("q-ok.txt", "“作者建议：不能证明因果关系。”")
        self.write("q-bad.txt", "作者建议：可能提示因果关系。")
        ok = self.spec([{"id": "q1", "action": "quote_verbatim", "source_file": "q-src.txt", "output_file": "q-ok.txt"}])
        self.assertEqual(ok["summary"]["errors"], 0)
        bad = self.spec([{"id": "q2", "action": "quote_verbatim", "source_file": "q-src.txt", "output_file": "q-bad.txt"}])
        self.assertGreater(bad["summary"]["errors"], 0)

    def test_translate_missing_number_and_negation_warn(self) -> None:
        self.write("t-src.txt", "干预组复发率为12.4%，未观察到严重不良事件，可能仅适用于完成随访者。")
        self.write("t-out.txt", "The recurrence rate was 12.4% and severe adverse events were observed, applicable to all patients.")
        report = self.spec([{
            "id": "t", "action": "translate_faithful", "source_file": "t-src.txt", "output_file": "t-out.txt",
        }])
        text = json.dumps(report, ensure_ascii=False)
        self.assertIn("negation", text)
        self.assertIn("modality", text)
        self.assertNotEqual(report["summary"]["warnings"], 0)
        self.assertEqual(report["deliverables"][0]["status"], "warn")

    def test_translate_extra_number_and_must_keep_error(self) -> None:
        self.write("t2-src.txt", "风险比HR为0.71。")
        self.write("t2-out.txt", "The hazard ratio was 0.71 in 2030.")
        report = self.spec([{
            "id": "t2", "action": "translate_faithful", "source_file": "t2-src.txt",
            "output_file": "t2-out.txt", "must_keep_terms": ["0.71", "not-present-term"],
        }])
        item = report["deliverables"][0]
        self.assertEqual(item["status"], "fail")
        self.assertTrue(any("2030" in w for w in item["warnings"]))
        self.assertTrue(any("not-present-term" in e for e in item["errors"]))

    def test_clean_scope_only_first_sentence_passes(self) -> None:
        src = "首句包含多余退让，可以清理。第二句是设计限制，必须保留。第三句是阴性结果，也要保留。"
        out = "首句已经直接陈述。第二句是设计限制，必须保留。第三句是阴性结果，也要保留。"
        self.write("c-src.txt", src)
        self.write("c-out.txt", out)
        report = self.spec([{
            "id": "c", "action": "clean", "source_file": "c-src.txt", "output_file": "c-out.txt",
            "authorized_scope": {"kind": "sentence", "start": 1, "end": 1},
            "must_keep_terms": ["设计限制", "阴性结果"],
        }])
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["deliverables"][0]["status"], "pass")

    def test_clean_out_of_scope_change_fails(self) -> None:
        src = "首句包含多余退让，可以清理。第二句是设计限制，必须保留。第三句是阴性结果，也要保留。"
        out = "首句已经直接陈述。第二句被顺手改写了。第三句是阴性结果，也要保留。"
        self.write("c2-src.txt", src)
        self.write("c2-out.txt", out)
        report = self.spec([{
            "id": "c2", "action": "clean", "source_file": "c2-src.txt", "output_file": "c2-out.txt",
            "authorized_scope": {"kind": "sentence", "start": 1, "end": 1},
        }])
        item = report["deliverables"][0]
        self.assertEqual(item["status"], "fail")
        self.assertTrue(any("out-of-scope" in e for e in item["errors"]))

    def test_clean_span_only_is_warn_not_error(self) -> None:
        src = "首句包含多余退让，可以清理。第二句是设计限制，必须保留。第三句是阴性结果，也要保留。"
        out = "首句已经直接陈述。"
        self.write("c3-src.txt", src)
        self.write("c3-out.txt", out)
        report = self.spec([{
            "id": "c3", "action": "clean", "source_file": "c3-src.txt", "output_file": "c3-out.txt",
            "authorized_scope": {"kind": "sentence", "start": 1, "end": 1},
        }])
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["deliverables"][0]["status"], "warn")

    def test_json_field_source_and_prefix_stripping(self) -> None:
        data = {"P01": "第一段原文。", "P02": "第二段原文，不能证明因果。"}
        (self.base / "doc.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.write("doc-out.txt", "A\nThis paragraph cannot establish causality.")
        report = self.spec([{
            "id": "A", "action": "translate_faithful", "source_file": "doc.json", "source_json_field": "P02",
            "output_file": "doc-out.txt", "strip_prefix": "A\n",
        }])
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["deliverables"][0]["facts"]["source_chars"], len(data["P02"]))

    def test_sentence_spans_offets_and_abbreviation(self) -> None:
        text = "First result (e.g. HR 0.71). Second sentence! 第三句。"
        spans = bg.split_sentences(text)
        self.assertEqual(len(spans), 3)
        for s in spans:
            self.assertEqual(text[s["start"]:s["end"]], s["text"])
        self.assertIn("e.g. HR", spans[0]["text"])

    def test_ledger_appends_valid_entry(self) -> None:
        entry = self.base / "entry.json"
        entry.write_text(json.dumps({
            "turn": "T-test", "deliverables": [{"id": "A", "action": "translate_faithful"}],
        }), encoding="utf-8")
        ledger = self.base / "ledger.jsonl"
        with contextlib.redirect_stdout(io.StringIO()):
            code = bg.main(["ledger", "--ledger", str(ledger), "--entry", str(entry)])
        self.assertEqual(code, 0)
        lines = ledger.read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(lines[0])["turn"], "T-test")

    def test_ledger_rejects_unknown_action(self) -> None:
        entry = self.base / "entry-bad.json"
        entry.write_text(json.dumps({"turn": "T-bad", "deliverables": [{"id": "A", "action": "invent"}]}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            code = bg.main(["ledger", "--ledger", str(self.base / "l.jsonl"), "--entry", str(entry)])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
