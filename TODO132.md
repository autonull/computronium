# TODO132 — `comp server`: one command, one release, one restart

> Continues TODO127 round 3c (the node exists and is locked) and stays out
> of TODO131's report lane. This is how a machine is served and kept
> current; no science, no scheduler, no shared database.

The node is implemented: `lab/node.py` owns `create_app`, `serve`,
`JobSupervisor`, one typed job at a time, token auth, artifacts and
`merge_store`. What does not exist is a turnkey way to use it remotely.

Today, serving a worker is a 3-flag incantation with a token file made by
hand, and updating it is four manual steps across an ssh login:

```bash
uv run comp node --serve --token-file results/lab/node.token --bind 0.0.0.0
ssh worker "cd computronium && git pull && uv sync --dev && systemctl restart comp-node"
```

The git server (GitHub or an origin) is an intermediary for code we
already hold. This plan removes it. Two entrances, one server:

```bash
uv run comp server                                 # on each worker
uv run comp update --nodes-file nodes/worker.json  # on the coordinator
```

## The one thing that runs

```text
comp server ─ serve(bind=0.0.0.0, port=8765, updater) ─ create_app
                                                       ├─ JobSupervisor     (one job)
                                                       └─ UpdateCoordinator (one release)

     └─ node.json ─ comp node --coordinate --nodes-file node.json
                    comp update --nodes-file node.json
```

`comp server` is an entrance, not a second server: the routes, the job
supervisor, the store snapshot and the merge are `lab/node.py` unchanged.
`comp update` is a producer and a waiter: it reads the node's revision,
builds `git format-patch`, POSTs it, and waits for the node to come back
at the target tree.

## The two numbers

```text
today    serve:  3 flags + a hand-made token file (and an ssh login to reach the worker)
         update: 1 ssh + git pull + uv sync + restart (an origin or a git server)
target   serve:  uv run comp server                        (0 flags, 0 ssh, 0 hand-made files)
         update: uv run comp update --nodes-file node.json (0 ssh, 0 git server)
```

Measured on this checkout (2026-12-10): the last three commits change 20
files net, 511 insertions, 76 deletions; their
`git format-patch --binary` mail is **1.31 MB** — one POST under the 8 MiB
cap.

## What exists, and what this plan does not re-plan

| piece | state | anchor |
|---|---|---|
| the HTTP app, typed jobs, one-job rule, cancel, artifacts, merge | locked (round 3c) | `lab/node.py:967`, `lab/node.py:303`, `test_a_node_serves_status_and_jobs.py` |
| token auth (constant time, absent means 503) | locked | `node._authorize` |
| restart recovery for jobs (`running` → `interrupted`, kill the group) | locked | `JobSupervisor._recover` |
| the coordinator (`assign_tasks`, `coordinate`, pull + merge by key) | locked | `lab/node.py:776`, `test_a_node_serves_status_and_jobs.py` |
| the explicit mode (`node --serve`, token supplied, loopback default) | locked | `cli._run_node`, `cli.py:2841` |
| a turnkey `server` command | **done (round 1)** | `cli._run_server`, `node.ensure_token` |
| an update wire and `comp update` | **done (round 2)** | `lab/update.py`, `cli._run_update` |

`node --serve` stays: it is the explicit mode (token supplied, loopback
default), not a deprecated alias. `server` is the turnkey mode (token
generated, all interfaces). Both call the same `serve`. `node_mcp.py` is
unchanged: an agent must not rebuild its own host.

## `comp server`: the turnkey entrance

| decision | value | why |
|---|---|---|
| one command | `comp server` | the action is the command; no `--serve` |
| bind | `0.0.0.0` | remote by default; `--bind` overrides |
| port | one constant (`8765`), 1..65535 | `DEFAULT_PORT` in `node.py`; `serve` takes no default; port 0 is refused because `node.json` names the real port |
| token | `store.parent/node.token`, generated once, mode `0600` | no hand-made file; an empty file is refused, never rotated |
| host id | hostname | the existing default |
| node file | `store.parent/node.json`, written atomically | the coordinator's `--nodes-file` shape |
| advertise | detected LAN address | `--advertise` overrides; a loopback value prints a warning |
| config | `_config(args)` | the same store/pilot/report resolution as `node --serve` |
| environment | a virtualenv; refuses at startup otherwise | the update syncs `sys.prefix`, the interpreter the exec re-enters |
| routes | `create_app(..., updater=...)` | the update routes exist only under `server` |
| output | three lines | bind/port, node file, token path; never the token value |

