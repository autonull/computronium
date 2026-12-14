## For developers

**Layout** — see the tree at the top of [`AGENTS.md`](AGENTS.md): `computronium/` (library + `experiment/` kernel), `packages/` (standalone platforms), `scripts/` (quickstart, identity cards, probes, demos), `tests/` (property / acceptance / integration / unit / platform / ceec).

**Toolchain** — uv (single `uv.lock`), ruff (format always; lint changed files), pyright (strict on new modules), pre-commit, pytest. Config lives in `pyproject.toml`.

**Testing tiers** — run the cheapest tier that can decide the question
(the table, its commands and their measured costs are in
[`AGENTS.testing.md`](AGENTS.testing.md)):

- **docs** — the builders' `--check` flags plus the three page locks;
- **affected** — `scripts/run_affected_tests.sh` maps the change to its tests;
- **fast** — `scripts/run_fast_gates.sh`, the measured `configs/fast_suite.txt`;
- **release** — `scripts/run_local_gates.sh`, at the round close;
- **coverage** — `COVERAGE=1 scripts/run_local_gates.sh`, when code changed.

**Kernel locks** — these tests must stay green and are never bypassed:

```bash
uv run python -m pytest tests/property/test_full_import_isolation_lock.py \
    tests/property/test_dynamics_wiring_lock.py \
    tests/property/test_public_surface_lock.py \
    tests/property/test_layering_lock.py \
    tests/property/test_registry_completeness_lock.py \
    tests/property/test_axes_capabilities_totality_lock.py -q
```

**Commit checklist** (per commit, scoped): dev-env smoke → `ruff format` + `ruff check --fix` on changed files → `pyright` on changed files → targeted tests. Full suite, repo-wide lint/type, and `pip-audit` are round-close work only.

**Adding an ontology primitive** — the whole ramp is in this README:

1. add the class to the layer's registry (`DYNAMICS_REGISTRY` in `computronium/ontology/dynamics/__init__.py` for `StateDynamics`);
2. add a `StateDynamicsConfig.<primitive>()` classmethod whose `dynamics_type` matches the registry key;
3. run `tests/property/test_dynamics_wiring_lock.py` — it proves registry ↔ config ↔ root `__all__`/`_LAZY` ↔ `TYPE_CHECKING` stay in sync;
4. export it on the root surface (`__all__` + `_LAZY` + the `TYPE_CHECKING` block) and in `ontology/__init__.py`;
5. read the `StateDynamics` protocol docstring for the activation, settle-mutation/autograd and free/nudged contracts;
6. whitelist the new `dynamics_type` in every `SystemConfig.validate()` credit/substrate branch;
7. if shipping a demo, add one `DEMOS` row in `computronium/visualization/gallery.py` and re-pin `docs/figures/manifest.json`.

**Adding a searched knob** — declare it once in its axis's `hyperparameters()` (a `domain` and, for the knob its axis walks, `primary: True`); the three-point walk, the search and the report read that row, so no table is kept beside the schema.

**Good first additions** (designed, not built): `capabilities` command · per-stage timing fields · silent-drop detector · C12 ruler-geometry fallback · `defect revoke` re-probe · policy-aware compatibility sampling. Each is a named row in [Status and scope](#status-and-scope), not a silent absence.

### One Command Surface, One Training Path

`measure` is the only command that runs declared systems; `search`, `loop`
and `fix` declare systems and spend them through it:

| Entry Point | Use Case | Flow |
|-------------|----------|------|
| `measure` | Declared systems | Reference and one-axis moves → worker pool → ExperimentBatch file → scanned report |
| `search` | A full-space search | Optuna study in the batch file → promotion to longer training → report |

- **`measure`** (`computronium/measure/cli.py`) runs the declared systems at
  matched seeds into one ExperimentBatch (one code version per file). A claim
  is computed from confirm batches only: two fresh seed lists, the reference
  above its pass mark, tuning matched, lists agreeing, enough power.
- **`search`** (`computronium/measure/search.py`) samples the full space —
  every choice on all six axes and every numeric setting the sampled system
  accepts — promotes the best to longer training, and records its whole
  budget in the batch file. Refused draws cost no result.

Both paths spend attempts through the same worker pool (spawned processes,
one time limit and one crash row per attempt) over the one training path
(`evaluate_cell`). The old campaign machinery is archived under
`archive/experiment_v1/`.

### 🛠️ Kernel Development Workflow

The kernel ladder is declared in the primitive spec. Add or change a kernel in
`computronium/acceleration/`, then let the registry checks decide the rung:

- `tests/acceleration/test_all_implementations.py` — every kernel claim
  carries its parity and microbench evidence;
- `tests/acceleration/test_rung_parity.py` — the kernel path matches the
  reference it replaces;
- `computronium/acceleration/matrix.py` — the rung per spec, rendered as a
  table.

The three kernel-era scripts (`scaffold_kernel.py`, `kernel_dev.py`,
`validate_composition.py`) are retired to `scripts/archive/`; they are not
part of the workflow and do not run against the current ladder.

### 🧪 Registry Integrity Locks (Extended Verification Framework)

These locks protect the <!-- gen:implementation_count -->-spec registry from silent drift — extending TODO32's `test_dynamics_wiring_lock.py` doctrine.

| Lock | File | Purpose |
|------|------|---------|
| **Completeness** | `tests/property/test_registry_completeness_lock.py` | Every ontology class ↔ exactly one primitive spec; every spec resolves to live class (13 tests) |
| **Scaffolder round-trip** | Template rendering verified | `scaffold_primitive.py`/`scaffold_algorithm.py` output passes own tests |
| **Structural equivalence** | Geometry/Substrate primitives | Factory determinism: same config → bitwise-equal state tensors; spec round-trip |
| **Promotion rule** | `tests/acceleration/test_all_implementations.py`, `test_rung_parity.py` | `kernel_verified` requires: (a) parity on CPU+GPU, (b) microbench JSONL evidence, (c) dispatch `auto` routes to kernel (<!-- gen:kernel_verified_count --> tests) |
