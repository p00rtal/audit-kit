# RECORD: soundcalc on the P2 p00l's STARK parameters, 2026-12-08

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one edit
> only: one sentence on where the founder keeps the tool's tarball is reworded (the commit and the
> tarball's hash are unchanged).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

Stage: private testnet. Research software, unaudited. Every figure here is an **estimate** from a
third-party calculator, not a proof, and none is a quantum figure. A cryptographer's check is still the
gate before any figure is quoted as more than an estimate (RESEARCH-pq-verification-tools-v0.1 §C, K1).

## Tool

- soundcalc (Ethereum Foundation, Apache-2.0), github.com/ethereum/soundcalc, no releases; pinned to
  commit `aa654545cf8ce168d08a585a0e05876580e8bb21` (2026-11-16, 21 days old on the day: the founder's
  rule is at least 7 days). Tarball SHA-256 `f19a5e4513c768cc7d804e9957f77e6b50d0b3fea05e18c37c9b2268cd5901a7`,
  fetched once and checked against that hash; not vendored in the repository.
- Read before running: pure Python, no dependencies; file writes only in its report writer, network
  only in one zkVM's config regenerator (neither used). Run offline with `python3 -I`.
- Its TOML loader needs the `toml` package, not installed; the drivers in scripts/p2review/soundcalc/
  build the circuit with soundcalc's own classes instead (`FRIConfig`, `DeepAliConfig`).
- soundcalc estimates round-by-round soundness of the interactive protocol; it does not model the
  Fiat-Shamir step or quantum adversaries (its README).

## Inputs (P2 as built)

| input | value | source |
|---|---|---|
| field | BabyBear^5 | p00r-stark PARAMS_P2 |
| rate | 1/16 (log blowup 4) | PARAMS_P2 |
| trace length | 256 rows | p00r-pool-stark config (P2) |
| FRI | arity 2, 8 rounds, folds to a constant (final layer of 16 points) | p00r-stark calldata layout |
| queries / query grinding | 46 / 20 bits | PARAMS_P2 |
| batch | 593 functions (393 trace + 115 next-row + 17 x 5 quotient and randomizer), powers of one alpha | scripts/p2review/soundness.py `shape` |
| constraints | at most 1,024 (bound), degree 8, 2 opening points | soundness.py, the AIR |

## Results (bits; total = minimum over rounds)

| regime | total | binding term | ours (soundness.py) |
|---|---|---|---|
| unique decoding | **61** | query phase 61 (batching 134, commit rounds 144-151, ALI 144, DEEP 143) | 62.0 |
| Johnson, soundcalc default | **99** | batching 99 (query 111, commit 109-116, ALI 134, DEEP 133) | 101.5 |
| Johnson, gap_to_radius 0.01 | **109** | batching 109 = query 109 | - |
| Johnson, gap 0.02 / 0.05 | 106 / 99 | query 106 / query 99 | - |

The unique-decoding figure agrees with ours within a bit. The Johnson figure depends on the proximity
parameter: soundcalc's default gives 99, and the best gap gives 109, close to the research note's
reading of the newer batching bound (ePrint 2025/2055) at about 108.5. **We keep quoting 62 proven
(unique decoding) and 101.5 estimated (Johnson) until the cryptographer settles which bound and which gap
apply to our construction**; 109 is a candidate, not a claim.

soundcalc's proof-size estimate (about 560 KiB) does not match our layout (143-148 KB of calldata
measured): it counts openings differently. Its sizes are not used here.

## Levers (soundcalc, estimates)

| change | unique decoding | Johnson (default gap) | cost |
|---|---|---|---|
| as built | 61 | 99 | - |
| 10 bits of grinding before batching | 61 | 109 | about 1,000 hashes more per proof; no size change |
| independent batching coefficients | 61 | 108 | 593 challenges instead of 1; small verifier cost |
| 60 queries | 74 | 99 | about +30% query openings |
| 80 queries | 93 | 99 | about +74% query openings: over two Base transactions |
| 28 bits of query grinding | 69 | 99 | about 256x the grinding work in the tab (20 to 28 bits) |
| rate 1/32, 60 queries, 24 bits | 81 | 96 | larger trees and more openings |

Reading: the Johnson figure is held by the batching round, which grinding before batching lifts cheaply
to about 109 (where the query phase then binds). 100 bits under unique decoding needs about 86 queries
or more grinding, which the calldata budget of two transactions does not fit today: proof aggregation
(RESEARCH-batching-migration-v0.1 §2b) is the way to afford it. 128 bits under Johnson is not reachable
with BabyBear^5 at these sizes in soundcalc's model.

Next: send these tables, the drivers and the pinned commit to the cryptographer with the narrower
question (does the 2025/2055 bound and which gap apply to our batch of 593 functions, two DEEP points and
a masked quotient). No parameter change without the founder's yes.