The five `server` flags are `--bind`, `--port`, `--token-file`,
`--host-id` and `--advertise`, plus `--pilot`; `--store`, `--report` and
`--config` are the existing `_config` overrides. `comp update` declares
`--nodes-file`, `--to`, `--check` and `--json`: one target source, the
same shape `coordinate` reads; no single-node branch.

The token, in one function:

```python
def ensure_token(path: Path) -> str:
    # exists and non-empty: read it; no rotation
    # absent: secrets.token_urlsafe(32), mode 0600
    # empty: named refusal ("delete it to generate a new token")
    # race: a fully written temp file is linked into place, so the loser
    #       reads the winner's token and never a partial file
```

The node file is the shape `comp node --coordinate` already reads:

```json
[{"name": "worker", "base_url": "http://10.0.0.7:8765", "token_file": "node.token"}]
```

`token_file` is relative to `node.json`; `node.load_nodes(path)` resolves
it beside the file. A token outside the root is written absolute (copy
then needs its path). That is one loader for `coordinate` and `update`; a
relative token path stops meaning "relative to my shell".

## The update: `git pull` without a git server

A release is four fields; the node proves the content, not the commit:

| field | source | check |
|---|---|---|
| `base_tree` | the node's `revision.tree` from `GET /v1/health` | 40 lowercase hex; the node's `HEAD^{tree}` |
| `target` | the coordinator's `git rev-parse <to>` | 40 lowercase hex; recorded as the node's next `origin` |
| `target_tree` | the coordinator's `git rev-parse <to>^{tree}` | 40 lowercase hex; the node's tree after `git am` |
| `patches` | `git format-patch --binary --stdout <origin>..<to>` | bounded; a mailbox `git am` can read |

```text
git pull     POST /v1/update {base_tree, target, target_tree, patches}   no remote, no ssh
uv sync      git am --3way → tree == target_tree → uv sync --dev --locked → smoke
restart      os.execv(the resolved `comp server` argv)
```

`comp update` reads `revision.origin` (the coordinator's last target, or
the commit the node was started from) and builds `origin..<to>`. It sends
`revision.tree` as `base_tree`; the node checks its own `HEAD^{tree}`
against it. If the node's `origin` is not in the local history, the
command refuses: the node was started from a commit this checkout does
not know. The command also refuses when `origin` is not an ancestor of
`<to>`; the node cannot check ancestry and does not pretend to.

**Why the trees, not the SHAs.** `git am` gives the applied commit the
node's own committer identity, so its SHA differs from the coordinator's.
The base and the target are content-addressed and identity-independent;
they are the release's identity. The node records the coordinator's
`target` as its next `origin` (provenance and the next patch range) and
its local `HEAD` as the applied commit; the proof is `HEAD^{tree}`. The
node never needs the coordinator's commit objects. Checked 2026-12-10 in
a scratch repo: two successive `format-patch` series reproduce the two
target trees; the local SHAs differ from the coordinator's.

Rejected, against the same contract:

- **a git bundle**: exact commits, but `git fetch` from a bundle needs a
  ref name (a raw SHA is not fetchable by default), so the release grows
  a ref and the coordinator a temp ref. The text series needs neither;
  the tree is the same proof.
- **committer metadata** (name, email, date) so `git am` reproduces the
  coordinator's SHA: three more fields, and it fails on a signed commit.
  The tree is the proof without them.
- **a polling updater, an ssh push, an origin remote**: a daemon, a
  login or a git server — the intermediary this plan removes.

The routes, all token-gated and available only with an updater:

| route | method | success | refusals |
|---|---|---|---|
| `/v1/health` | GET | 200, adds `revision` and `updates` | 401, 503 (no token) |
| `/v1/update` | GET | 200, last 20 records | 401, 503 |
| `/v1/update` | POST | 202 `{id, state: "applied", base_tree, target, target_tree, restarting: true}` | 401, 409 busy/job/dirty/base tree, 413 size, 422 invalid/apply/tree/smoke, 502 sync, 503 no git/uv |
| `node --serve` | — | health unchanged | no update routes (404) |

`GET /v1/health` under `server` gains:

```json
"revision": {"commit": "<local HEAD>", "tree": "<HEAD^{tree}>", "origin": "<the coordinator's last target, or the starting HEAD>", "dirty": false},
"updates": {"available": true, "state": "applied", "target_tree": "..."}
```

