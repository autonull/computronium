"""One release, applied to a node: ``git pull`` without a git server.

A release is content, not a commit: the coordinator sends the base tree
it saw, the target it built, the target tree, and the mailbox
``git format-patch --binary`` produced between them. The node proves the
content twice (``HEAD^{tree} == base_tree`` before, ``HEAD^{tree} ==
target_tree`` after) and applies the whole series or nothing: every
refusal rolls the checkout back to the pre-``am`` HEAD and re-syncs, so
the node keeps serving the code it had.

The update is the only place this repo applies code to a host, so the
gate is closed here: the token (in ``node.py``), the one-update/one-job
flag (the ``JobGate``), a clean tracked tree, the two trees, the size and
the patch count, the sync, and the smoke. ``uv sync`` targets
``UV_PROJECT_ENVIRONMENT=sys.prefix`` — the interpreter the restart
re-enters is the interpreter that was synced.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - argv only, never a shell
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NotRequired, Protocol, TypedDict

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from computronium.lab.node import NodeTarget

__all__ = [
    "MAX_BYTES",
    "MAX_PATCHES",
    "NodeOutcome",
    "Release",
    "Restart",
    "UpdateCoordinator",
    "UpdateError",
    "UpdatePlan",
    "UpdateRecord",
    "UpdateReport",
    "restart",
    "update_nodes",
]

#: The release bounds: a mailbox ``git am`` can read, and an HTTP body a
#: LAN can carry. The measured series (2026-12-10) is 1.31 MB, 20 files.
MAX_BYTES = 8 * 1024 * 1024
MAX_PATCHES = 200

#: How much of a failed stage's output the record keeps.
TAIL_BYTES = 4096

#: The committer identity ``git am`` uses: the author is preserved, the
#: tree is the proof, and the applied SHA is local to this node.
_IDENTITY = (
    "-c",
    "user.name=computronium",
    "-c",
    "user.email=node@computronium.invalid",
)

#: The pre-restart gate: a release whose own app cannot be built is
#: refused before the exec, so a broken release never takes a node down.
SMOKE = (
    "from pathlib import Path; import tempfile; "
    "from computronium.lab.node import NodeConfig, JobSupervisor, create_app; "
    "d = Path(tempfile.mkdtemp()); c = NodeConfig(host_id='smoke', root=d, "
    "store=d/'s.sqlite3', pilot=d/'p.json', report=d/'r.md', token='x'); "
    "create_app(c, JobSupervisor(c))"
)

_SHA = re.compile(r"^[0-9a-f]{40}$")

_GIT_TIMEOUT_S = 600.0
_SYNC_TIMEOUT_S = 1800.0
_SMOKE_TIMEOUT_S = 60.0
_RESTART_DELAY_S = 0.5


class NodeOutcome(TypedDict):
    """One node's result: its status, and the reason or the tree it names."""

    name: str
    status: str
    tree: NotRequired[str]
    detail: NotRequired[str]
    bytes: NotRequired[int]


class UpdateReport(TypedDict):
    """What one `comp update` did: the target and one outcome per node."""

    target: str
    target_tree: str
    nodes: list[NodeOutcome]


class UpdateError(RuntimeError):
    """One stage refused the release; the node is still serving."""

    def __init__(self, message: str, *, stage: str, status: int = 422) -> None:
        super().__init__(message)
        self.stage = stage
        self.status = status


class JobGate(Protocol):
    """What the update needs from the job supervisor: one slot, one lock."""

    def begin_update(self) -> None:
        """Take the node: ``JobActiveError`` if a job or an update holds it."""

    def end_update(self) -> None:
        """Give the node back: a job may start again."""


@dataclass(frozen=True, slots=True)
class UpdatePlan:
    """What a restart needs: the root, the checkout, and the argv to re-enter."""

    root: Path
    git_root: Path
    python: Path
    argv: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Release:
    """One release as the coordinator built it: content, bounded."""

    base_tree: str
    target: str
    target_tree: str
    patches: bytes

    def __post_init__(self) -> None:
        for name in ("base_tree", "target", "target_tree"):
            if not _SHA.match(getattr(self, name)):
                msg = f"{name} must be 40 lowercase hex, got {getattr(self, name)!r}"
                raise UpdateError(msg, stage="release")
        count = sum(
            1 for line in self.patches.splitlines() if line.startswith(b"From ")
        )
        if not count:
            msg = "the patches are not an mbox: no patch in the series"
            raise UpdateError(msg, stage="release")
        if count > MAX_PATCHES:
            msg = f"the series has {count} patches; the cap is {MAX_PATCHES}"
            raise UpdateError(msg, stage="release")
        if len(self.patches) > MAX_BYTES:
            msg = f"the series is {len(self.patches)} bytes; the cap is {MAX_BYTES}"
            raise UpdateError(msg, stage="release", status=413)


