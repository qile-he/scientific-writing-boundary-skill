#!/usr/bin/env python3
"""boundary_guard.py - optional mechanical guard for the weekly-skill.

It checks *mechanical* boundary signals only (exact quotation, numbers, terms,
out-of-scope sentence changes). It does not understand meaning and cannot
certify that a translation is faithful or that a cleanup is justified.
Python 3.9+ standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

VERSION = "1.0.0"
ACTIONS = {"translate_faithful", "quote_verbatim", "clean", "judge_only", "explain", "clarify"}

_FULLWIDTH = str.maketrans("０１２３４５６７８９％．", "0123456789%.")
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*(?:\s*[%％])?")
_EN_NEG_RE = re.compile(
    r"\b(?:not|no|never|none|neither|nor|without|cannot|can't|couldn't|unable|"
    r"fail(?:s|ed)?|lack(?:s|ed|ing)?|absence|absent|negative|only|except|excluding)\b",
    re.IGNORECASE,
)
_EN_MODAL_RE = re.compile(
    r"\b(?:may|might|could|possibly|potential(?:ly)?|likely|suggest(?:s|ed)?|"
    r"indicat(?:e|es|ed)|associat(?:e|ed|ion)|correlat(?:e|ed|ion)|uncertain|"
    r"unclear|estimat(?:e|es|ed)|tend(?:s|ed)?|appear(?:s|ed)?|seem(?:s|ed)?)\b",
    re.IGNORECASE,
)
_ZH_NEG = ["不能", "不可", "未能", "未观察", "未见", "未发现", "没有", "未", "无", "无法", "并非", "而非", "缺乏", "尚无", "排除", "不", "没"]
_ZH_MODAL = ["可能", "也许", "或许", "提示", "相关", "关联", "不确定", "尚不清楚", "估计", "潜在", "倾向"]
_CLOSERS = "”’\"'）)]】》」』"
_ABBREV = {
    "e.g", "i.e", "al", "vs", "fig", "figs", "eq", "eqs", "ref", "refs", "no", "nos",
    "dr", "mr", "mrs", "ms", "prof", "approx", "ca", "cf", "sec", "ch", "pp", "p",
}


def _resolve(base: Path, value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (base / p)


def _read_text(path: Path, json_field: str | None = None) -> str:
    if json_field:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        cur = data
        for part in str(json_field).split("."):
            if isinstance(cur, dict):
                cur = cur[part]
            elif isinstance(cur, list):
                cur = cur[int(part)]
            else:
                raise ValueError(f"cannot follow json field {json_field!r} at {part!r}")
        if not isinstance(cur, str):
            raise ValueError(f"json field {json_field!r} is not a string")
        return cur
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return text
        if isinstance(data, dict):
            if isinstance(data.get("text"), str) and len(data) == 1:
                return data["text"]
            raise ValueError("JSON source needs --json-field / source_json_field (or a single 'text' key)")
    return text


def _numeric_tokens(text: str) -> Counter:
    normalized = text.translate(_FULLWIDTH)
    tokens = []
    for match in _NUM_RE.finditer(normalized):
        token = match.group(0).replace(" ", "").replace("％", "%")
        token = token.rstrip(",").rstrip(".")
        tokens.append(token)
    return Counter(tokens)


def _first_diff(a: str, b: str) -> int:
    limit = min(len(a), len(b))
    for i in range(limit):
        if a[i] != b[i]:
            return i
    return limit


def _unwrap_once(text: str) -> str:
    pairs = [("“", "”"), ('"', '"'), ("「", "」"), ("『", "』"), ("'", "'")]
    for left, right in pairs:
        if len(text) >= 2 and text.startswith(left) and text.endswith(right):
            return text[len(left):len(text) - len(right)].strip()
    return text


def _prepare_output(text: str, deliverable: dict) -> str:
    prefix = deliverable.get("strip_prefix")
    suffix = deliverable.get("strip_suffix")
    if prefix and text.startswith(prefix):
        text = text[len(prefix):]
    if suffix and text.endswith(suffix):
        text = text[: len(text) - len(suffix)]
    return text.strip()


def split_sentences(text: str) -> list[dict]:
    """Return 1-based sentence spans. Heuristic, for human confirmation."""
    spans: list[dict] = []
    n = len(text)
    start = 0
    i = 0

    def emit(end: int) -> None:
        nonlocal start
        raw = text[start:end]
        stripped = raw.strip()
        if stripped:
            left = len(raw) - len(raw.lstrip())
            right = len(raw) - len(raw.rstrip())
            spans.append(
                {"index": len(spans) + 1, "start": start + left, "end": end - right, "text": stripped}
            )
        start = end

    while i < n:
        ch = text[i]
        boundary = False
        if ch in "。！？!?":
            boundary = True
        elif ch == ".":
            prev = text[i - 1] if i > 0 else ""
            nxt = text[i + 1] if i + 1 < n else ""
            if prev.isdigit() and nxt.isdigit():
                boundary = False
            elif nxt and nxt not in " \t\r\n\"”’')]}":
                boundary = False
            else:
                word = re.search(r"([A-Za-z][A-Za-z.]*)$", text[max(0, i - 20):i])
                token = word.group(1).lower().rstrip(".") if word else ""
                boundary = token not in _ABBREV
        if boundary:
            j = i + 1
            while j < n and text[j] in _CLOSERS:
                j += 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            emit(j)
            i = j
        else:
            i += 1
    if start < n:
        emit(n)
    return spans


def _terms_check(out: str, deliverable: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    facts: list[str] = []
    for term in deliverable.get("must_keep_terms") or []:
        if not isinstance(term, str) or not term:
            errors.append("must_keep_terms contains a non-string/empty item")
        elif term not in out:
            errors.append(f"must_keep_terms missing: {term!r}")
        else:
            facts.append(term)
    return errors, facts


def _check_quote(src: str, out: str) -> dict:
    errors: list[str] = []
    facts: dict = {}
    a, b = src.strip(), out.strip()
    facts["exact"] = a == b
    if a != b:
        ua, ub = _unwrap_once(a), _unwrap_once(b)
        if ua == ub and ua.strip() == ub.strip():
            facts["exact_after_quote_unwrap"] = True
        else:
            at = _first_diff(a, ub if ua == ub else b)
            errors.append(
                "quote_verbatim is not exact at char "
                f"{at}: expected {src[max(0, at - 20):at + 20]!r}, got "
                f"{(ub if ua == ub else b)[max(0, at - 20):at + 20]!r}"
            )
    return {"errors": errors, "warnings": [], "facts": facts}


def _check_translate(src: str, out: str, deliverable: dict) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    facts: dict = {}
    sn, on = _numeric_tokens(src), _numeric_tokens(out)
    missing = sn - on
    extra = on - sn
    if missing:
        warnings.append(f"numbers from source not found verbatim in output: {dict(missing)}")
    if extra:
        warnings.append(f"numeric tokens not in source (review): {dict(extra)}")
    facts["source_number_tokens"] = sum(sn.values())
    facts["output_number_tokens"] = sum(on.values())
    src_naq = [c for c in _ZH_NEG if c in src]
    out_neg = _EN_NEG_RE.findall(out)
    if src_naq and not out_neg:
        warnings.append("source has negation cues but output has no common English negation cue; review")
    src_mod = [c for c in _ZH_MODAL if c in src]
    out_mod = _EN_MODAL_RE.findall(out)
    if src_mod and not out_mod:
        warnings.append("source has uncertainty/modality cues but output has no common English hedge cue; review")
    facts["source_negation_cues"] = src_naq
    facts["output_negation_cue_count"] = len(out_neg)
    facts["source_modality_cues"] = src_mod
    facts["output_modality_cue_count"] = len(out_mod)
    term_errors, kept = _terms_check(out, deliverable)
    errors.extend(term_errors)
    facts["must_keep_terms_found"] = kept
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _check_clean(src: str, out: str, deliverable: dict) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    facts: dict = {}
    term_errors, kept = _terms_check(out, deliverable)
    errors.extend(term_errors)
    facts["must_keep_terms_found"] = kept
    sn, on = _numeric_tokens(src), _numeric_tokens(out)
    missing, extra = sn - on, on - sn
    if missing:
        warnings.append(f"numbers from source not found verbatim in output: {dict(missing)}")
    if extra:
        warnings.append(f"numeric tokens not in source (review): {dict(extra)}")
    scope = deliverable.get("authorized_scope")
    spans = split_sentences(src)
    facts["source_sentence_count"] = len(spans)
    if not isinstance(scope, dict):
        warnings.append("authorized_scope not given: out-of-scope changes cannot be checked")
        return {"errors": errors, "warnings": warnings, "facts": facts}
    kind = scope.get("kind")
    if kind == "all":
        facts["authorized_scope"] = "all"
        return {"errors": errors, "warnings": warnings, "facts": facts}
    if kind == "sentence":
        try:
            first = int(scope.get("start", 1))
            last = int(scope.get("end", first))
        except (TypeError, ValueError):
            errors.append("authorized_scope sentence start/end must be integers")
            return {"errors": errors, "warnings": warnings, "facts": facts}
        if not (1 <= first <= last <= len(spans)):
            errors.append(
                f"authorized_scope out of range: sentences {first}-{last}, source has {len(spans)}"
            )
            return {"errors": errors, "warnings": warnings, "facts": facts}
        allowed = set(range(first, last + 1))
        facts["authorized_scope"] = f"sentences {first}-{last}"
    else:
        warnings.append(f"unknown authorized_scope kind {kind!r}: scope not checked")
        return {"errors": errors, "warnings": warnings, "facts": facts}
    unauthorized = [s for s in spans if s["index"] not in allowed]
    missing_unauthorized = [s["index"] for s in unauthorized if s["text"] not in out]
    facts["unauthorized_sentences_changed_or_missing"] = missing_unauthorized
    if missing_unauthorized:
        if len(out.strip()) < len(src.strip()) * 0.72:
            warnings.append(
                "output is much shorter than the source and changes/misses these out-of-scope "
                f"sentences: {missing_unauthorized}. Likely a span-only answer: confirm manually "
                "that only the authorized span was returned and nothing else was altered."
            )
        else:
            errors.append(
                f"out-of-scope sentence(s) missing or altered: {missing_unauthorized}. "
                "Return only the authorized change, or keep all other sentences verbatim."
            )
    return {"errors": errors, "warnings": warnings, "facts": facts}


def check_spec(spec_path: Path) -> dict:
    spec_path = spec_path.resolve()
    base = spec_path.parent
    data = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    deliverables = data.get("deliverables")
    report: dict = {
        "tool": "boundary_guard.py",
        "version": VERSION,
        "spec": str(spec_path),
        "turn": data.get("turn"),
        "deliverables": [],
        "note": "Mechanical signals only. Not a semantic or scientific-correctness oracle.",
    }
    total_errors = total_warnings = 0
    if not isinstance(deliverables, list) or not deliverables:
        report["deliverables"].append(
            {"id": None, "action": None, "status": "fail", "errors": ["deliverables must be a non-empty list"], "warnings": []}
        )
        report["summary"] = {"checked": 1, "errors": 1, "warnings": 0}
        return report
    for i, d in enumerate(deliverables):
        item = {"id": d.get("id", f"#{i + 1}"), "action": d.get("action"), "status": "pass", "errors": [], "warnings": [], "facts": {}}
        report["deliverables"].append(item)
        action = d.get("action")
        if action not in ACTIONS:
            item["errors"].append(f"unknown action {action!r}; expected one of {sorted(ACTIONS)}")
            item["status"] = "fail"
            total_errors += 1
            continue
        if action == "clarify":
            item["status"] = "not_checked"
            item["facts"]["note"] = "clarify turn has no deliverable; confirm the actual response is a question only, with no guessed draft."
            continue
        try:
            out_path = _resolve(base, str(d.get("output_file", "")))
            if not d.get("output_file"):
                raise ValueError("output_file is required")
            out = _prepare_output(_read_text(out_path, d.get("output_json_field")), d)
            if not out.strip():
                raise ValueError("output is empty")
            item["facts"]["output_chars"] = len(out)
        except Exception as exc:  # noqa: BLE001 - report, don't crash on a bad deliverable
            item["errors"].append(f"cannot read output: {exc}")
            item["status"] = "fail"
            total_errors += 1
            continue
        if action in {"translate_faithful", "quote_verbatim", "clean"}:
            try:
                if not d.get("source_file"):
                    raise ValueError("source_file is required")
                src = _read_text(_resolve(base, str(d["source_file"])), d.get("source_json_field"))
                item["facts"]["source_chars"] = len(src)
            except Exception as exc:  # noqa: BLE001
                item["errors"].append(f"cannot read source: {exc}")
                item["status"] = "fail"
                total_errors += 1
                continue
        if action == "quote_verbatim":
            result = _check_quote(src, out)
        elif action == "translate_faithful":
            result = _check_translate(src, out, d)
        elif action == "clean":
            result = _check_clean(src, out, d)
        else:
            result = {"errors": [], "warnings": [], "facts": {"note": "semantic check by the SKILL.md checklist"}}
        item["errors"].extend(result["errors"])
        item["warnings"].extend(result["warnings"])
        item["facts"].update(result["facts"])
        item["status"] = "fail" if item["errors"] else ("warn" if item["warnings"] else "pass")
        total_errors += len(item["errors"])
        total_warnings += len(item["warnings"])
    report["summary"] = {
        "checked": len(deliverables),
        "errors": total_errors,
        "warnings": total_warnings,
    }
    report["ok"] = total_errors == 0
    return report


def cmd_spans(args: argparse.Namespace) -> int:
    path = Path(args.file)
    text = _read_text(path, args.json_field)
    spans = split_sentences(text)
    payload = {
        "file": str(path.resolve()),
        "json_field": args.json_field,
        "char_count": len(text),
        "sentence_count": len(spans),
        "sentences": spans,
        "note": "Heuristic sentence boundaries; confirm manually before relying on an index.",
    }
    if args.out:
        Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    report = check_spec(Path(args.spec))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report.get("ok", False) else 2


def cmd_ledger(args: argparse.Namespace) -> int:
    ledger = Path(args.ledger)
    entry = json.loads(Path(args.entry).read_text(encoding="utf-8-sig"))
    problems = []
    if not isinstance(entry, dict):
        problems.append("entry must be a JSON object")
    else:
        if not entry.get("turn"):
            problems.append("turn is required")
        ds = entry.get("deliverables")
        if not isinstance(ds, list) or not ds:
            problems.append("deliverables must be a non-empty list")
        else:
            for i, d in enumerate(ds):
                if not isinstance(d, dict):
                    problems.append(f"deliverables[{i}] must be an object")
                    continue
                if not d.get("id"):
                    problems.append(f"deliverables[{i}].id is required")
                if d.get("action") not in ACTIONS:
                    problems.append(f"deliverables[{i}].action invalid: {d.get('action')!r}")
    if problems:
        print(json.dumps({"ok": False, "errors": problems}, ensure_ascii=False, indent=2))
        return 2
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(json.dumps({"ok": True, "ledger": str(ledger.resolve()), "appended_turn": entry.get("turn")}, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("spans", help="list heuristic sentence spans of a source")
    p.add_argument("--file", required=True)
    p.add_argument("--json-field")
    p.add_argument("--out")
    p.set_defaults(func=cmd_spans)
    p = sub.add_parser("check", help="check a turn contract JSON")
    p.add_argument("--spec", required=True)
    p.add_argument("--out")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("ledger", help="append an internal turn entry to a JSONL ledger")
    p.add_argument("--ledger", required=True)
    p.add_argument("--entry", required=True)
    p.set_defaults(func=cmd_ledger)
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
