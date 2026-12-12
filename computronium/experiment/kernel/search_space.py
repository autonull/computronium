"""The active search space, computed from a run's own declaration.

The abc3 architecture specifies
``Policy.propose(SearchContext) -> Iterator[Proposal]``: a policy *generates*
cells from the space rather than choosing from a list handed to it
(TODO46 §3.3, WP14). This module is what it generates them from.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain, islice
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.schema.axis import (
    AXES_REGISTRIES,
    AxisKind,
    Domain,
    Scale,
    StructuralAxis,
)
from computronium.experiment.schema.coordinate import Coordinate, Schedule
from computronium.experiment.schema.harvest import (
    AXIS_KIND_ORDER,
    HarvestedSchema,
    harvest_schema,
)
from computronium.experiment.schema.registries import PARAM_BUDGET_TOLERANCE

if TYPE_CHECKING:
    from collections import Counter

    from computronium.experiment.kernel.evaluate import TaskShape
    from computronium.experiment.legality.dsl import Expr
    from computronium.experiment.schema.axis import AxisSpec
    from computronium.experiment.schema.registries import ConstraintSpec, ObjectiveSpec
    from computronium.experiment.schema.run_spec import RunSpec

# Values a spec-narrowed hyperparameter is swept across. The space is a
# continuum; a run proposes ``limit`` points on it.
_SWEEP_STEPS: Final = 5

type ShapeResolver = Callable[[str], TaskShape]

# Default page size for paging through the candidate space. This is a page
# size, NOT a cap — the stream advances across pages indefinitely.
_PAGE_SIZE: Final = 50_000

# Module-level cache for search_space_from_spec
_search_space_cache: dict[tuple, SearchSpace] = {}

# Module-level cache for _filter_axes_for_validity
_filter_axes_cache: dict[tuple, dict[str, list[str]]] = {}

# Axis positions in the tuple consumed by the compiled constraint evaluators
# (substrate, geometry, dynamics, plasticity, credit, update, task).
_AXIS_INDICES: Final = {
    "substrate": 0,
    "geometry": 1,
    "dynamics": 2,
    "plasticity": 3,
    "credit": 4,
    "update": 5,
    "task": 6,
}


def _compile_expr(expr: Expr) -> Callable[[tuple[str, ...]], Any]:  # ruff: ignore[complex-structure, too-many-return-statements, too-many-branches]
    """Compile a legality DSL expression to a function of the axis-value tuple."""
    from computronium.experiment.legality.dsl import (
        And,
        Const,
        Eq,
        Ge,
        Gt,
        HasKey,
        Implies,
        In,
        Le,
        Lt,
        Ne,
        Not,
        NotIn,
        Or,
        Var,
    )

    match expr:
        case Var(name=name):
            return lambda vals: vals[_AXIS_INDICES[name]]
        case Const(value=value):
            return lambda _vals: value
        case Eq(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) == rf(vals)
        case In(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) in rf(vals)
        case NotIn(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) not in rf(vals)
        case And(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) and rf(vals)
        case Or(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) or rf(vals)
        case Not(expr=child):
            cf = _compile_expr(child)
            return lambda vals: not cf(vals)
        case Gt(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) > rf(vals)
        case Ge(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) >= rf(vals)
        case Lt(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) < rf(vals)
        case Le(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) <= rf(vals)
        case Ne(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: lf(vals) != rf(vals)
        case Implies(left=left, right=right):
            lf, rf = _compile_expr(left), _compile_expr(right)
            return lambda vals: (not lf(vals)) or rf(vals)
        case HasKey():
            return lambda _vals: True
        case _:
            raise ValueError(
                f"{type(expr).__name__} is not decidable on the axis tuple"
            )


def _compiled_void_constraints() -> tuple[
    list[tuple[str, Callable[[tuple[str, ...]], Any]]],
    list[tuple[str, Callable[[tuple[str, ...]], Any]]],
]:
    """Compiled ``(task-independent, task-dependent)`` void constraints, named.

    Task-independent constraints never read ``task`` and are checked once per
    candidate; task-dependent ones are checked for the candidate's own task.
    Constraints reading hyperparameters are excluded here — the caller
    evaluates those only once the cell is composed. The name travels with the
    evaluator so a pruned cell can say which constraint voided it.
    """
    from computronium.experiment.legality.dsl import references_params
    from computronium.experiment.schema.registries import CONSTRAINTS_REGISTRY

    indep: list[tuple[str, Callable[[tuple[str, ...]], Any]]] = []
    dep: list[tuple[str, Callable[[tuple[str, ...]], Any]]] = []
    for constraint in CONSTRAINTS_REGISTRY.values():
        if constraint.kind.value != "void":
            continue
        pred = constraint.predicate
        if pred is None or references_params(pred):
            continue
        try:
            compiled = _compile_expr(pred)
        except ValueError as exc:
            raise ValueError(
                f"void constraint {constraint.name!r} cannot be compiled: {exc}"
            ) from exc
        entry = (constraint.name, compiled)
        (dep if "task" in str(pred) else indep).append(entry)
    return indep, dep


def _void_rejection(
    indep: Sequence[tuple[str, Callable[[tuple[str, ...]], Any]]],
    dep: Sequence[tuple[str, Callable[[tuple[str, ...]], Any]]],
    values: tuple[str, ...],
    task: str,
) -> str | None:
    """Name of the first void constraint a selection violates, else ``None``."""
    indep_vals = (*values, "")
    for name, fn in indep:
        if not fn(indep_vals):
            return f"void constraint: {name}"
    task_vals = (*values, task)
    for name, fn in dep:
        if not fn(task_vals):
            return f"void constraint: {name}"
    return None


def _void_pass(
    indep: Sequence[tuple[str, Callable[[tuple[str, ...]], Any]]],
    dep: Sequence[tuple[str, Callable[[tuple[str, ...]], Any]]],
    values: tuple[str, ...],
    task: str,
) -> bool:
    """Whether a structural selection satisfies every void constraint."""
    return _void_rejection(indep, dep, values, task) is None


def compiled_void_rules() -> tuple[
    list[tuple[str, Callable[[tuple[str, ...]], Any]]],
    list[tuple[str, Callable[[tuple[str, ...]], Any]]],
]:
    """Compiled declared void rules, for callers that audit many cells.

    Compile once per scan and pass the result to :func:`void_refusal`;
    recompiling per cell is quadratic in the number of constraints.
    """
    return _compiled_void_constraints()


@lru_cache(maxsize=1)
def _compiled_void_rules_cached() -> tuple[
    list[tuple[str, Callable[[tuple[str, ...]], Any]]],
    list[tuple[str, Callable[[tuple[str, ...]], Any]]],
]:
    """The compiled void rules, built once for per-cell refusal checks."""
    return _compiled_void_constraints()


def void_refusal(
    rules: tuple[
        list[tuple[str, Callable[[tuple[str, ...]], Any]]],
        list[tuple[str, Callable[[tuple[str, ...]], Any]]],
    ],
    coordinate: Coordinate,
    task: str,
) -> str | None:
    """Name the declared void rule this coordinate violates, else ``None``.

    Audit entry point for breadth gates: a measured cell on a combination a
    rule now refuses cannot count as breadth, even if it was recorded before
    the rule landed.
    """
    indep, dep = rules
    values = (
        coordinate.substrate,
        coordinate.geometry,
        coordinate.dynamics,
        coordinate.plasticity,
        coordinate.credit,
        coordinate.update,
    )
    return _void_rejection(indep, dep, values, task)


def _void_cache_key(coordinate: Coordinate, task: str) -> tuple[str, ...]:
    """The structural selection plus the task it was refused for.

    The task belongs in the key because two of the reductions are
    task-conditional: a task-reading void constraint, the geometry × shape
    rule, and the target-lane rule. A key without it would cache
    ``causal_transformer`` as void for every task after refusing it on one
    (measured 2026-11-14 while adding the target lane: the class-only rows are
    refused on `diabetes` and must stay selectable on `iris`).
    """
    return (
        coordinate.substrate,
        coordinate.geometry,
        coordinate.dynamics,
        coordinate.plasticity,
        coordinate.credit,
        coordinate.update,
        task,
    )


def _is_geometry_task_compatible(
    geometry: str, task_shape: TaskShape, task_id: str | None = None
) -> bool:
    """The declared geometry × task-shape rule (one table, four branches).

    Measured 2026-11-13 (TODO91 S6): a declared-void-passing cell can still die
    on the task's own shape. This function is the single place that rule lives,
    so the planner refuses the cell with a named reason instead of training a
    defect.

    Args:
        geometry: Runtime geometry coordinate.
        task_shape: The task's declared input shape and output width.
        task_id: Task identity, for the domain-exclusive branches.

    Returns:
        Whether the geometry can consume this task's input and readout layout.
    """
    rank = len(task_shape.input_shape or ())
    domain = _task_domain(task_id)

    # A graph task's sample is a node set plus edge_index; only the graph
    # geometry consumes it. A non-graph task supplies no edge_index, so the
    # graph geometry has nothing to route.
    if domain == "graph" or geometry == "graph":
        return domain == "graph" and geometry == "graph"

    # conv unfolds a 2-D/3-D grid: a flat feature vector has no grid to
    # unfold. Measured 2026-12-10: cora's 2708x1433 input died in unfold;
    # a flat char_ngram/cartpole input died in the first flatten. NCA and
    # spatial_lattice are not in this branch: both builders consume a flat
    # vector by construction (nca reshapes it onto its grid, a spatial
    # lattice projects any input width onto its sites), measured
    # 2026-12-12 (TODO136 C5: both train bypassed on xor/char_ngram while
    # conv dies in training on the same tasks).
    if geometry == "conv":
        return rank >= 3

    # The token lane is a property of both sides: the task declares token ids
    # and a per-token target, and the geometry declares that it reads them.
    # Any other pairing dies on a dtype cast or a target broadcast (measured:
    # tiny_shakespeare/feedforward and char_ngram/causal_transformer).
    if not _is_token_lane_compatible(geometry, task_shape):
        return False

    # A time-major loader emits ``(time, batch, features)``; only a geometry
    # that owns the time axis unrolls it. Every other geometry reshapes the
    # leading axis into features and dies inside its first Linear (measured:
    # 12x640 into a 10-wide input).
    if task_shape.batch_layout == "time_major":
        return geometry == "recurrent"

    return True


def _task_domain(task_id: str | None) -> str | None:
    """A task's declared domain, or ``None`` when the id is unknown."""
    if task_id is None:
        return None
    from computronium.experiment.registry.task_registry import get_task_registry

    task_spec = get_task_registry().get(task_id)
    return None if task_spec is None else task_spec.domain.value