`revision` is `null` outside a git checkout; `updates.available` is false
with a named `reason` (`not a git checkout`, `git not found`, `uv not
found`). A node from a release tarball still serves jobs; it just cannot
update itself. Under `node --serve`, neither field exists: that app is
unchanged.

## Guardrails (the endpoint runs code)

The update is the only place this repo applies code to a host. These are
the whole gate, not advice:

| # | rule | refusal |
|---|---|---|
| 1 | the bearer token, compared in constant time | 401; no token 503 |
| 2 | one update and no job at a time; `JobSupervisor` owns both flags under its one lock | 409 |
| 3 | the tracked tree is clean (`git status --porcelain -uno` empty) | 409, names the paths |
| 4 | `HEAD^{tree} == base_tree` | 409, names both trees |
| 5 | `target` and `target_tree` match `^[0-9a-f]{40}$` | 422 |
| 6 | the patch series is an mbox of `<= 200` patches | 422 |
| 7 | `<= 8 MiB` of patches | 413 |
| 8 | `git am --3way` fails → abort the mailbox (the pre-am HEAD) | 422, names the failing patch |
| 9 | `HEAD^{tree} != target_tree` → reset to the pre-am HEAD | 422 |
| 10 | `uv sync --dev --locked` with `UV_PROJECT_ENVIRONMENT=sys.prefix` fails → reset to the pre-am HEAD, sync again; if that fails too, record `failed` and keep serving (a new job may fail to import) | 502 |
| 11 | the smoke `create_app` fails → reset to the pre-am HEAD, sync again, old code keeps serving | 422 |
| 12 | argv only, never a shell; `git`/`uv` resolved once at startup | 503 if absent |
| 13 | a crash mid-update → startup aborts the mailbox, records `interrupted`, serves the base content | — |
| 14 | update routes exist only when an updater is passed | 404 |
| 15 | the token is the authority: patches and `uv sync` run as the node's user; the wire is HTTP; a trusted LAN or an ssh tunnel is the boundary; no TLS in this plan | documented |

The smoke is the pre-restart gate:

```python
[sys.executable, "-c", "from pathlib import Path; import tempfile; "
 "from computronium.lab.node import NodeConfig, JobSupervisor, create_app; "
 "d = Path(tempfile.mkdtemp()); c = NodeConfig(host_id='smoke', root=d, "
 "store=d/'s.sqlite3', pilot=d/'p.json', report=d/'r.md', token='x'); "
 "create_app(c, JobSupervisor(c))"]
```

It runs with the synced interpreter, a 60 s timeout, and a temp root. A
release whose own app cannot be built is refused before the exec: a broken
release must not take a node down.

## Recovery

| event | what the node does | what the coordinator sees |
|---|---|---|
| a job is running | refuses the update (409) | cancel, then re-post the update; the store resumes by key |
| another update is applying | refuses (409) | wait; the last record says `applying` |
| `git am`/tree/sync/smoke fails | aborts the mailbox or resets to the pre-am HEAD, re-syncs, old code keeps serving, records `refused`/`failed` with the stage and the tail | one line with the failing stage and the tail |
| the node dies mid-update | startup aborts `.git/rebase-apply` or resets to the recorded pre-am HEAD, records `interrupted` | the node comes back at the base content; re-send the release |
| the restart fails (exec/startup) | no process; the checkout is at the target tree, the record says `applied` | the health wait times out; the operator starts `comp server` |
| a job record is `running` at restart | existing `_recover`: `interrupted`, kill the group | re-post the job; key-resumability is the recovery story |

The update record is one append-only `updates.jsonl` beside `jobs/`.
Each `applying` row names its `base_tree`, its target, its pre-am HEAD
and the stage (`apply`, `tree`, `sync`, `smoke`); a failed row carries
the stage's output tail (last 4 KiB). There is no second per-update log
file: the record is the evidence. `GET /v1/update` reads the last 20
rows; the health route reads the last row's state only, it does not
re-derive it.

## One source, and what is deleted