@dataclass(frozen=True, slots=True)
class UpdateRecord:
    """One attempt, append-only: the record is the evidence."""

    id: str
    state: str
    base_tree: str
    target: str
    target_tree: str
    pre_am: str
    stage: str
    detail: str = ""
    started: float = 0.0
    finished: float | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "state": self.state,
            "base_tree": self.base_tree,
            "target": self.target,
            "target_tree": self.target_tree,
            "pre_am": self.pre_am,
            "stage": self.stage,
            "detail": self.detail,
            "started": self.started,
            "finished": self.finished,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> UpdateRecord:
        return cls(
            id=str(data["id"]),
            state=str(data["state"]),
            base_tree=str(data["base_tree"]),
            target=str(data["target"]),
            target_tree=str(data["target_tree"]),
            pre_am=str(data["pre_am"]),
            stage=str(data["stage"]),
            detail=str(data.get("detail", "")),
            started=float(data.get("started", 0.0)),  # type: ignore[arg-type]
            finished=None if data.get("finished") is None else float(data["finished"]),  # type: ignore[arg-type]
        )


Restart = Callable[[], None]


def restart(argv: Sequence[str]) -> None:
    """Replace this process with the synced argv: no shell, no ssh, no git."""
    os.execv(argv[0], list(argv))  # ruff: ignore[start-process-with-no-shell] - the restart is the point


def _reenter(argv: Sequence[str]) -> Restart:
    """The default restart: this process, replaced by the synced argv."""
    return lambda: restart(argv)


def _tail(data: bytes) -> str:
    return data[-TAIL_BYTES:].decode("utf-8", errors="replace")


