# The Digital Frontier — a Computronium pilot

## The claim that survived

- primitive.credit_assignment.random_projections: +0.666 [+0.632, +0.696] p=0.007 — claim
- at L2: +0.663 [+0.625, +0.694] p=0.008 — a claim at both fidelities

## The claim that did not survive

- L0 screen: +0.199 [+0.116, +0.296] p=0.007
- L1 confirmation: +0.058 [+0.004, +0.112] p=0.044

## The search found, unconfirmed

- top cell: target_inversion + role_split on digits, 0.850 with 49642 parameters
- gradient reference: 0.739 with 49865 parameters

## The claims, at L1

| component | task | effect | verdict |
|---|---|---|---|
| random_projections | mnist | +0.666 [+0.632, +0.696] p=0.007 | claim |
| zeroth_order | mnist | no pair | coordinate |
| pc_alm | mnist | no pair | coordinate |
| local_contrastive | mnist | +0.058 [+0.004, +0.112] p=0.044 | coordinate |
| thermodynamic_contrast | mnist | +0.023 [-0.047, +0.088] p=0.609 | marginal |

## The ledger

- audit: GREEN, 5 claims replayed
- beliefs 13, goals 5, decisions 9, evidence 28, experiments 10
- interval calibrations: 8 of 10 supported

## What next

- stamp the claim's gate verdict; the L2 claim's cells are PENDING (X13);
- claim the frontier at L2 (5 seeds, 10 epochs, 2–3 hours);
- run the full eight hours, three threads;
- fix the pilot's five defects, one per session.

The pilot ran ~35 minutes of the planned eight hours.