| fact | one home | what it replaces |
|---|---|---|
| a node's paths | `cli._node_config(config, host_id, token_file)` (one helper) | the `NodeConfig(...)` blocks in `_run_node` and `_run_server` |
| the nodes-file shape | `node.load_nodes(path)` (relative token resolves beside the file) | the parsing inside `_run_node`'s `--coordinate` branch |
| bind/port defaults | `NODE_BIND`, `SERVER_BIND`, `DEFAULT_PORT` in `node.py`; `serve` requires both | the four `args.bind or ...` / `args.port or 8765` copies |
| the token | `NodeConfig.token` + `ensure_token` | a hand-made token file, a second token copy in `node.json` |
| the release, apply, recover, restart | `lab/update.py` (`Release`, `UpdateRecord`, `UpdateCoordinator`, `restart`) | a block in `node.py` mixing HTTP, jobs and releases |
| the app | `create_app(..., updater=None)` | a second server |
| the update state | `updates.jsonl` (the tail is on the row) | a health cache, a second record, a per-update log |
| the update targets | `node.load_nodes(path)` | a single-node branch, a second token reader |
| the restart | `update.restart` + `cli._server_argv(args)` (the parser's own flags) | a shell string, an ssh command |

Not built: `git pull` in the node, a token value in `node.json`, a
caller-supplied command string, a second job runner, an MCP update tool,
TLS flags. Nothing of those exists today, so nothing is deprecated.
`node --serve` is not deleted: it is the explicit mode, and its lock
stays green.

## Rounds

| round | batch | done when | lock |
|---|---|---|---|
| **0** | this page | the shape and the guardrails are named | — |
| **1** | **turnkey**: `ensure_token`, `NODE_BIND`/`SERVER_BIND`/`DEFAULT_PORT`, `lan_address`, `node.json`, `load_nodes`, `_node_config`, CLI `server`, freeze | `uv run comp server` on a scratch store binds `0.0.0.0:8765`, generates a `0600` token once, writes `node.json`; a second run keeps the token; `comp node --coordinate --nodes-file node.json` reads it | `test_a_server_is_turnkey.py`, the freeze lock |
| **2** | **release**: `lab/update.py` (`Release`, `UpdateRecord`, `UpdateCoordinator`, `restart`), the two routes in `node.py`, the supervisor gate, CLI `update`, freeze | a temp node at A updates to B: the tree is B, the restart fires, health names B; each of dirty/base-tree/tree/sync/smoke still leaves A serving; a job post during the update is 409; `node --serve` has no update route | `test_an_update_is_a_release_and_a_restart.py`, the node lock |
| **3** | **continuity + page**: mid-update recovery, revision/update in health, the deployment section, `comp update` end to end | a node killed mid-update comes back at the base content with `interrupted`; `comp update` sends a real series and waits for the tree; the page names the evidence | recovery tests, `comp update` end-to-end |

Rounds 1 and 2 land in one commit: `configs/lab/capability.json` is one
generated file, and a mid-split commit would carry a freeze that names a
command the tree does not have. Round 3 is the page and its tests.

No round touches the ontology, the store, the cell, the pool, the
scheduler or the science.

## Rules enforced in code

| rule | where | test |
|---|---|---|
| one command serves; no action flag | `cli._run_server`, `node.serve` | `test_a_server_is_turnkey.py` |
| a token is generated once, mode `0600`, never printed | `node.ensure_token` | `test_a_server_is_turnkey.py` |
| `node.json` is the coordinate shape; a relative token resolves beside it | `node.write_node_file`, `node.load_nodes` | `test_a_server_is_turnkey.py` |
| one app; update routes only under `server` | `node.create_app(updater=)` | `test_an_update_is_a_release_and_a_restart.py` |
| an update refuses a job and another update | `JobSupervisor.begin_update` | `test_an_update_is_a_release_and_a_restart.py` |
| the release is content: `HEAD^{tree} == base_tree` and `HEAD^{tree} == target_tree` | `update.UpdateCoordinator.apply` | `test_an_update_is_a_release_and_a_restart.py` |
| every failure rolls back to the pre-am HEAD and keeps serving | `update.UpdateCoordinator.apply` | `test_an_update_is_a_release_and_a_restart.py` |
| the update syncs the interpreter's env (`UV_PROJECT_ENVIRONMENT=sys.prefix`) | `update.UpdateCoordinator._sync` | `test_an_update_is_a_release_and_a_restart.py` |
| the update's targets are the nodes-file, never a second branch | `cli._run_update`, `node.load_nodes` | `test_an_update_is_a_release_and_a_restart.py` |
| a broken release is not restarted | the smoke | `test_an_update_is_a_release_and_a_restart.py` |
| a mid-update restart reads `interrupted` | `update.UpdateCoordinator.recover` | `test_an_update_is_a_release_and_a_restart.py` |
| the restart is `update.restart`, not a shell | `update.restart`, `cli._server_argv` | `test_an_update_is_a_release_and_a_restart.py` |
| only the update applies code; argv, never a shell | `update._git_call`, `update._sync` | guardrail tests |
| each command declares only the flags it reads | `cli._COMMAND_SPECIFIC`, the freeze | `test_each_command_declares_only_the_flags_it_reads.py` |

Planted defects, each watched to fail: no base-tree check (the series
applies onto the wrong content); no tree check (a tampered release
restarts); no smoke (a broken release takes the node down); no busy flag
(a job and an update overlap); a token printed (the output lock fails);
a second server (the route lock fails).

## Blast radius

- `computronium/lab/update.py` (new): `NodeOutcome`, `UpdateReport`,
  `Release`, `UpdateRecord`, `UpdatePlan`, `UpdateCoordinator`
  (`apply`, `recover`, `records`, `summary`, `revision`), `restart`,
  `update_nodes`, the git/uv/smoke helpers; roughly +680 lines. It
  imports no `node.py`: it takes a `JobGate` protocol, a root, a git
  root, a python path, an argv.
- `computronium/lab/node.py`: `ensure_token`, `write_node_file`,
  `load_nodes`, `lan_address`, `DEFAULT_PORT`/`NODE_BIND`/`SERVER_BIND`,
  the `JobGate`/`begin_update`/`end_update` gate, the two routes, the
  `updater` plumbing in `create_app`/`serve`/`node_status`; roughly
  +190 lines.
- `computronium/lab/cli.py`: `server` and `update` registration, two
  handlers, `_node_config`, `_server_argv`, `load_nodes` use; roughly
  +150 lines.
- `configs/lab/capability.json`: regenerated, not hand-edited.
- `results/lab/updates.jsonl` (new, one row per update; no per-update log),
  `results/lab/node.json` (new, coordinator shape).
- `tests/unit/lab/test_a_server_is_turnkey.py`,
  `tests/unit/lab/test_an_update_is_a_release_and_a_restart.py`: new.
- `tests/unit/lab/test_each_command_declares_only_the_flags_it_reads.py`:
  two planted flags (`server --mcp`, `update --serve`).
- No new dependencies. `git` and `uv` are already the toolchain.
- Not changed: the ontology, the store, the cell, the pool, the campaign,
  `coordinate`'s assignment, the existing node routes, `node_mcp`.

The one risk is the update endpoint itself: a token holder can change the
code the node runs. The plan does not pretend otherwise; it bounds the
failure (clean base, tree proof, smoke, rollback) and states the boundary
(the token, the LAN/ssh tunnel, no TLS here).

## Open decisions

1. **Sync lane**: `uv sync --dev --locked` with
   `UV_PROJECT_ENVIRONMENT=sys.prefix`, not the default `.venv` and not
   `--group test-full`. The server must run in a virtualenv (`sys.prefix
   != sys.base_prefix`); it refuses at startup otherwise. `--locked`
   makes a stale lock a refused release, not a dirty tracked tree. This
   is the one place the update's environment is named: the env the exec
   re-enters is the env that was synced.
2. **Committer identity**: pass `-c user.name=computronium -c
   user.email=node@computronium.invalid` to `git am`; the author is
   preserved, the tree is the proof, the SHA is local.
3. **A running job**: refuse, never drain. Cancel and re-post; the store
   resumes by key.
4. **TLS**: not in this plan. A trusted LAN or an ssh tunnel is the
   boundary; a future round can add uvicorn's `ssl_keyfile`/`ssl_certfile`.
5. **Advertise**: a UDP route probe (no packets), then hostname, then
   loopback with a warning. `--advertise` always overrides.
6. **Not a git checkout**: serve jobs, refuse updates (503). No startup
   refusal; a tarball node is legitimate.
7. **Token rotation**: delete `node.token`, restart; the old token dies.
   The file path in `node.json` is unchanged.
8. **A fleet's nodes file**: one list, the same shape `coordinate` reads.
   Each worker writes its own `node.json`; the operator copies each into a
   directory and keeps the relative token beside it. No new directory
   scanner.
9. **`node --serve`**: keep it. Its route set is the node's locked
   contract; `server` is the turnkey policy around the same `serve`.
10. **I16** (a cell does not name its measuring host): still open, still
    blocks cross-host claims. This plan adds the transport, not the host
    column.

## Deployment

```bash
# worker: one command, no flags
uv run comp server
# server: 0.0.0.0:8765
# server: node file results/lab/node.json (pass it to `comp node --coordinate`)
# server: token results/lab/node.token (generated; read it, never print it)

# coordinator: copy the node file and its token into one directory
mkdir -p nodes/worker
scp worker:results/lab/node.json  nodes/worker/node.json
scp worker:results/lab/node.token nodes/worker/node.token

# distribute work (existing command, same file)
uv run comp node --coordinate --nodes-file nodes/worker/node.json --tasks digits,breast_cancer

# keep it current: one command, no git server
uv run comp update --nodes-file nodes/worker/node.json
```

The `scp` is the one-time deployment copy, not the update loop: the
update itself is one HTTP POST per node, with no ssh and no git server.
`comp update --check` builds the series and prints the target tree without
posting. `--json` prints the report for automation. A node already at the
target prints `already at <tree>` and exits 0.

## Definition of done

- [x] `uv run comp server` with no flags serves, generates the token once,
      writes `node.json`, and a second run keeps the same token.
- [x] `comp node --coordinate --nodes-file node.json` reads the file and
      assigns; a relative token resolves beside it.
- [x] `comp update` moves a temp node from A to B: tree B, restart, health
      B; a job during the update is 409.
- [x] Dirty, base-tree mismatch, tree mismatch, sync failure and smoke
      failure each leave the node at A and serving.
- [x] A node killed mid-update comes back at A with `interrupted`.
- [x] The update's `uv sync` targets `sys.prefix`
      (`UV_PROJECT_ENVIRONMENT`); a server started outside a venv
      refuses at startup.
- [x] A failed update's JSONL row carries the stage and the tail; no
      per-update log exists.
- [x] `node --serve` has no update route, and its lock stays green.
- [x] The capability freeze is regenerated and current.
- [x] Locks:

```bash
uv run python -c "import optuna, scipy, torchvision, pytest"
uv run python scripts/simplify/capability.py --check
uv run python -m pytest tests/unit/lab/test_a_server_is_turnkey.py
uv run python -m pytest tests/unit/lab/test_an_update_is_a_release_and_a_restart.py
uv run python -m pytest tests/unit/lab/test_a_node_serves_status_and_jobs.py
uv run python -m pytest tests/unit/lab/test_each_command_declares_only_the_flags_it_reads.py
```

## Success metric

```text
today    serve: 3 flags + a hand-made token (or an ssh login to reach the worker);
         update: 1 ssh + 4 steps + a git server

target   serve: 1 command, 0 flags; update: 1 command, 0 ssh, 0 git server; 0 unrecoverable updates
```

A round that does not move the first line is not this plan's work.

## Progress

| round | status | evidence |
|---|---|---|
| 0 | **done 2026-12-10** | this page |
| 1 | **done 2026-12-10** | `cli._run_server` (cli.py:2750), `node.ensure_token` (node.py:133), `node.write_node_file` (node.py:729), `node.load_nodes` (node.py:739), `node.lan_address` (node.py:767), `test_a_server_is_turnkey.py` (9), freeze regenerated |
| 2 | **done 2026-12-10** | `lab/update.py` (`Release`:139, `UpdateCoordinator`:228, `restart`:214, `update_nodes`:566), `node.create_app(updater=)` (node.py:1147), `JobSupervisor.begin_update`, `cli._run_update` (cli.py:2808), `test_an_update_is_a_release_and_a_restart.py` (14), freeze regenerated |
| 3 | **done 2026-12-10** | mid-update recovery (`UpdateCoordinator.recover`), `node_status` revision/updates, `comp update` end to end (`test_update_nodes_sends_the_series_and_waits_for_the_tree`), this page |

Rounds 1 and 2 share one commit because the capability freeze is one
generated file: a commit between them would name a command the tree does
not have. Round 3 is this page plus its two tests.

## Next, on a fresh page

- **TLS** for the wire (uvicorn's `ssl_keyfile`/`ssl_certfile`), or a
  documented ssh tunnel in front of it: the token is the authority, and
  the wire is plaintext today.
- **A rollout**: `comp update` moves every node in the list; a partial
  failure leaves the remaining nodes at their old content, which is the
  right default, but a fleet page should name the retry loop.
- **The health wait's default**: `timeout_s=900` bounds one node's smoke
  and sync; a slow training node's smoke is 60 s, so the wait is the
  restart's, not a job's.
- **I16** stays open: this plan adds the transport, not the host column.