TARGET_LANE_RULE: Final = "class-index primitive on a continuous-target task"
BATCH_LAYOUT_RULE: Final = "credit × task batch-layout disagreement"
GEOMETRY_TASK_RULE: Final = "geometry × task shape disagreement"
TOKEN_LANE_RULE: Final = (  # ruff: ignore[hardcoded-password-string] - a rule name, not a credential
    "geometry × task token-lane disagreement"
)
TOKEN_CAPABILITY_RULE: Final = "primitive × task token-lane incapability"


def _reads_tokens(geometry: str) -> bool:
    """Whether the geometry row declares the token contract (``reads_tokens``)."""
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis

    return AXES_REGISTRIES[StructuralAxis.GEOMETRY][geometry].reads_tokens


def _is_token_lane_compatible(geometry: str, task_shape: TaskShape) -> bool:
    """Whether the geometry can read this task's token lane.

    ``TaskShape.token_lane`` means the loader emits token ids and one label
    per token, so only a geometry that declares ``reads_tokens`` can consume
    it. The reverse also fails: a token geometry folds the sequence into its
    readout, so a per-row task's target cannot broadcast — except vision
    patch mode (a rank >= 3 input), which the token geometry reads as pixels.
    """
    reads = _reads_tokens(geometry)
    if task_shape.token_lane:
        return reads
    return not reads or len(task_shape.input_shape) >= 3


def _token_lane_rule(coordinate: Coordinate, task_shape: TaskShape) -> str | None:
    """The token-lane rule a six-axis coordinate violates, else ``None``."""
    if _is_token_lane_compatible(coordinate.geometry, task_shape):
        return None
    return f"{TOKEN_LANE_RULE}: geometry={coordinate.geometry}"


def _token_capability_rule(coordinate: Coordinate, task_shape: TaskShape) -> str | None:
    """The token-lane incapability a row declares on this task, else ``None``.

    A token-lane task's ``x`` is discrete ids; a row that declares
    ``token_capable=False`` reads that input and casts it at its first
    float-only op (measured: seven primitives on tiny_shakespeare). The
    geometry's contract is ``reads_tokens`` and is checked first; this rule
    names the other five axes.
    """
    if not task_shape.token_lane:
        return None
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis

    for axis in StructuralAxis:
        name = getattr(coordinate, axis.value)
        if not AXES_REGISTRIES[axis][name].token_capable:
            return f"{TOKEN_CAPABILITY_RULE}: {axis.value}={name}"
    return None


def _is_batch_layout_compatible(axis: str, name: str, batch_layout: str) -> bool:
    """Whether an axis row reads the task's batch layout.

    A time-major task's ``(time, batch, features)`` batch sets the geometry's
    time axis from a credit that declares ``requires_sequence``; any other credit
    declares a flat batch, so the geometry unrolls a 2-D input and the cell
    dies. A flat task's loader gives ``(batch, features)``, so a sequence
    credit expects an axis that is not there. Both directions are refused
    here, by name, instead of inside the cell.
    """
    if axis != "credit":
        return True
    from computronium.core.system_trainer.spec import sequence_credit

    return sequence_credit(name) == (batch_layout == "time_major")


def _is_target_lane_compatible(axis: str, name: str, target_kind: str) -> bool:
    """Whether an axis row can read the task's target kind.

    An ``AxisSpec`` declares ``target_kind``; a ``class_index`` row's mechanism
    is written over one-hot targets, so a continuous-target task is refused
    here rather than discovered as a runtime error inside the law (measured
    2026-11-14: nine regression cells across three such rows — TODO91 §8).
    """
    if target_kind == "class_index":
        return True
    from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis

    return AXES_REGISTRIES[StructuralAxis[axis.upper()]][name].target_kind == "any"


