# TODO169 — Capability completeness, graph learnability, and the first matched 6-axis continual family

**Code version:** `896745f8c2c9ff4fc84c1eb79fc4233e031cc2821d75444745b5e321bac24d07`
(commit `e265a1a6`, CUDA, torch 2.15.0+cu132).
**Evidence:** `results/plan/todo169/{preregistration.json,contrasts.json,census.json,defect_queue.json,campaign_state.json}`,
`results/exp/` (510 new rows; 1,819 legal pairs measured, 0 unfinished).

## Capability outcomes

| Gap | Mechanism | Verification |
|---|---|---|
| CAP-03 (SEC-03) | MUTAG pass bar `0.675` strictly above 25/38 majority `0.6579`; `LabelChannelSystem` broadcasts graph labels to node rows via `batch` | `tests/integration/test_todo168_sec03.py` + `test_label_channel_lock.py` green; 37 graph cells legal |
| CAP-06 (SEC-06) | `RuleStatePlasticity.modulate` via `get_active_operator`/`apply_operator`; `SubstrateCoupledPlasticity` reads substrate-owned σ into a read-only modulation readout | `tests/integration/test_todo168_sec06.py`, C73/C74 invariant tests green; one-step fingerprints differ from `null`; `GAPS == {}` |
| CAP-07 (SEC-07b) | `ParameterUpdateConfig.lwf()`/`.replay()`, `@update_backend` classes with declared `CAPABILITY_FLAGS`, continual seam wiring | `tests/integration/test_todo169_lwf_replay_update.py` green; 79/79 standalone parity; `comp capabilities`: 0 unavailable |

## Tier A — C1 matched 6-axis continual family (5 paired fresh seeds per list, 10 per arm)

Protocol: `--epochs 10 --continual-tasks 5`, margin `0.05` on `avg_forgetting` (↓)
and `mean_final_acc` (↑), `mde <= 0.05` power gate, frozen headers at
`896745f8c2c9`. Positive effect means less forgetting / higher final accuracy
than `euclidean`.

| task | arm | avg_forgetting Δ [CI] | mean_final_acc Δ [CI] | mde | verdict |
|---|---|---|---|---:|---|
| `split_mnist` | `replay` | **+0.3298** [0.3209, 0.3390] | **+0.3305** [0.3219, 0.3393] | 0.0112 / 0.0108 | **PASS** |
| `split_mnist` | `lwf` | **+0.2596** [0.2482, 0.2707] | **+0.1747** [0.1635, 0.1859] | 0.0139 | **PASS** |
| `split_mnist` | `elastic_consolidation` | **+0.2478** [0.2420, 0.2551] | **+0.1696** [0.1648, 0.1756] | 0.0081 / 0.0067 | **PASS** |
| `split_mnist` | `synaptic_intelligence` | −0.0442 [−0.0533, −0.0352] | −0.0666 [−0.0744, −0.0590] | 0.0112 / 0.0095 | powered negative |
| `permuted_mnist` | `replay` | **+0.1258** [0.1101, 0.1390] | **+0.1271** [0.1115, 0.1403] | 0.0179 | **PASS** |
| `permuted_mnist` | `lwf` | −0.0179 [−0.0396, 0.0029] | −0.1055 [−0.1287, −0.0838] | 0.0263 / 0.0278 | powered negative |
| `permuted_mnist` | `elastic_consolidation` | −0.0571 [−0.0723, −0.0442] | −0.3675 [−0.3849, −0.3531] | 0.0174 / 0.0197 | powered negative |
| `permuted_mnist` | `synaptic_intelligence` | −0.3543 [−0.3739, −0.3361] | −0.5642 [−0.5788, −0.5510] | 0.0234 / 0.0172 | powered negative |

EWC's TODO168 split-MNIST effect (+0.2604) reproduces at +0.2478. Replay is
the only arm that clears both rulers on both continual tasks.

## Tier B / C / D outcomes

- **C2 (F1 extension to `graph_classification`)**: effect −0.0026, mde `0.0277`
  > margin `0.01` → **unattributed** (38-graph split resolution 0.0263). No
  negative verdict.
- **C3 (CAP-03 positive control)**: effect −0.1009, mde `0.1195` > margin
  `0.0271` → **unattributed**; positive control seed sensitivity on MUTAG's
  38-graph validation split.
- **C4 (plasticity task evidence)**: `split_mnist` val_acc saturates at
  `0.99905`–`0.99953` for `null`, `rule_state` and `substrate_coupled`
  (effect 0.0, mde 0.0002) → **saturated-box coordinate result**; the
  mechanism is verified by 79/79 parity and one-step fingerprints.
- **C5 (TUNE-SI)**: `si_lambda=1.0` is powered negative vs default `0.1` on
  `permuted_mnist` → **park SI at default box**.
- **C6 (LEAD-D)**: `pepita` power gate on existing rows (`n=13`, mde 0.1717
  <= 1.35) → parked as powered exploratory coordinate result. `muon` and
  `ortho_adam` fresh confirms did not reach `n_max` under the 600 s
  per-result watchdog → **watchdog stop**, unattributed; no negative claimed.
- **Launch-path defect (LAUNCH-C1)**: C1/C5 initially missed
  `--continual-tasks 5`; fixed in `scripts/campaign.py` + preregistration,
  covered by `test_continual_confirm_stages_declare_subtask_count`, and
  re-measured at the same frozen version with fresh disjoint seeds.

## Gates

- `comp doctor` exit 0; `comp capabilities`: 79 primitives, 0 unavailable.
- Whole-store coverage gate: **PASS** (1,819 legal measured, 845 illegal, 0 unfinished).
- `scripts/defect_tracker.py --check-gaps`: clean; capability freeze and
  reference table `--check`: current.
- Legacy hygiene findings in untouched files (`test_rng_seed_lock`,
  `test_settle_driver_lock`) remain queued for the dedicated hygiene pass.