class UpdateCoordinator:
    """Apply one release at a time, records beside ``jobs/``, else keep serving."""

    def __init__(
        self,
        plan: UpdatePlan,
        gate: JobGate,
        *,
        restart: Restart | None = None,
    ) -> None:
        self._plan = plan
        self._gate = gate
        self._git = shutil.which("git")
        self._uv = shutil.which("uv")
        self._records = plan.root / "updates.jsonl"
        self._lock = threading.Lock()
        self._applying = False
        self._origin = self._head() or ""
        self._restart = restart or _reenter(plan.argv)
        self.recover()

    # -- the checkout -----------------------------------------------------

    @property
    def is_repo(self) -> bool:
        """Whether this node runs from a git checkout it can apply onto."""
        return (self._plan.git_root / ".git").exists()

    def reason(self) -> str | None:
        """Why updates are unavailable, or ``None`` when they are."""
        if not self.is_repo:
            return "not a git checkout"
        if self._git is None:
            return "git not found"
        if self._uv is None:
            return "uv not found"
        return None

    def _git_call(self, *args: str, stdin: bytes | None = None) -> bytes:
        if self._git is None:  # pragma: no cover - reason() refuses first
            raise UpdateError("git not found", stage="git", status=503)
        run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
            [self._git, "-C", str(self._plan.git_root), *_IDENTITY, *args],
            input=stdin,
            capture_output=True,
            check=False,
            timeout=_GIT_TIMEOUT_S,
        )
        if run.returncode != 0:
            msg = f"git {args[0]} failed: {_tail(run.stdout + run.stderr).strip()}"
            raise UpdateError(msg, stage="git")
        return run.stdout

    def _head(self) -> str | None:
        if not self.is_repo or self._git is None:
            return None
        with contextlib.suppress(UpdateError):
            return self._git_call("rev-parse", "HEAD").decode().strip()
        return None

    def _tree(self) -> str:
        return self._git_call("rev-parse", "HEAD^{tree}").decode().strip()

    def _dirty(self) -> str:
        return self._git_call("status", "--porcelain", "-uno").decode().strip()

    def revision(self) -> dict[str, object] | None:
        """This checkout's content and provenance, or ``None`` outside git."""
        if not self.is_repo or self._git is None:
            return None
        return {
            "commit": self._head(),
            "tree": self._tree(),
            "origin": self._origin,
            "dirty": bool(self._dirty()),
        }

    # -- records ----------------------------------------------------------

    def _append(self, record: UpdateRecord) -> None:
        self._records.parent.mkdir(parents=True, exist_ok=True)
        with self._records.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_dict()) + "\n")

    def _read(self) -> list[UpdateRecord]:
        if not self._records.exists():
            return []
        return [
            UpdateRecord.from_dict(json.loads(line))
            for line in self._records.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def records(self) -> list[dict[str, object]]:
        """The last 20 attempts, oldest first: the wire's read side."""
        return [record.to_dict() for record in self._read()[-20:]]

    def summary(self) -> dict[str, object]:
        """The health route's view: availability and the last record's state."""
        reason = self.reason()
        if reason is not None:
            return {
                "available": False,
                "reason": reason,
                "state": "none",
                "target_tree": None,
            }
        records = self._read()
        last = records[-1] if records else None
        return {
            "available": True,
            "state": "none" if last is None else last.state,
            "target_tree": None if last is None else last.target_tree,
        }

    # -- recovery ---------------------------------------------------------

    def recover(self) -> None:
        """A record whose latest state is ``applying`` was interrupted.

        One update writes a record per stage under one id, so a finished
        update still holds its earlier ``applying`` snapshot: the latest
        state decides, never any snapshot (measured 2026-12-11: an applied
        release was rolled back by its own ``applying`` row).

        The mailbox is aborted (or the checkout reset to the recorded
        pre-``am`` HEAD), so the node comes back at the base content and
        serves it: the record says ``interrupted`` and the coordinator
        re-sends the release.
        """
        if not self.is_repo or self._git is None:
            return
        latest = {record.id: record for record in self._read()}
        for record in latest.values():
            if record.state != "applying":
                continue
            with contextlib.suppress(UpdateError):
                self._git_call("am", "--abort")
            if record.pre_am:
                with contextlib.suppress(UpdateError):
                    self._git_call("reset", "--hard", record.pre_am)
            self._origin = record.pre_am
            self._append(
                replace(
                    record,
                    state="interrupted",
                    stage=record.stage,
                    detail="the node restarted mid-update; re-send the release",
                    finished=time.time(),
                )
            )
        applied = [row for row in self._read() if row.state == "applied"]
        if applied:
            self._origin = applied[-1].target

    # -- apply ------------------------------------------------------------

    def apply(self, release: Release) -> dict[str, object]:
        """Apply one release; ``202`` body on success, ``UpdateError`` on refusal."""
        reason = self.reason()
        if reason is not None:
            msg = f"updates unavailable: {reason}"
            raise UpdateError(msg, stage="precheck", status=503)
        with self._lock:
            if self._applying:
                msg = "another update is applying on this node"
                raise UpdateError(msg, stage="busy", status=409)
            self._applying = True
        try:
            self._gate.begin_update()
        except Exception:
            with self._lock:
                self._applying = False
            raise
        try:
            return self._apply(release)
        finally:
            with self._lock:
                self._applying = False
            self._gate.end_update()

    def _apply(self, release: Release) -> dict[str, object]:
        detail = self._dirty()
        if detail:
            msg = f"tracked tree is dirty: {'; '.join(detail.splitlines()[:5])}"
            raise UpdateError(msg, stage="dirty", status=409)
        tree = self._tree()
        if tree != release.base_tree:
            msg = f"base tree is {tree}, the release expects {release.base_tree}"
            raise UpdateError(msg, stage="base_tree", status=409)
        pre_am = self._git_call("rev-parse", "HEAD").decode().strip()
        record = UpdateRecord(
            id=f"{int(time.time())}-{secrets.token_hex(3)}",
            state="applying",
            base_tree=release.base_tree,
            target=release.target,
            target_tree=release.target_tree,
            pre_am=pre_am,
            stage="apply",
            started=time.time(),
        )
        self._append(record)
        try:
            self._stages(release=release)
        except UpdateError as exc:
            self._roll_back(pre_am)
            self._append(
                replace(
                    record,
                    state="refused" if exc.status == 422 else "failed",
                    stage=exc.stage,
                    detail=str(exc),
                    finished=time.time(),
                )
            )
            raise
        self._append(
            replace(record, state="applied", stage="smoke", finished=time.time())
        )
        self._origin = release.target
        threading.Timer(_RESTART_DELAY_S, self._restart).start()
        return {
            "id": record.id,
            "state": "applied",
            "base_tree": release.base_tree,
            "target": release.target,
            "target_tree": release.target_tree,
            "restarting": True,
        }

    def _stages(self, *, release: Release) -> None:
        """apply → tree → sync → smoke; each failure is a named stage."""
        if self._git is None:  # pragma: no cover - reason() refuses first
            raise UpdateError("git not found", stage="apply", status=503)
        run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
            [self._git, "-C", str(self._plan.git_root), *_IDENTITY, "am", "--3way"],
            input=release.patches,
            capture_output=True,
            check=False,
            timeout=_GIT_TIMEOUT_S,
        )
        if run.returncode != 0:
            with contextlib.suppress(UpdateError):
                self._git_call("am", "--abort")
            msg = f"git am failed: {_tail(run.stdout + run.stderr).strip()}"
            raise UpdateError(msg, stage="apply")
        tree = self._tree()
        if tree != release.target_tree:
            msg = f"applied tree is {tree}, the release expects {release.target_tree}"
            raise UpdateError(msg, stage="tree")
        self._sync(stage="sync")
        self._smoke()

    def _sync(self, *, stage: str) -> None:
        if self._uv is None:  # pragma: no cover - reason() refuses first
            raise UpdateError("uv not found", stage=stage, status=503)
        run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
            [self._uv, "sync", "--dev", "--locked"],
            cwd=self._plan.git_root,
            env={**os.environ, "UV_PROJECT_ENVIRONMENT": sys.prefix},
            capture_output=True,
            check=False,
            timeout=_SYNC_TIMEOUT_S,
        )
        if run.returncode != 0:
            msg = f"uv sync failed: {_tail(run.stdout + run.stderr).strip()}"
            raise UpdateError(msg, stage=stage, status=502)

    def _smoke(self) -> None:
        run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
            [str(self._plan.python), "-c", SMOKE],
            cwd=self._plan.git_root,
            capture_output=True,
            check=False,
            timeout=_SMOKE_TIMEOUT_S,
        )
        if run.returncode != 0:
            msg = f"smoke failed: {_tail(run.stdout + run.stderr).strip()}"
            raise UpdateError(msg, stage="smoke")

    def _roll_back(self, pre_am: str) -> None:
        """Back to the pre-``am`` HEAD, synced: the old code keeps serving."""
        with contextlib.suppress(UpdateError):
            self._git_call("reset", "--hard", pre_am)
        with contextlib.suppress(UpdateError):
            self._sync(stage="rollback")


