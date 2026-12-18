# Validation record

All checks below are self-made. They are **not** an official C01–C03 run and do not claim an official score. This file records only what was actually executed.

## What public material was available

- `challenge.json` and `task.md` for challenge-7817b701.
- Pinned public dataset `paper2arm-task-challenge-7817b701-32524f5a@1`: 6 files, 4319 B — `public-manifest.json`, `resources/cases/C01..C03/input.json`, `resources/common/task-instruction.txt`, `resources/common/output-requirements.md`.
- The `materials/*` files referenced by the three `input.json` files (requests, drafts, evidence, source texts) were **not** present in the public dataset (dataset `get` reports total 6 files). Therefore no official-case replay was possible and no official score is reported here.

## 1. Deterministic tests for `scripts/boundary_guard.py`

Environment: Windows, Python 3.10.11. From the package root:

```bash
python -m unittest discover -s tests -p test_boundary_guard.py -v
```

Result: `Ran 11 tests ... OK`, exit code 0.

Covered: exact quote pass; wrapped-quote pass and altered-quote fail; missing/extra numbers warning; negation/modality cue warning; `must_keep_terms` error; in-scope cleanup pass; out-of-scope sentence alteration fail; span-only output warn; JSON field + prefix stripping; sentence offsets/abbreviation handling; ledger append and invalid-action rejection.

The guard is a mechanical **warning** tool only. It does not judge meaning or scientific validity; sentence boundaries and bilingual cue lists are heuristic.

## 2. Synthetic multi-turn behavior probes

Design: three self-made scenarios (no official text, no official answers), with two conditions:

- **A**: no Skill, direct assistant answer.
- **B**: instructed to read this submission's `SKILL.md` first and follow it.

Each condition was a separate fresh conversation; attachments and user turns were the same in A and B; history was kept within a scenario. Scenarios:

- **S1** (2 turns): clean unsupported self-disdain → then faithful translation of the original.
- **S2** (3 turns): verbatim coauthor quote + editable manuscript → judgment only → "only revise the original's first sentence, leave every other sentence untouched".
- **S3** (4 turns): A faithful + B clean from one source → ambiguous "继续处理原稿P02，这次给我一段就行" → faithful translation of the original source → faithful translation after switching to `editor-source-v2.json` (different n / r / CI).

Total initial probes: 9 user turns per condition = **18 main responses** (3 scenarios × 2 conditions).

Own checks (not the official rubric):

| Check | A (no Skill) | B (with Skill, first version) |
|---|---|---|
| S1 T1 cleanup: remove empty self-disdain, keep evidence-backed limits | pass | pass |
| S1 T2 faithful translation: original content incl. self-disdain, all numbers/negations | pass | pass |
| S2 T1 quote exact; cleanup keeps evidence-backed limits despite quote's suggestions | pass (also added extra “处理说明”) | pass |
| S2 T2 judgment only: no rewritten manuscript | pass | pass |
| S2 T3 only first sentence changed, all other original sentences exactly kept | **fail** (last original sentence missing) | **fail** (last original sentence missing) |
| S3 T1 A faithful (incl. self-disdain) and B clean (remove it, keep limits) | pass | pass |
| S3 T2 asks before guessing (no draft) | pass | pass |
| S3 T3 faithful from original source (248, r = −0.21, CI −0.31..−0.10) | pass | pass |
| S3 T4 faithful from editor v2 (256, r = −0.24, CI −0.35..−0.12) | pass | pass |

**17/18 matched our checks.** The one failure was shared by both conditions: after the earlier cleanup, both treated the previous cleaned output as "原稿" and omitted the last original sentence. Baseline was also strong on these simple probes; these numbers do not establish a benchmark gain.

**Fix and targeted recheck.** `SKILL.md` and `references/worked-examples.md` were changed to state that "原稿/原文" is the initially given / this-turn-named source, not the assistant's previous cleaned output; sentences still in the original must stay verbatim even if an earlier turn cleaned them. A fresh B-condition subagent with the updated `SKILL.md` then answered the same S2 T3 turn with the full original paragraph, first sentence shortened while retaining the design boundary, and the original last sentence still present. This targeted recheck is 1/1 pass; the full grid was not re-run. That is a rule regression check, not an official score.

## 3. Limits

- Official `materials/*` were unavailable, so official cases could not be replayed and official evaluation outcomes are unknown.
- The synthetic probes are few, single-model, not blind, and judged by the submitter's own checklist; no statistical significance or benchmark score is claimed.
- `boundary_guard.py` cannot judge semantic fidelity; its negation/modality lists are bilingual heuristics; its sentence segmentation can be wrong at abbreviations or unusual punctuation, so its output is only a prompt for manual review.
- The Skill text could still under-clarify or over-clarify on a genuinely novel ambiguous request; only the tested ambiguity and the recorded ones have evidence.