def routing_compatible_credits() -> frozenset[str]:
    """Credits compatible with routing geometry.

    Routing geometry supports credits that do not require a dense Linear stack
    (unlike LOCAL_STACK_CREDITS). The surrogate credit is the canonical pairing
    (it differentiates the hard top-k gate), but gradient, random_projections,
    target_inversion, and temporal credits also work.
    """
    from computronium.ontology.system import LOCAL_STACK_CREDITS

    all_credits = {
        "gradient",
        "backprop",
        "random_projections",
        "local_goodness",
        "local_contrastive",
        "target_inversion",
        "homeostatic",
        "pepita",
        "hybrid",
        "pc_alm",
        "forward_tangent",
        "score_function",
        "zeroth_order",
        "surrogate",
        "local_supervision",
        "eligibility_prop",
        "unbiased_rtrl",
        "rtrl_reference",
        "thermodynamic_contrast",
        "temporal_trace",
    }
    # Exclude credits that require feedforward geometry (LOCAL_STACK_CREDITS)
    # and credits with specific dynamics requirements incompatible with routing
    excluded = LOCAL_STACK_CREDITS | {"hybrid", "pc_alm", "thermodynamic_contrast"}
    return frozenset(all_credits - excluded)


def _target_lane_rule(coordinate: Coordinate, target_kind: str) -> str | None:
    """The target-lane rule a six-axis coordinate violates, else ``None``."""
    from computronium.experiment.schema.axis import StructuralAxis

    for axis in StructuralAxis:
        name = getattr(coordinate, axis.value)
        if not _is_target_lane_compatible(axis.value, name, target_kind):
            return f"{TARGET_LANE_RULE}: {axis.value}={name}"
    return None


def _batch_layout_rule(coordinate: Coordinate, batch_layout: str) -> str | None:
    """The batch-layout rule a six-axis coordinate violates, else ``None``."""
    from computronium.experiment.schema.axis import StructuralAxis

    for axis in StructuralAxis:
        name = getattr(coordinate, axis.value)
        if not _is_batch_layout_compatible(axis.value, name, batch_layout):
            return f"{BATCH_LAYOUT_RULE}: {axis.value}={name}"
    return None


def _structural_rejection(
    coordinate: Coordinate,
    task: str,
    indep: Sequence[tuple[str, Callable[[tuple[str, ...]], Any]]],
    dep: Sequence[tuple[str, Callable[[tuple[str, ...]], Any]]],
    *,
    void_cache: VoidCache | None,
    rejections: Counter[str] | None,
) -> str | None:
    """Why the six structural axes refuse this coordinate, else ``None``.

    ``(substrate, geometry, dynamics, plasticity, credit, update, task)``.
    The declared constraints are the only source: the two defense-in-depth
    copies that used to live here (substrate × dynamics, geometry × dynamics)
    were deleted in TODO91 S6, because they disagreed with the registry and
    silently dropped cells the registry admitted.
    """
    cache_hit = void_cache is not None and void_cache.is_known_void(coordinate, task)
    reason = "void cache" if cache_hit else None
    if reason is None:
        values = (
            coordinate.substrate,
            coordinate.geometry,
            coordinate.dynamics,
            coordinate.plasticity,
            coordinate.credit,
            coordinate.update,
        )
        reason = _void_rejection(indep, dep, values, task)
    if reason is None:
        return None
    if void_cache is not None:
        void_cache.record_void(coordinate, task)
    if rejections is not None:
        rejections[reason] += 1
    return reason


TASK_RULES: Final = (
    TOKEN_LANE_RULE,
    GEOMETRY_TASK_RULE,
    TARGET_LANE_RULE,
    BATCH_LAYOUT_RULE,
)


def task_refusal(
    coordinate: Coordinate, task_shape: TaskShape, task_id: str | None = None
) -> str | None:
    """The declared task-shape rule a box breaks, else ``None``.

    One home for the shape rules the planner applies to a coordinate, plus
    the declared void constraints (cross-axis compatibility, e.g. a
    surrogate credit off the routing geometry), so the composer refuses the
    same box the planner never proposes: a box that trains into a shape
    raise is not a measurement failure, it is a box the declared space
    already refuses (measured 2026-12-10: four conv and causal-transformer
    cells on flat tasks died inside the first batch; measured 2026-12-12:
    void-rule cells died in workers as ``illegal`` errors instead of
    refusing, TODO135 C2/C3).
    """
    token = _token_lane_rule(coordinate, task_shape)
    if token is not None:
        return token
    if not _is_geometry_task_compatible(coordinate.geometry, task_shape, task_id):
        return GEOMETRY_TASK_RULE
    lane = _target_lane_rule(coordinate, task_shape.target_kind)
    if lane is not None:
        return lane
    layout = _batch_layout_rule(coordinate, task_shape.batch_layout)
    if layout is not None:
        return layout
    if task_id is None:
        return None
    return void_refusal(_compiled_void_rules_cached(), coordinate, task_id)


class VoidCache:
    """Persists void combinations across experiment runs.

    A void entry is one six-axis selection *for one task* that is known to be
    invalid (a declared void constraint, the geometry × shape rule, or the
    target-lane rule). The task is part of the key: two of those rules are
    task-conditional, so a task-free key would drop a legal cell from every
    other task after one refusal. By caching these, we avoid re-evaluating
    them in future runs.

    The cache is persisted to a JSON file for durability across processes;
    entries written before the task was part of the key no longer match and are
    ignored (the safe direction — the cache refills). When no db_path is
    provided, the cache is in-memory only and not shared between instances
    (suitable for testing).
    """

    def __init__(self, db_path: str | None = None) -> None:
        self._db_path = db_path
        self._void_combos: set[tuple[str, ...]] = set()
        if db_path is not None:
            self._load()

    def _load(self) -> None:
        """Load void cache from disk."""
        if self._db_path is None:
            return
        import json
        from pathlib import Path

        path = Path(self._db_path)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self._void_combos = {tuple(k) for k in data.get("void_combos", [])}
            except json.JSONDecodeError, KeyError, TypeError:
                self._void_combos = set()

    def _save(self) -> None:
        """Save void cache to disk."""
        if self._db_path is None:
            return
        import json
        from pathlib import Path

        path = Path(self._db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"void_combos": [list(k) for k in self._void_combos]}
        path.write_text(json.dumps(data), encoding="utf-8")

    def is_known_void(self, coord: Coordinate, task: str) -> bool:
        """Check if a coordinate is a known void combination for this task."""
        return _void_cache_key(coord, task) in self._void_combos

    def record_void(self, coord: Coordinate, task: str) -> None:
        """Record a void combination for one task."""
        self._void_combos.add(_void_cache_key(coord, task))
        self._save()

    def get_void_count(self) -> int:
        """Get the number of known void combinations."""
        return len(self._void_combos)

    def clear(self) -> None:
        """Clear the void cache."""
        self._void_combos.clear()
        if self._db_path is not None:
            from pathlib import Path

            Path(self._db_path).unlink(missing_ok=True)


def get_void_cache(db_path: str | None = None) -> VoidCache:
    """Get a void cache instance.

    If db_path is provided, the cache is persisted to/loaded from that file.
    If db_path is None, an in-memory-only cache is returned (not shared between
    instances, suitable for testing).
    """
    return VoidCache(db_path)


def _search_space_cache_key(spec: RunSpec, tasks: Sequence[str] | None) -> tuple:
    """Create a cache key for search_space_from_spec."""
    # Key includes: selected primitives per axis, tasks, objectives
    axes_key = tuple(
        (axis.value, tuple(sorted(spec.selected_primitives(axis))))
        for axis in StructuralAxis
    )
    tasks_key = tuple(sorted(tasks or spec.task_names))
    objectives_key = tuple(sorted(spec.objectives))
    return (axes_key, tasks_key, objectives_key)