# -- coordinator side: build the series, post it, wait for the tree ---------


def _rev(git: str, root: Path, rev: str) -> str:
    run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
        [git, "-C", str(root), "rev-parse", rev],
        capture_output=True,
        check=False,
        timeout=_GIT_TIMEOUT_S,
    )
    if run.returncode != 0:
        msg = f"update: {rev!r} is not a revision here: {_tail(run.stderr).strip()}"
        raise ValueError(msg)
    return run.stdout.decode().strip()


def _known(git: str, root: Path, rev: str) -> bool:
    run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
        [git, "-C", str(root), "cat-file", "-e", f"{rev}^{{commit}}"],
        capture_output=True,
        check=False,
        timeout=_GIT_TIMEOUT_S,
    )
    return run.returncode == 0


def _ancestor(git: str, root: Path, origin: str, target: str) -> bool:
    run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
        [git, "-C", str(root), "merge-base", "--is-ancestor", origin, target],
        capture_output=True,
        check=False,
        timeout=_GIT_TIMEOUT_S,
    )
    return run.returncode == 0


def _series(git: str, root: Path, origin: str, target: str) -> bytes:
    run = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - argv only
        [
            git,
            "-C",
            str(root),
            "format-patch",
            "--binary",
            "--stdout",
            f"{origin}..{target}",
        ],
        capture_output=True,
        check=False,
        timeout=_GIT_TIMEOUT_S,
    )
    if run.returncode != 0:
        msg = f"update: format-patch failed: {_tail(run.stderr).strip()}"
        raise ValueError(msg)
    return run.stdout


