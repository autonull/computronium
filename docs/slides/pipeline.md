# From Question to Governed Evidence

```bash
uv run comp measure --task xor --seeds 3 --epochs 5
```

One command declares the task, the seeds and the operating point; nothing hidden escapes into a result.

## <!-- gen:stage_count --> stages, none skippable

- **S1–S4 define** — frame the question, generate the search space, schedule fidelities, gate legality.
- **S5–S8 execute** — compose the coordinate, train at increasing fidelity, measure, record.
- **S9–S11 judge** — attribute variance, decide promotion, report.

<!-- include: diagrams/pipeline.svg -->

Every run writes one ExperimentBatch file: a header written once (declared
systems, seeds, code version) and one append-only row per attempt, with its
status, metrics and walltime. A rerun under a different code version refuses
the file; documentation changes do not. No silent drops, no lost seeds.

<!-- notes -->
The command is the whole entry point: a task, a seed count, a budget. The
operating point is the fairness contract made executable — budget, fidelity,
seed count are declared before a number exists.

Stress S4: the legality gate rejects a coordinate that the ontology does not
compose, which is where most "surprising" results would have been caught. S8
is append-only so a failed seed stays in the row.
<!-- /notes -->