def _filter_axes_cache_key(
    axes_snapshot: list, spec: RunSpec, tasks: Sequence[str] | None = None
) -> tuple:
    """Create a cache key for _filter_axes_for_validity."""
    # Key includes: axis names per axis kind, ALL tasks (not just first)
    axes_key = tuple(
        tuple(sorted(s.name for s in axes_snapshot if s.axis_kind == axis))
        for axis in StructuralAxis
    )
    task_key = (
        tuple(sorted(tasks or spec.task_names)) if (tasks or spec.task_names) else ()
    )
    return (axes_key, task_key)


@dataclass(frozen=True, slots=True)
class SearchSpace:
    """The active space of one run: the primitives, objectives and tasks it may use.

    Built by :func:`search_space_from_spec`, so the snapshot is what the spec
    permits — not every registry row.
    """

    axes_snapshot: tuple[AxisSpec, ...]
    constraints: tuple[ConstraintSpec, ...]
    objectives: tuple[ObjectiveSpec, ...]
    tasks: tuple[str, ...]

    def primitives(self, axis: StructuralAxis | str) -> tuple[str, ...]:
        """The primitives this space offers on one structural axis."""
        if isinstance(axis, str):
            try:
                axis = StructuralAxis(axis)
            except ValueError:
                return ()
        return tuple(s.name for s in self.axes_snapshot if s.axis_kind is axis)


def search_space_from_spec(
    spec: RunSpec, *, tasks: Sequence[str] | None = None
) -> SearchSpace:
    """The run's active space, read from its spec and the registries.

    Args:
        spec: The validated run declaration.
        tasks: Task override; defaults to the spec's own task names.

    Returns:
        SearchSpace whose axes snapshot holds exactly the primitives the spec
        permits, and whose objectives are the ones it names (all, if it names
        none).
    """
    from computronium.experiment.schema.registries import (
        CONSTRAINTS_REGISTRY,
        OBJECTIVES_REGISTRY,
    )
    from computronium.experiment.schema.seed_registries import seed_all_registries

    # Ensure all registries are seeded (especially CONSTRAINTS_REGISTRY which isn't lazy)
    seed_all_registries()

    # Check cache
    cache_key = _search_space_cache_key(spec, tasks)
    if cache_key in _search_space_cache:
        return _search_space_cache[cache_key]

    axes_snapshot: list[AxisSpec] = []
    for axis in StructuralAxis:
        for name in spec.selected_primitives(axis):
            axis_spec = AXES_REGISTRIES[axis].get(name)
            if axis_spec is not None and axis_spec.available:
                axes_snapshot.append(axis_spec)

    # Pre-filter structural axes to only include primitives that participate
    # in at least one valid combination (avoids iterating 100k+ invalid combos)
    axes_snapshot = _filter_axes_for_validity(axes_snapshot, spec, tasks)

    objectives = tuple(
        OBJECTIVES_REGISTRY[name]
        for name in spec.objectives
        if name in OBJECTIVES_REGISTRY
    ) or tuple(OBJECTIVES_REGISTRY.values())

    space = SearchSpace(
        axes_snapshot=tuple(axes_snapshot),
        constraints=tuple(CONSTRAINTS_REGISTRY.values()),
        objectives=objectives,
        tasks=tuple(tasks or spec.task_names),
    )

    # Cache the result
    _search_space_cache[cache_key] = space
    return space


def _filter_axes_for_validity(  # ruff: ignore[complex-structure, too-many-statements]
    axes_snapshot: list[AxisSpec],
    spec: RunSpec,
    tasks: Sequence[str] | None = None,
) -> list[AxisSpec]:
    """Filter axis primitives to only those with at least one valid combination.

    Computes valid 6-tuples from all void constraints in CONSTRAINTS_REGISTRY,
    then derives per-axis valid primitives from the valid tuples.

    Uses compiled constraint functions for fast evaluation (~50x speedup over
    interpreter-based evaluation). Conservative: no primitive the exact path
    accepts may be dropped.

    User-specified axes (explicitly declared in the RunSpec) are preserved
    unfiltered — only profile-default axes are subject to validity filtering.
    This allows users to explore primitives that may not compose with the
    current selection; compose-time validation will refuse invalid combinations.
    """
    from itertools import product

    from computronium.experiment.schema.axis import StructuralAxis

    # Check cache
    cache_key = _filter_axes_cache_key(axes_snapshot, spec, tasks)
    if cache_key in _filter_axes_cache:
        cached = _filter_axes_cache[cache_key]
        valid_names_by_axis = {
            axis.value: set(cached[axis.value]) for axis in StructuralAxis
        }
        return [
            axis_spec
            for axis_spec in axes_snapshot
            if axis_spec.name
            in valid_names_by_axis.get(axis_spec.axis_kind.value, set())
            or not valid_names_by_axis.get(axis_spec.axis_kind.value)
        ]

    # Determine which axes are user-specified (explicitly declared in spec)
    user_specified_axes = {
        axis for axis in StructuralAxis if spec.selection(axis) is not None
    }

    # Group primitives by axis
    primitives_by_axis: dict[StructuralAxis, list[str]] = {}
    for axis_spec in axes_snapshot:
        primitives_by_axis.setdefault(axis_spec.axis_kind, []).append(axis_spec.name)

    # Get all void constraints that can be evaluated at search space time
    task_indep_fns, task_dep_fns = _compiled_void_constraints()

    # If no void constraints, keep all primitives
    if not task_indep_fns and not task_dep_fns:
        return axes_snapshot

    axes_order = list(StructuralAxis)
    axis_primitives = [primitives_by_axis.get(axis, []) for axis in axes_order]

    # Quick exit if any axis has no primitives
    if not all(axis_primitives):
        return axes_snapshot

    task_list = tasks or spec.task_names

    valid_tuples: set[tuple[str, ...]] = set()
    valid_by_axis = {axis: set() for axis in axes_order}

    for values in product(*axis_primitives):
        if any(not fn((*values, "")) for _name, fn in task_indep_fns):
            continue
        task_ok = any(
            all(fn((*values, task_name)) for _name, fn in task_dep_fns)
            for task_name in task_list
        )
        if task_ok:
            valid_tuples.add(values)
            for axis, name in zip(axes_order, values, strict=True):
                valid_by_axis[axis].add(name)

    _filter_axes_cache[cache_key] = {
        axis.value: list(names) for axis, names in valid_by_axis.items()
    }

    return [
        axis_spec
        for axis_spec in axes_snapshot
        if (
            # User-specified axes pass through unfiltered
            axis_spec.axis_kind in user_specified_axes
            or axis_spec.name in valid_by_axis.get(axis_spec.axis_kind, set())
            or not valid_by_axis.get(axis_spec.axis_kind)
        )
    ]


def _lerp(lo: float, hi: float, t: float) -> float:
    return lo + (hi - lo) * t