def update_nodes(
    path: Path,
    *,
    git_root: Path,
    to: str | None = None,
    apply: bool = True,
    poll_s: float = 2.0,
    timeout_s: float = 900.0,
) -> UpdateReport:
    """Send this checkout's series to each node, then wait for its tree.

    One target source (the nodes file), one release per node (its own
    ``origin``, so a node behind on a different commit still moves). A job
    or another update on the node is a 409 the coordinator re-posts after
    cancelling; the store resumes by key whatever happens.
    """
    from computronium.lab.node import load_nodes

    git = shutil.which("git")
    if git is None:
        msg = "update: git not found"
        raise ValueError(msg)
    target = _rev(git, git_root, to or "HEAD")
    target_tree = _rev(git, git_root, f"{to or 'HEAD'}^{{tree}}")
    outcomes: list[NodeOutcome] = []
    for node in load_nodes(path):
        outcomes.append(
            _update_node(
                git,
                git_root,
                node,
                target=target,
                target_tree=target_tree,
                apply=apply,
                poll_s=poll_s,
                timeout_s=timeout_s,
            )
        )
    return {"target": target, "target_tree": target_tree, "nodes": outcomes}


def _series_or_refusal(
    git: str, git_root: Path, name: str, origin: str, target: str
) -> tuple[bytes, NodeOutcome | None]:
    """The mailbox for one node, or the outcome that refuses it by name."""
    if not _known(git, git_root, origin):
        detail = f"origin {origin} is not in this checkout"
        return b"", {"name": name, "status": "refused", "detail": detail}
    if not _ancestor(git, git_root, origin, target):
        detail = f"origin {origin} is not an ancestor of {target}"
        return b"", {"name": name, "status": "refused", "detail": detail}
    patches = _series(git, git_root, origin, target)
    if len(patches) > MAX_BYTES:
        detail = f"the series is {len(patches)} bytes; the cap is {MAX_BYTES}"
        return b"", {"name": name, "status": "refused", "detail": detail}
    return patches, None


def _heads(node: NodeTarget, git: str, git_root: Path) -> tuple[str, str]:
    """The node's content and the base commit this checkout can patch.

    The node's ``commit`` is the base when this checkout knows it: a node
    rolled back serves that commit. ``origin`` is the fallback for a node
    updated to content this checkout does not have (its commit is local to
    the node). Measured 2026-12-11: a rolled-back node still reported the
    failed update's target as origin, and the one-patch series could not
    reach the target tree.
    """
    from computronium.lab.node import get_json

    revision = get_json(node.base_url, node.token, "/v1/health").get("revision")
    if not isinstance(revision, dict):
        detail = "node is not a git checkout"
        raise UpdateError(detail, stage="revision")
    commit = str(revision.get("commit", ""))
    base = (
        commit
        if _SHA.match(commit) and _known(git, git_root, commit)
        else str(revision["origin"])
    )
    return str(revision["tree"]), base


def _update_node(  # ruff: ignore[too-many-arguments] - one target, one wire
    git: str,
    git_root: Path,
    node: NodeTarget,
    *,
    target: str,
    target_tree: str,
    apply: bool,
    poll_s: float,
    timeout_s: float,
) -> NodeOutcome:
    from computronium.lab.node import http_request

    name = node.name
    try:
        tree, origin = _heads(node, git, git_root)
        if tree == target_tree:
            return {"name": name, "status": "already", "tree": tree}
        patches, refusal = _series_or_refusal(git, git_root, name, origin, target)
        if refusal is not None:
            return refusal
        if not apply:
            checked: NodeOutcome = {
                "name": name,
                "status": "checked",
                "tree": target_tree,
                "bytes": len(patches),
            }
            return checked
        body = {
            "base_tree": tree,
            "target": target,
            "target_tree": target_tree,
            "patches": patches.decode("utf-8"),
        }
        http_request(
            node.base_url, node.token, "POST", "/v1/update", body, timeout_s=timeout_s
        )
        return _wait_for_tree(node, target_tree, poll_s=poll_s, timeout_s=timeout_s)
    except UpdateError as exc:
        return {"name": name, "status": "refused", "detail": str(exc)}
    except RuntimeError as exc:
        return {"name": name, "status": "failed", "detail": str(exc)}


def _wait_for_tree(
    node: NodeTarget, target_tree: str, *, poll_s: float, timeout_s: float
) -> NodeOutcome:
    """The restart is the proof: the health read must name the target tree."""
    from computronium.lab.node import get_json

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            health = get_json(node.base_url, node.token, "/v1/health")
        except RuntimeError:  # ruff: ignore[blind-except] - the exec window; the deadline decides
            time.sleep(poll_s)
            continue
        revision = health.get("revision")
        if isinstance(revision, dict) and str(revision["tree"]) == target_tree:
            return {"name": node.name, "status": "applied", "tree": target_tree}
        time.sleep(poll_s)
    detail = f"the node did not come back at {target_tree} within {timeout_s}s"
    return {"name": node.name, "status": "unconfirmed", "detail": detail}
