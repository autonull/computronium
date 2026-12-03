# TODO118 — Defect-free primitives and HPO readiness at minimum cost

## Goal

The instrument, not the result: every declared primitive is **defect-free**
(rung 0 composes or refuses by name; no silent crash), every laddered knob is
**sweepable across versatile tasks**, and the experiment system is exercised
by use. No claims; no per-primitive training cells.

## Definition of done (≈10 min, one GPU)

```bash
uv run python -m pytest tests/unit/experiment/test_primitive_census.py -q   # 25 s CPU
uv run python scripts/probes/primitive_health.py --rung0-only --device cuda  # all 75, seconds
uv run python scripts/probes/primitive_health.py \
    --family vision --family sequence --family graph \
    --family continual --family lm --family neuromorphic --device cuda        # <=6 cells
uv run python -m pytest tests/unit/experiment tests/property/test_ladder_record_lock.py -q
```

## How this is less effort, and does more

| Old route | New route | Saving / gain |
|---|---|---|
| One L0 cell per composed primitive (≈64 cells) | **Rung 0 for all 75** (compose + one dry step), then **one L0 cell per family** (≤6) | ≈10× fewer cells; covers *all* primitives, not only composed |
| 12 family bases × 75 primitives for readiness | The declared family bases once; domains from the harvested schema | Same answer, 26 s CPU |
| 55 knobs × families in the optimizer | **5 cells**, one per family, one varied knob | ≈10× less; the optimizer's defect surface is candidate/store/heartbeat |
| New locks per finding | None: rung 0 is the gate | No process overhead |

Rung 0 caught both real defects (NCA shape, routing no-gradient) with **zero
cells**, so the expensive layer only needs family coverage. Lower
dimensionality is the base box itself (`hidden_dim=128`, one hidden layer);
that is the declared base, not a benchmark.

## State at handoff (2026-12-03)

- Census: 75 primitives; 55 laddered; 9 composed/no numeric knob; 11 refused
  by a named rule; 3 dynamics steps with no measured ceiling.
- HPO readiness: **55/55** laddered knobs have a declared sweep domain;
  **64/75** primitives compose in ≥2 declared families; **0** single-family.
- Health so far: substrate 9 measured, geometry 8 measured + **2 rung-0
  defects** (NCA flat input, routing no-gradient) + 1 base-box refusal (the
  graph base names `credit.lr`), dynamics 3 measured, plasticity 6 measured;
  credit partially swept (rtrl OOM, 5 kernel-step warnings).
- Instrument fixes landed: family geometry keys filtered by
  `allowed_geometry_keys`; a filtered key is reported in `dropped`, not
  refused; `rung_zero` dry-steps every credit; health probe has
  `--rung0-only`, `--family`, `--primitive`.
- Commits: `e24845dc`, `6b7d7ee8`, `f65b1f47`, `0d25221a`, `7f1ac19e`,
  `cb3a6cbf`, `ab954582`.
- Gates: 329 unit/experiment + ladder passed; 8 census tests; ruff/pyright
  clean. One pre-existing failure: `test_thermodynamic_contrast` (fails at
  HEAD); `cl_runner` is GPU-contention flaky and passes standalone.

## P0 — Census and HPO readiness (done)

No work; run the census gate to reproduce.

## P1 — Rung 0 for every primitive (seconds, no cell)

Run `--rung0-only`. Classify each primitive `composed`, `defective` (with
reason) or `refused` (with rule). Fix a defect at composition or in the base
box, not by training. Exit 1 on a defective row.

Gate: every primitive has a row; every defective/refused row names its reason;
no `crashed` row.

### P2 — One L0 cell per family (≤6 cells)

Pick the declared representative per family from the census and run one L0 cell
(1 epoch, 1 seed, batch limit 1). This layer catches data-dependent defects
only: shape, dtype, memory at the family's real data. A primitive that fails
only here needs its own base box, not a per-primitive sweep.

Gate: ≤6 cells; every cell is `measured` or names a defect; no silent skip.

### P3 — Close the open defects (static + at most one targeted pilot each)

| Defect | Close | Cost |
|---|---|---|
| `credit rtrl_reference` OOM | declare a resource ceiling and refuse before allocating (or a truncated/block RTRL) | static + one pilot |
| 5 credits "kernel step failed" | classify as a declared capability (kernel backend unsupported for that credit) or fix the backend | static |
| `geometry nca` flat input | a grid base box (`grid_hw`), rung 0 | seconds |
| `geometry routing` no gradient | a routing base box whose target reaches, rung 0 | seconds |
| graph base `credit.lr` | remove the key from the base row, rung 0 | seconds |

Gate: each row is `measured` or a declared capability with its test; no crash.

### P4 — Exercise the optimizer (5 cells, no claim)

`iter_candidates` for 5 families, one varied knob each; compose, step once,
write one record and one progress line. Fix candidate/store/heartbeat defects;
no claim.

Gate: 5 proposed = 5 composed = 5 stored; a defect names its layer.

### P5 — Record and hand off

Write each defect where it lives, update this file, commit. A new lock only
after a measured defect demands it.

## Budget

- P0: 25 s CPU.
- P1: seconds, GPU, 75 primitives, no cell.
- P2: ≤6 cells ≈ 1–2 min.
- P3: static + at most one pilot (≤2 min).
- P4: 5 cells ≈ minutes.
- Total <10 min on one GPU; no rung-3 cell.

## Fresh-session handoff

**First action.** Run the four commands above. P0 is complete; P2 is
functional. Then P1 (rung 0 for all), then P2 (≤6 cells), then P3, then P4.

**Read.** `TODO117.md` (rungs 0–2, `comp ladder`), this file,
`AGENTS.experimenting.md` (rungs, claim hardening), `computronium/
experiment/execution/primitive_census.py`, `computronium/experiment/
execution/claim_box.py` (`compose_box`, `refuse_phantom_box`),
`computronium/experiment/kernel/compose.py` (`allowed_geometry_keys`
filter), `scripts/probes/primitive_health.py`.

**Do not.** Do not run one L0 cell per primitive (rung 0 catches those
defects). Do not chase results or kinds of results; they are byproducts. Do
not invent a ceiling or a knob. Do not write a new lock unless a measured
defect demands it. Do not spend a rung-3 cell.

**Next.** After P1–P4, the instrument is defect-free and HPO-ready; the next
session can run one pre-registered claim or a short screen, chosen by what the
cells measured — not by a desired answer.