def narrow_domain(spec_domain: Domain, harvested: Domain, name: str) -> Domain:
    """Intersect a spec's domain with the harvested one.

    The harvested declaration is the primitive's truth; the spec may only
    narrow it. A spec asking for values the primitive does not declare is a
    typo, not a wider search.
    """
    if spec_domain.members is not None or harvested.members is not None:
        members = tuple(spec_domain.members or harvested.members or ())
        legal = set(harvested.members or members)
        illegal = [m for m in members if m not in legal]
        if illegal:
            msg = (
                f"hyperparameter {name!r} has no member(s) {illegal} in the "
                f"harvested domain {list(harvested.members or members)}"
            )
            raise ValueError(msg)
        return Domain(members=members)
    lo = max(float(spec_domain.lo), float(harvested.lo))  # type: ignore[arg-type]
    hi = min(float(spec_domain.hi), float(harvested.hi))  # type: ignore[arg-type]
    if lo >= hi:
        msg = (
            f"hyperparameter {name!r} domain "
            f"({spec_domain.lo}, {spec_domain.hi}) lies outside the harvested "
            f"domain ({harvested.lo}, {harvested.hi})"
        )
        raise ValueError(msg)
    return Domain(
        lo=lo,
        hi=hi,
        scale=(
            Scale.LOG
            if {spec_domain.scale, harvested.scale} == {Scale.LOG}
            else Scale.LINEAR
        ),
    )


def _ladder(
    domain: Domain, kind: AxisKind, steps: int = _SWEEP_STEPS
) -> tuple[Any, ...]:
    """Evenly spaced legal values across a domain, log-spaced when it declares LOG.

    A one-point ladder is its low bound: a declaration that sweeps one value
    still names a cell, and ``steps - 1`` as the spacing denominator would
    divide by zero instead.
    """
    if domain.members is not None:
        return tuple(domain.members[:steps])
    lo, hi = float(domain.lo), float(domain.hi)  # type: ignore[arg-type]
    fractions = [0.0] if steps < 2 else [i / (steps - 1) for i in range(steps)]
    if domain.scale is Scale.LOG:
        values = [10 ** _lerp(math.log10(lo), math.log10(hi), t) for t in fractions]
    else:
        values = [_lerp(lo, hi, t) for t in fractions]
    if kind is AxisKind.INTEGER:
        return tuple(dict.fromkeys(round(v) for v in values))
    return tuple(values)


