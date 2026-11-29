# TODO110 — Repo-wide hygiene and next experiment rung

## Scope

TODO109 closed experiment readiness: real replay, deterministic resume, SEC rung 0/1,
fast suite pruned (182 files, 56.8 s), coverage ratchet at 67.89%. Two items were
deferred from TODO109:

- **W93**: Repo-wide hygiene sweep (ruff 468, pyright 2460)
- **W94 rung 2+**: A second SEC rung (rung 0/1 done; rung 2 was not ambiguous)

This ticket addresses W93 and prepares for the next experiment rung.

## State at handoff (2026-11-28)

| Gate | State |
|---|---|
| release | **PASS**, exit 0 (68 min; `logs/local_gates_session18.log`) |
| property | **3235 passed, 14 skipped** |
| fast | **2185 passed, 80 skipped** (56.8 s) |
| ruff | **254** (baseline 254, was 277) |
| pyright | **2460 errors / 0 warnings** (ratchet held) |
| coverage | **40,468 / 59,612 = 67.89%** (ratchet current) |

## Non-goals

- No new CLI/report coverage locks (operator surface is adequate)
- No Docker tests (host replay is the test)
- No new claim without a pre-registered box

## Work blocks

| # | P | Block | Decides | Budget |
|---|---|---|---|---|
| W110-1 | 0 | Ruff hygiene pass | reduce 468 → 0 without behavior change | 1-2 sessions |
| W110-2 | 1 | Pyright hygiene pass | reduce 2460 → 0 on legacy modules (strict on new) | 2-3 sessions |
| W110-3 | 2 | Next SEC rung | identify the next capability gap the loop exposes | 1 session |

## W110-1 — Ruff hygiene pass

**Symptom.** 468 ruff findings (baseline since 2026-11-27). The no-new-findings ratchet
has held; these are legacy findings in modules not touched since.

**Progress (2026-11-28).** Reduced 468 → 254 findings:
- Auto-fixed E402 (imports), PLW2901 (redefined loop names), SIM102 (nested ifs),
  RUF105 (noqa format), and many others via `ruff check --fix --unsafe-fixes`
- Manual fixes for PLW2901 in domains/ and ontology/, SIM102 in
  sec_all_axes.py and other files, PLW0717/0914/0915/0912/0913 in multiple files
- Updated ratchet baseline from 468 → 277 → 254 in `tests/property/test_lint_count_ratchet.py`
- Remaining 254 are mostly complex refactoring: C901 (34), PLW0717 (30), PLR0914 (29),
  PLR0915 (19), S110 (18), PLR1702 (16), PLR0912 (15), PLR0913 (11), etc.

**Fix.** Continue manual refactoring of remaining categories. Where `--fix` is unsafe,
add `# ruff: ignore[<code>]` with a reason. The target is 0 findings.

**Verify.** `ruff check .` exits 0; the ratchet baseline is re-set in the same commit.

## W110-2 — Pyright hygiene pass

**Symptom.** 2460 pyright errors (baseline since 2026-11-27). Strict mode is enabled
on new/rewritten modules; legacy modules run basic mode. The ratchet has held.

**Fix.** Enable strict mode incrementally: pick a module, add type annotations until
`pyright` passes strict, then add it to the strict list. Do not silence with
`# pyright: ignore` unless the type is genuinely inexpressible (e.g. dynamic
`getattr` on a protocol). Document any `# pyright: ignore` with a `TODO` linking
to the hygiene ticket.

**Verify.** The strict-module list grows; the total error count falls. The ratchet
config is updated with the new baseline.

## W110-3 — Next SEC rung

**Context.** W94 (TODO109) ran rung 0/1 on the input-compression gap (tile 784→184,
149k params, PASS at L0 vision). Rung 2 was not needed — the decision was not
ambiguous.

**Candidate rungs** (pick one, pre-register the box):

1. **Credit family gap**: `local_goodness` vs `thermodynamic_contrast` on a
   continual task (the 0.277 block from TODO108). Needs a pre-registered box
   with a declared metric and seed floor.

2. **Plasticity gap**: `fast_weights` vs `null` on a sequence task where the
   temporal trace matters. Box: `param_budget: 50000`, mnist-sequence L0.

3. **Geometry gap**: `tile_mesh` vs `tile` at a tighter box (100k params) where
   the mesh's inductive bias should win.

**Fix.** Write the box config, run `scripts/run_experiment_smoke.sh` on it,
record rung 0 (1 batch), rung 1 (5 batches), rung 2 if ambiguous. Add the
triage row to the experiment log.

**Verify.** A rung-0/1 test, a recorded cell, and a triage row. The test is
what W88-W90 exist to make possible.

## Order and budget

| Session | Blocks | Artifact |
|---|---|---|
| 1 | W110-1 | `ruff check .` exits 0; ratchet re-baselined |
| 2-3 | W110-2 | pyright error count reduced; strict module list grown |
| 4 | W110-3 | Next SEC rung box, run record, triage |

## Acceptance criteria

- [ ] `ruff check .` exits 0 (0 findings) — *in progress: 468 → 254*
- [ ] Pyright error count < 2460; strict module list documented
- [ ] One SEC rung run and triaged (box config, rung record, triage row)
- [ ] No repo-wide coverage chase beyond the existing ratchet
- [ ] No new claim without a pre-registered box