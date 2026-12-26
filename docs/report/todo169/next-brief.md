# TODO169 — next brief

**Version:** `896745f8c2c9` — all TODO169 rows live at this frozen header.

## What is now closed

- All three parked capability gaps (CAP-03, CAP-06, CAP-07): 79/79 standalone
  parity, 0 unavailable primitives, learnable graph label channel with bar
  `0.675 > 0.6579`, and 6-axis `lwf`/`replay` backends with declared flags.
- C1: the first matched 5-arm continual family on one frozen box. Replay
  clears `avg_forgetting` and `mean_final_acc` on both `split_mnist` and
  `permuted_mnist`; LwF and EWC clear on `split_mnist`; SI is a powered
  negative on both tasks.

## Highest-value next work

1. **Power the F1 graph clause (C2) or retire it cleanly.** MUTAG's 38-graph
   split gives resolution 0.0263; the 0.01 margin needs ~4x paired seeds on a
   larger graph split (or a declared margin >= 0.03). Same for C3's positive
   control: choose a control whose seed distribution is stable under
   `run_experiment` seeding, not just `torch.manual_seed`.
2. **Lift the 600 s per-result watchdog for `muon`/`ortho_adam` on slow
   sequential/spiking/memristive tasks** (C6) before spending fresh seeds;
   measured single-row walltime is 300–420 s on `muon`/memristor_simulation.
3. **Task-aware plasticity evidence (C4).** `split_mnist` saturates at
   0.999; repeat `rule_state`/`substrate_coupled` vs `null` on a harder
   stateful task where the ruler has headroom.
4. **Hygiene pass** for the two legacy lock findings in untouched files
   (`test_rng_seed_lock`, `test_settle_driver_lock`).