def _max_hidden_dim(
    param_budget: int, input_dim: int, output_dim: int, num_layers: int = 1
) -> int:
    """Estimate maximum hidden_dim that fits within param_budget.

    For recurrent/feedforward geometry:
    - Parameters ≈ input_dim * hidden_dim + hidden_dim^2 * (num_layers - 1) + hidden_dim * output_dim + hidden_dim (bias)
    - Simplified: hidden_dim * (input_dim + hidden_dim * (num_layers - 1) + output_dim + 1) <= param_budget

    Args:
        param_budget: Maximum parameter count
        input_dim: Input dimension
        output_dim: Output dimension
        num_layers: Number of layers (default 1)

    Returns:
        Maximum hidden_dim that fits within budget
    """
    if param_budget <= 0:
        return 4096  # Unconstrained, use harvested domain max

    if num_layers <= 1:
        denom = input_dim + output_dim + 1
        return max(8, min(4096, param_budget // max(1, denom)))
    a = num_layers - 1
    b = input_dim + output_dim + 1
    c = param_budget
    # Positive root: (-b + sqrt(b^2 + 4ac)) / (2a)
    import math

    disc = b * b + 4 * a * c
    if disc < 0:
        return 8
    root = (-b + math.sqrt(disc)) / (2 * a)
    return max(8, min(4096, int(root)))


def _swept(
    spec: RunSpec, schema: HarvestedSchema, shape: ShapeResolver | None = None
) -> dict[str, tuple[Any, ...]]:
    """Every hyperparameter the spec narrowed, with its ladder of legal values.

    Keys are canonical ``"{axis}.{name}"``. Un-swept hyperparameters stay absent
    from the coordinate and are resolved by ``harvest_schema().active()`` at
    composition time, from prior and domain.
    """
    specs_by_key = schema.by_name()

    # Compute task shape for param_budget-aware domain narrowing
    task_shape = None
    if shape is not None and spec.task_names:
        task_shape = shape(spec.task_names[0])

    # Build effective domains, narrowing geometry.hidden_dim by param_budget
    effective_domains: dict[str, Domain] = dict(spec.hyperparameters)

    if (
        "geometry.hidden_dim" not in effective_domains
        and spec.param_budget > 0
        and task_shape is not None
    ):
        max_h = _max_hidden_dim(
            spec.param_budget, task_shape.input_dim, task_shape.output_dim
        )
        from computronium.experiment.schema.axis import Domain, Scale

        # The budget leaves no room above the floor: the axis is not narrowed,
        # and the budget stage names the overrun instead of a Domain(8, 8) crash.
        if max_h > 8:
            effective_domains["geometry.hidden_dim"] = Domain(
                lo=8, hi=max_h, scale=Scale.LOG
            )

    sweep_steps = getattr(spec, "sweep_steps", 5)
    return {
        key: _ladder(
            narrow_domain(domain, specs_by_key[key].domain, key),
            specs_by_key[key].axis_kind,
            steps=sweep_steps,
        )
        for key, domain in effective_domains.items()
    }


def _cell_params(
    coordinate: Coordinate,
    schema: HarvestedSchema,
    ladders: dict[str, tuple[Any, ...]],
    stride: int,
) -> dict[str, Any]:
    """The swept values this coordinate can actually use, by canonical key.

    A value is carried only when the coordinate's own selection both activates
    the hyperparameter and reads it: carrying it otherwise is dead config,
    which the harvest already refuses elsewhere. "Reads it" is asked of the one
    authority that declares it — ``ActiveSpace.for_axis`` over
    ``AxisSpec.accepted_params`` — which composition reads the same way, so a
    carried value is exactly one composition applies.
    """
    active = schema.active(coordinate)
    by_key = {f"{spec.axis_name}.{spec.name}": spec for spec in schema.hyperparameters}
    usable: dict[str, Any] = {}
    for key, ladder in ladders.items():
        spec = by_key[key]
        axis = StructuralAxis(spec.axis_name)
        if spec.name not in active.for_axis(axis, getattr(coordinate, axis.value)):
            continue
        usable[key] = ladder[stride % len(ladder)]
    return usable


# Module-level cache for _compose_rejection results (None = composable)
_composable_cache: dict[tuple, str | None] = {}


def _compose_rejection(
    coordinate: Coordinate,
    task: str,
    shape: ShapeResolver,
    param_budget: int,
    *,
    dry_run: bool = True,
) -> str | None:
    """Why the cell's configs do not compose and validate, or ``None`` if legal.

    Legality is asked of the one mechanism that owns it —
    ``SystemConfig.validate``, reached through ``compose_configs`` — rather than
    re-declared here as availability predicates, which would be a second source
    of truth for the same rules. A cell that cannot compose is not a cheap
    failure to discover after a training run. The reason travels to the dry-run
    preview, where "0 cells" without a cause is an unanswerable result.

    ``param_budget`` is the schedule's ceiling, so the space screens a cell at
    the size the evaluator will train it; a space that screens a small cell
    and a large one is the two-channel defect D5 named.

    ``dry_run=False`` answers the static question alone: composition and
    validation, not the one-step trainability gate. A caller that runs its own
    step (rung 0) does not pay the gate twice.

    Uses a module-level cache since the same (coordinate, task, param_budget)
    combinations are checked repeatedly during search space traversal.

    The cache key includes hyperparameters that affect validity checks in
    SystemConfig.validate(): hidden_dim, num_layers, max_steps, beta, residual.
    """
    from computronium.experiment.kernel.compose import (
        _dry_run_trainable,
        compose_configs,
        geometry_param_count,
    )
    from computronium.experiment.kernel.evaluate import _task

    validity_params = tuple(
        sorted(
            (k, v)
            for k, v in coordinate.params.items()
            if k.split(".", 1)[-1]
            in {"hidden_dim", "num_layers", "max_steps", "beta", "residual"}
        )
    )
    cache_key = (
        coordinate.substrate,
        coordinate.geometry,
        coordinate.dynamics,
        coordinate.plasticity,
        coordinate.credit,
        coordinate.update,
        task,
        param_budget,
        dry_run,
        validity_params,
    )

    if cache_key in _composable_cache:
        return _composable_cache[cache_key]

    task_shape = shape(task)
    # Get task instance for graph edge_index extraction (cached)
    task_instance = _task(task, "cpu")

    # Extract geometry-specific params from coordinate.params (e.g., geometry.patch_size)
    geometry_explicit = {
        k.split(".", 1)[1]: v
        for k, v in coordinate.params.items()
        if k.startswith("geometry.")
    }

    try:
        config = compose_configs(
            coordinate=coordinate,
            geometry=geometry_explicit,
            input_shape=task_shape.input_shape,
            output_dim=task_shape.output_dim,
            param_budget=param_budget,
            task=task_instance,
        )
    except (ValueError, TypeError, KeyError) as exc:
        reason = f"compose {type(exc).__name__}: {exc}"
        _composable_cache[cache_key] = reason
        return reason

    # The same R25 fairness rule the evaluator's gate applies, asked here so a
    # cell that cannot honour its ceiling is never proposed: a cell that cannot
    # fit is discovered by training, which is the expensive way to find out.
    if param_budget > 0 and geometry_param_count(config.geometry) > param_budget * (
        1 + PARAM_BUDGET_TOLERANCE
    ):
        reason = f"param budget {param_budget} exceeded"
        _composable_cache[cache_key] = reason
        return reason

    # Dry-run gate: verify the cell can actually train (catches detached graphs,
    # FA contract failures, no-gradient-reached, etc.)
    # Run unconditionally - default param_budget=0 must not disable the gate.
    if dry_run:
        dry_ok, dry_reason = _dry_run_trainable(
            coordinate=coordinate,
            geometry=geometry_explicit,
            input_shape=task_shape.input_shape,
            output_dim=task_shape.output_dim,
            param_budget=param_budget,
            task=task_instance,
        )
        if not dry_ok:
            reason = f"dry-run gate: {dry_reason}"
            _composable_cache[cache_key] = reason
            return reason

    _composable_cache[cache_key] = None
    return None


def _composable(
    coordinate: Coordinate, task: str, shape: ShapeResolver, param_budget: int
) -> bool:
    """Whether the cell's configs compose and validate for this task's shape."""
    return _compose_rejection(coordinate, task, shape, param_budget) is None


def schedule_for(
    spec: RunSpec,
    task: str,
    fidelity: str,
) -> Schedule:
    """Create a Schedule from spec for a given task and fidelity.

    Precedence (highest first):
    1. Explicit spec.n_seeds / spec.epochs (CLI set them)
    2. spec.fidelity_seeds[fidelity] / spec.fidelity_epochs[fidelity]
    3. Ladder defaults: L0=1/1, L1=3/5, L2=5/20
    """
    fidelity_seeds = spec.fidelity_seeds or {}
    fidelity_epochs = spec.fidelity_epochs or {}

    # Ladder defaults
    ladder_seeds = {"L0": 1, "L1": 3, "L2": 5}
    ladder_epochs = {"L0": 1, "L1": 5, "L2": 20}

    # n_seeds: explicit > fidelity > ladder. ``None`` means "follow the
    # ladder"; an explicit 1 is a literal and must survive — treating it as
    # unset is how ``--n-seeds 1`` ran the L1 ladder's 3 seeds instead.
    if spec.n_seeds is not None:
        n_seeds = spec.n_seeds
    elif fidelity in fidelity_seeds:
        n_seeds = fidelity_seeds[fidelity]
    else:
        n_seeds = ladder_seeds.get(fidelity, 1)

    # epochs: explicit > fidelity > ladder (same rule)
    if spec.epochs is not None:
        epochs = spec.epochs
    elif fidelity in fidelity_epochs:
        epochs = fidelity_epochs[fidelity]
    else:
        epochs = ladder_epochs.get(fidelity, 1)

    return Schedule(
        fidelity=fidelity,
        seed=spec.seed,
        n_seeds=n_seeds,
        epochs=epochs,
        batch_limit=spec.batch_limit,
        budget_id=f"{fidelity}_initial",
        task_id=task,
        param_budget=spec.param_budget,
        device=spec.device,
        deterministic=spec.deterministic,
        num_workers=spec.num_workers,
        precision=spec.precision,  # type: ignore[arg-type]
        checkpoint_every_n=spec.checkpoint_every_n,
        early_stopping_patience=spec.early_stopping_patience,
    )


def _schedule(spec: RunSpec, task: str) -> Schedule:
    """The cell's schedule, from the spec rather than from a literal.

    Deprecated: use schedule_for(spec, task, spec.fidelity) instead.
    """
    return schedule_for(spec, task, spec.fidelity)


def declared_cell_count(spec: RunSpec, space: SearchSpace) -> int:
    """How many cells the spec declares, before legality or budget filter it.

    A consumer that wants a bounded window of the space needs this to stride
    it: the head of a factorial is one setting of its outer axes, so a prefix
    is not a sample of the space, it is a corner of it.
    """
    per_axis = [len(space.primitives(axis)) for axis in AXIS_KIND_ORDER]
    if not space.tasks or not all(per_axis):
        return 0
    ladders = _swept(spec, harvest_schema(), None)
    steps = max((len(ladder) for ladder in ladders.values()), default=1)
    return math.prod(per_axis) * len(space.tasks) * steps


def _decode_index(index: int, radices: Sequence[int]) -> tuple[int, ...]:
    """Mixed-radix decode; the last radix varies fastest."""
    digits = [0] * len(radices)
    for i in range(len(radices) - 1, -1, -1):
        digits[i] = index % radices[i]
        index //= radices[i]
    return tuple(digits)


_GOLDEN: Final = 0.6180339887498949


def _diverse_permutation(total: int, seed: int) -> tuple[int, int]:
    """An affine bijection ``k -> (a*k + b) mod total`` spread by the golden ratio.

    ``a`` is coprime to ``total`` (so the map visits every index exactly once)
    and near ``total * phi`` (so consecutive k land far apart in the space).
    This replaces a row-major Cartesian sweep, whose first ~124k cells were all
    illegal for ``production-map`` because the slowest axis (geometry) locked
    into the non-layered values while dynamics cycled. A golden-spaced walk
    samples all axes at once and reaches legal cells within the first handful.

    ``b`` is a seeded offset so two seeds traverse the same space differently.

    Returns:
        ``(a, b)`` with ``gcd(a, total) == 1``.
    """
    if total <= 1:
        return 1, 0
    b = (seed * 2654435761) % total
    a = max(1, int(total * _GOLDEN))
    while math.gcd(a, total) != 1:
        a += 1
        if a >= total:
            a = 1
    return a, b


def _reference_walk(
    spec: RunSpec, space: SearchSpace, shape: ShapeResolver | None
) -> Iterator[tuple[Coordinate, str]]:
    """The declared reference box and its one-axis moves (TODO124 R2).

    A factorial walk varies several axes per cell, so at one seed no two cells
    differ in a single axis and the surface finds no matched pair (2026-12-07:
    30 PASS cells, 7 seeds shared by two or more boxes, 0 pairs). The star
    spends one cell at the reference and then moves one axis per cell from it,
    so every treatment cell is a pair the surface can read. The params are the
    base box's: a sweep would move a hyperparameter with the axis, and the
    effect would be two knobs at once.

    A reference the run's space refuses yields the grid alone: the space is what
    the run may spend, and a box outside it is not a cell.
    """
    reference = spec.reference
    if not reference:
        return
    if any(
        reference[axis.value] not in space.primitives(axis) for axis in AXIS_KIND_ORDER
    ):
        return
    for task in space.tasks:
        task_shape = shape(task) if shape is not None else None
        for selection in _star_selections(space, reference):
            params = _params_for(selection, task_id=task, shape=task_shape)
            yield Coordinate(**selection, params=params), task


def _star_selections(
    space: SearchSpace, reference: Mapping[str, str]
) -> Iterator[dict[str, str]]:
    """The reference box, then one axis moved per selection, in registry order."""
    yield dict(reference)
    for axis in AXIS_KIND_ORDER:
        for primitive in space.primitives(axis):
            if primitive == reference[axis.value]:
                continue
            yield {**reference, axis.value: primitive}


def _walk(
    spec: RunSpec, space: SearchSpace, shape: ShapeResolver | None = None
) -> Iterator[tuple[Coordinate, str]]:
    """Every cell the spec declares, as ``(coordinate, task)``, in diverse order.

    The space is a mixed-radix hypergrid (one radix per axis, plus task and
    sweep-step). It is traversed by a seeded affine permutation rather than a
    row-major product, so early cells vary every axis at once — a diverse,
    unbiased sample of the ontology rather than a corner of it. Each cell is
    still visited exactly once, so the traversal remains a complete enumeration.

    Yields:
        ``(coordinate, task)`` for every cell the spec declares.
    """
    per_axis = [space.primitives(axis) for axis in AXIS_KIND_ORDER]
    if not space.tasks or not all(per_axis):
        return
    schema = harvest_schema()
    ladders = _swept(spec, schema, shape)
    tasks = space.tasks
    steps = max((len(ladder) for ladder in ladders.values()), default=1)

    radices = [len(values) for values in per_axis] + [len(tasks), steps]
    total = math.prod(radices)
    a, b = _diverse_permutation(total, spec.seed)
    axis_count = len(AXIS_KIND_ORDER)

    for k in range(total):
        digits = _decode_index((a * k + b) % total, radices)
        selection = {
            axis.value: per_axis[i][digits[i]] for i, axis in enumerate(AXIS_KIND_ORDER)
        }
        task = tasks[digits[axis_count]]
        step = digits[axis_count + 1]
        params = _candidate_params(selection, task, schema, ladders, step, shape)
        yield Coordinate(**selection, params=params), task


def _task_spatial(shape: TaskShape | None) -> tuple[int, tuple[int, int]] | None:
    """A task's channel count and pixel grid, or ``None`` when it declares none.

    The task's shape is the one source of these facts (``channel_count`` and
    ``spatial_extent`` read it); a base box contributes axes, never another
    task's extent (TODO104 A10).
    """
    from computronium.experiment.kernel._geometry_builders import (
        channel_count,
        spatial_extent,
    )

    if shape is None or not shape.input_shape or len(shape.input_shape) < 2:
        return None
    return channel_count(shape.input_shape), spatial_extent(shape.input_shape)


def _apply_task_spatial(
    params: dict[str, Any], geometry: str, shape: TaskShape | None
) -> dict[str, Any]:
    """Override the base box's pixel grid with the task's own.

    A base box describes its own task (vision is mnist); a usps cell must carry
    usps' 16x16 grid, not the base box's 28x28 (TODO104 A10).
    """
    spatial = _task_spatial(shape)
    if spatial is None:
        return params
    channels, extent = spatial
    params["geometry.input_hw"] = extent
    params["geometry.in_channels"] = channels
    match geometry:
        case "causal_transformer":
            params["geometry.image_hw"] = extent
        case "nca":
            params["geometry.grid_hw"] = extent
            params["geometry.channels"] = channels
        case "spatial_lattice":
            # The extent is (depth, height, width); a 2-D task declares none.
            if shape is not None and len(shape.input_shape) >= 3:
                params["geometry.lattice_dims"] = tuple(
                    int(v) for v in shape.input_shape[-3:]
                )
    return params


#: The hidden width every walk's base box starts at, and its depth.
P0_HIDDEN_DIM = 64
P0_DEPTH = 2
#: The axes a base-box key may be prefixed by.
_PARAM_AXES: Final = frozenset(axis.value for axis in StructuralAxis)


def _params_for(
    axes: Mapping[str, str],
    task_id: str | None = None,
    shape: TaskShape | None = None,
) -> dict[str, Any]:
    """The structural params a coordinate needs to compose for its task.

    The walk composes through this, so a cell it yields is a cell the screen
    can write (TODO119 T2: a record that omitted ``update.lr`` and
    ``geometry.depth`` had a key the cell never had). Every default is declared
    once, by the axis that reads it; the task contributes its own pixel grid
    and nothing else's (TODO104 A10).

    The archived ``sec_loop`` held this plus a per-family base-box table; the
    table went with the SEC loop, so the defaults below are the one declaration
    of a family base.
    """
    params: dict[str, Any] = {
        key: value
        for key, value in axes.items()
        if isinstance(key, str) and "." in key and key.partition(".")[0] in _PARAM_AXES
    }
    params.setdefault("update.step_size", 0.01)
    geometry = axes["geometry"]
    # A task's pixel grid is the task's own (TODO104 A10): a usps cell must
    # not inherit its family's base box (mnist) at 28x28.
    params = _apply_task_spatial(params, geometry, shape)
    params.update(_geometry_defaults(geometry, params))
    params.update(_dynamics_defaults(axes["dynamics"]))
    if axes["credit"] in _FEEDBACK_SCALED_CREDITS:
        params["credit.feedback_scale"] = 0.01
    return _readable_geometry_keys(params, geometry)


#: The credits that read a feedback scale; the composer's own declaration.
_FEEDBACK_SCALED_CREDITS: Final = frozenset({
    "local_supervision",
    "local_goodness",
    "local_contrastive",
    "thermodynamic_contrast",
    "random_projections",
    "target_inversion",
    "pepita",
    "pc_alm",
    "forward_tangent",
    "score_function",
    "zeroth_order",
    "surrogate",
})


def _geometry_defaults(geometry: str, params: Mapping[str, Any]) -> dict[str, Any]:
    """The geometry's own structural defaults, at the P0 box."""
    if geometry == "causal_transformer":
        # The factory names are the composer's names for three of them, and
        # ``vocab_size`` is the task's output_dim, never a geometry key.
        renamed = {
            "geometry.hidden_dim": params.get("geometry.d_model"),
            "geometry.num_layers": params.get("geometry.n_layers"),
            "geometry.num_heads": params.get("geometry.n_heads"),
        }
        return {key: value for key, value in renamed.items() if value is not None}
    if geometry in {
        "feedforward",
        "recurrent",
        "graph",
        "causal_transformer",
        "attention",
    }:
        return {
            "geometry.hidden_dim": params.get("geometry.hidden_dim", P0_HIDDEN_DIM),
            "geometry.num_layers": params.get("geometry.num_layers", P0_DEPTH),
        }
    if geometry in {"tile", "tile_mesh"}:
        return {"geometry.neurons_per_tile": 8, "geometry.tiles_per_layer": 2}
    if geometry == "routing":
        return {
            "geometry.hidden_dim": P0_HIDDEN_DIM,
            "geometry.depth": P0_DEPTH,
            "geometry.num_experts": 8,
            "geometry.top_k": 2,
        }
    # A graph topology's connectivity is the task's data (TODO104 B5): the
    # builder refuses a cell that declares no edge_index, so none is invented.
    return {}


def _dynamics_defaults(dynamics: str) -> dict[str, Any]:
    """The settling dynamics' own step schedule."""
    if dynamics in {
        "energy_minimization",
        "predictive_settling",
        "error_predictive_coding",
        "pc_alm",
    }:
        return {"dynamics.max_steps": 10, "dynamics.step_size": 0.1}
    if dynamics == "spike_integration":
        return {"dynamics.tau": 20.0, "dynamics.dt": 1.0}
    if dynamics == "diffusion":
        return {"dynamics.step_size": 0.01, "dynamics.num_steps": 10}
    return {}


def _readable_geometry_keys(params: Mapping[str, Any], geometry: str) -> dict[str, Any]:
    """Drop the geometry keys this topology cannot read.

    The composer's vocabulary is the one source: a base box may carry a key
    another topology cannot (vision's ``input_hw`` on feedforward), and passing
    it is the composer's "unknown geometry keys" refusal.
    """
    from computronium.experiment.schema.geometry_keys import allowed_geometry_keys

    allowed = allowed_geometry_keys(geometry)
    return {
        key: value
        for key, value in params.items()
        if not key.startswith("geometry.") or key.partition(".")[2] in allowed
    }


def _candidate_params(
    selection: dict[str, str],
    task: str,
    schema: HarvestedSchema,
    ladders: dict[str, tuple[Any, ...]],
    step: int,
    shape: ShapeResolver | None,
) -> dict[str, Any]:
    """The params a candidate cell runs at: the base box overlaid by its sweep.

    The family base box is the one source of a cell's unswept params; the
    screen composes through it, so the walk must too, or a candidate is a cell
    the screen never wrote (TODO119 T2: a run's record omitted ``update.lr``
    and ``geometry.depth``, so its cell key differed from the cell's).
    """
    swept = _cell_params(Coordinate(**selection, params={}), schema, ladders, step)
    base = _params_for(
        selection, task_id=task, shape=shape(task) if shape is not None else None
    )
    return {**base, **swept}


def iter_candidates(  # ruff: ignore[complex-structure]
    spec: RunSpec,
    search_space: SearchSpace,
    *,
    deadline=None,  # Deadline | None
    cost_model=None,  # CostModel | None
    shape: ShapeResolver | None = None,
    max_scan: int | None = None,
    check_composable: bool = True,
    offset: int = 0,
    page_size: int = _PAGE_SIZE,
    use_void_cache: bool = True,
    rejections: Counter[str] | None = None,
) -> Iterator[tuple[Coordinate, Schedule]]:
    """Walk the harvested schema under the spec, yielding legal cells.

    The active space is computed, never tabulated: each axis offers the
    primitives the spec permits, the harvested availability predicates decide
    which hyperparameters a selection can use, and the spec's own domains are
    swept, as a Cartesian product over the axes rather than a diagonal.

    Supports paging via ``offset`` and ``page_size`` for unbounded traversal.

    Args:
        spec: The run declaration; names the task, fidelity, seed plan and the
            hyperparameters to sweep.
        search_space: The run's active space.
        deadline: Optional hard deadline; if soft-expired, no cells are yielded.
        cost_model: Optional cost model (not used in deadline system).
        shape: Resolves a task's ``(input_dim, output_dim)``. When given, a
            cell whose configs cannot compose or validate for that shape is
            skipped instead of proposed.
        max_scan: Stop after this many candidates *examined*, not yielded. A
            caller that prices or samples a factorial — where the illegal
            candidates are the expensive majority — bounds the examination; a
            caller that walks the space for what it can measure leaves it
            ``None`` and takes the module's page size.
        check_composable: If True (default), verify that configs compose and
            validate via ``_composable``. If False, skip this check for faster
            candidate generation (validation will happen at Gate/Compose
            stages).
        offset: Number of candidates to skip before yielding (for paging).
        page_size: Maximum candidates to examine per page (default 50k).
        use_void_cache: Whether to use the persistent void cache (default True).
            Disable for tests that need a clean search space.
        rejections: Optional counter that tallies why candidates were
            skipped, keyed by cause. A run that yields nothing can then
            say why instead of reporting an empty plan.

    Yields:
        ``(coordinate, schedule)`` pairs, in a deterministic order.
    """
    task_indep_fns, task_dep_fns = _compiled_void_constraints()

    # Get void cache for this run (persisted across runs)
    void_cache = get_void_cache() if use_void_cache else None

    seen: set[str] = set()
    scanned = 0
    cells = chain(
        _reference_walk(spec, search_space, shape),
        _walk(spec, search_space, shape),
    )
    for coordinate, task in cells:
        if deadline is not None and deadline.soft_expired():
            return
        scanned += 1
        if scanned <= offset:
            continue
        if scanned > offset + (max_scan if max_scan is not None else page_size):
            return
        schedule = _schedule(spec, task)
        if coordinate.measurement_key(schedule) in seen:
            continue
        seen.add(coordinate.measurement_key(schedule))

        rejection = _structural_rejection(
            coordinate,
            task,
            task_indep_fns,
            task_dep_fns,
            void_cache=void_cache if use_void_cache else None,
            rejections=rejections,
        )
        if rejection is not None:
            continue

        # The declared task-shape rules: the same four the composer refuses.
        if shape is not None:
            refusal = task_refusal(coordinate, shape(task), schedule.task_id)
            if refusal is not None:
                if use_void_cache and void_cache:
                    void_cache.record_void(coordinate, schedule.task_id)
                if rejections is not None:
                    rejections[refusal] += 1
                continue

        if check_composable and shape is not None:
            rejection = _compose_rejection(
                coordinate, schedule.task_id, shape, schedule.param_budget
            )
            if rejection is not None:
                if rejections is not None:
                    rejections[rejection] += 1
                continue
        if deadline is not None and deadline.soft_expired():
            return
        yield coordinate, schedule


def generate_candidates(
    spec: RunSpec,
    search_space: SearchSpace,
    *,
    deadline=None,
    cost_model=None,
    shape: ShapeResolver | None = None,
    limit: int = 10,
    use_void_cache: bool = True,
    rejections: Counter[str] | None = None,
) -> list[tuple[Coordinate, Schedule]]:
    """The first ``limit`` cells of :func:`iter_candidates`."""
    stream = iter_candidates(
        spec,
        search_space,
        deadline=deadline,
        cost_model=cost_model,
        shape=shape,
        use_void_cache=use_void_cache,
        rejections=rejections,
    )
    return list(islice(stream, limit))


__all__ = [
    "SearchSpace",
    "ShapeResolver",
    "VoidCache",
    "compiled_void_rules",
    "declared_cell_count",
    "generate_candidates",
    "get_void_cache",
    "iter_candidates",
    "narrow_domain",
    "search_space_from_spec",
    "task_refusal",
    "void_refusal",
]
