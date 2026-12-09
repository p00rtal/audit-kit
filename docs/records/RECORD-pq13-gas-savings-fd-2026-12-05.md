# Record: opening at ζg only the columns read there, and the fused constraint program (PQ13 gas savings F and D, 2026-12-05)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

> **Record as of 2026-12-05. Not updated since.** Later decisions may have changed what it says;
> [`DECISIONS.md`](../DECISIONS.md) has what holds now.

**Stage: local testing.** Built on this PC (12 threads, shared with other agents and rehearsal
containers; every heavy step waited for a 1-minute load below 9 and enough free memory) on the
branch `worktree-agent-a05ff72e3515d5eb3`, off main 71194584 (savings A, B and H). Nothing was
deployed outside a local anvil, nothing was broadcast to any real network, no key was used.
**Every economic number is in ETH and USD only**, with the 2026-12-03 price snapshot of the
[gas study](RECORD-pq13-gas-study-2026-12-05.md): ETH $1,615.48; Base 0.00648 gwei a gas plus
0.642 gwei a calldata byte (L1 data fee); Arbitrum 0.0201 gwei a gas plus 2.82 gwei a byte.

**Follows** [saving H](RECORD-pq13-gas-savings-h-2026-12-05.md). With F and D, every piece of the
gas study's stack S3 that touches the proof or the generated program is in production; C and E
(verifier-only) are still open (§9).

## 1. Summary

| Question | Answer |
|---|---|
| What changed | **F:** the proof opens at ζg only the 115 trace columns the constraints read there (of 393); the transcript observes them in a fixed order taken from the AIR. **D:** the verifier's generated constraint program fuses each value used once into its user, and runs the S-box x^7 as one record |
| Pool proof | **−4,448 B on every proof** (F; D does not touch the proof). Mean over random query draws 73,134 → **68,686 B** |
| Transfer, at the mean proof (model, §4) | **8,098,925 → 7,726,485 (F) → 7,487,011 gas (D)**: −611,914 (−7.6 %). Calldata 76,381 → about 71,940 B |
| Per transfer, Base | **$0.1640 → $0.1555 (F) → $0.1530 (D)**, −6.7 %. Arbitrum **$0.611 → $0.579 → $0.571** (−6.5 %) |
| D against the study | estimated −0.6 M gas; **measured −0.24 M** (the constraint program 3,305,425 → 3,103,707 gas). What is left of it is field arithmetic, not dispatch (§3) |
| Security parameters | unchanged: blowup 16, 21 queries, 16 grinding bits, degree-4 extension; **100 conjectured / 53.3 Johnson / 35.2 unique-decoding bits** before and after (§2.1) |
| Zero knowledge | unchanged: F reveals a strict subset of what was revealed before; the blinding rows, masked chunks, randomizer and salts still cover what a simulator must produce (§2.2). D is verifier-only |
| Differential corpus | **4,309 cases** (6 valid, 4,303 mutations in 42 classes, 3 of them new for F): **0 disagreements**, every mutation refused on both sides, every refusal cheaper than accepting its own base proof; run after F and again after D (§7) |
| Bytecode | `PoolStarkVerifier` initcode 48,270 → 48,834 B after F (**318 B** left), → **37,931 B after D: 11,221 B left** of 49,152 |
| Shared with PQ9 | `FibStarkVerifier` keeps its layout (every column is read on the next row); its proofs are byte for byte the format it had. Its verification costs +31,752 gas (+2.1 %) for the shared three-segment row loop (§4) |

## 2. F: what is opened at ζg

The transact AIR has 393 trace columns. Its constraints read only **115** of them on the next row
(counted from the AIR's symbolic constraints, as the gas study did). The verifier evaluates the constraints at an out-of-domain point ζ, so it needs each
column at ζ and the 115 at ζg. Until now the proof also sent the other 278 columns at ζg, and the
verifier observed them in the transcript and folded them into the FRI batch, though no constraint
reads them.

**What changed.** The prover commits the trace as two matrices in **one** salted Merkle tree: the
115 columns read on the next row first, then the other 278 (a leaf is still one row and its salt,
`keccak(read part ‖ other part ‖ salt)`). The first matrix is opened at ζ and ζg, the second at ζ
only.

**Canonical order, from the AIR.** Which columns are "read on the next row" comes from the AIR's
symbolic constraints (`TraceSplit::of` in `crates/p00r-stark/src/zk.rs` walks them), never from the
prover, and both are ascending. The transcript observes exactly what the proof sends, in one fixed
order:

| Section of the out-of-domain values | Values | Bytes |
|---|---:|---:|
| The 115 read columns at ζ | 115 | 1,840 |
| The same 115 at ζg | 115 | 1,840 |
| The other 278 columns at ζ | 278 | 4,448 |
| The quotient round at ζ (16 masked chunks × 4 + 4 randomizer columns) | 68 | 1,088 |
| **Total** (was 854 values, 13,664 B) | **576** | **9,216** |

The FRI batch uses Plonky3's powers of α in the same order, so the Solidity verifier computes the
reduced opening as

  ro(x) = (A(x) + B(x) + Q(x) − c₁)/(x − ζ) + (α^115·A(x) − c₂)/(x − ζg),

with A the read columns, B the others, Q the quotient round, and c₁, c₂ the sums of the opened values
as they lie in calldata. PQ9's Fibonacci verifier passes "every column is read", which is the old
layout byte for byte.

**Every proof is 4,448 B shorter** (278 values × 16 B), whatever its query indices.

### 2.1 Soundness

The constraints and the quotient are unchanged; the verifier checks the same identity at ζ with the
same values. The DEEP/FRI batch now combines 576 opened values instead of 854. In the study's
security model (`scripts/pq13/gas_study.py`, `bits()`) that only moves the batching term:

| Bits | Before F | After F |
|---|---:|---:|
| Conjectured (ethSTARK) | 100 | **100** |
| Provable, Johnson bound (21 queries, blowup 16, 16 grinding bits) | 53.3 | **53.3** |
| Provable, unique decoding | 35.2 | **35.2** |
| Johnson cap from the batching term | 74.8 | 75.4 (+0.6) |
| Unique-decoding cap from the batching term | 102.9 | 103.4 (+0.5) |

The binding terms (queries, blowup, grinding, extension degree) are unchanged, so the security
numbers are unchanged; the caps they do not reach rise a little. Queries, blowup, grinding and the
extension degree are not touched.

### 2.2 Zero knowledge (re-checked against the masking record)

The [masking record](RECORD-pq13-zk-masking-2026-12-04.md) §3–4 gives the simulator: draw the trace
openings at ζ, ζg and at the query points x_j, g·x_j uniformly (the 64 blinding rows make 50 base
functionals per column uniform: ζ and ζg, 4 each, and 21 × 2 query points), compute Q(ζ) and
Q(x_j) from them, draw the masked chunks and the randomizer subject to their relations, salted
leaves for the rest. **After F the proof reveals a strict subset of what it revealed before**: the
278 dropped values at ζg are gone, nothing new is sent. For a read column the simulator still needs
the same 50 functionals (ζ, ζg, x_j, g·x_j); for an unread column it needs at most 46 (ζ, and,
counted conservatively, x_j and g·x_j for the 21 queries; ζg is no longer shown). Either set is a
subset of the 50 the masking record's rank check already found independent on 64 blinding rows
(200/200 draws, at least 14 rows spare), so the same blinding covers it. The masked quotient chunks are unchanged. The randomizer still has
its own powers of α (shifted by the new order, not shared with any trace column), so the batched
DEEP polynomial stays uniformly masked. The salted leaves are unchanged. **No loss of zero
knowledge**, so F shipped. As in the masking record, this is our reading of the construction, not
a reviewed proof.

### 2.3 F, measured

| What (F alone; before is main 71194584) | Before | After F | Change |
|---|---:|---:|---:|
| Out-of-domain values in a proof | 854 (13,664 B) | **576 (9,216 B)** | −4,448 B |
| Pool proof, mean of random query draws | 73,134 B | **68,686 B** | −6.1 % |
| `verifyTransact` at the mean proof (corpus fit, §4) | 6,389,927 | **6,080,127** | −309,800 (−4.8 %) |
| Transfer receipt at the mean proof (model, §4) | 8,098,925 | **7,726,485** | −372,440 (−4.6 %) |

The study had counted F at −510 k gas (the bytes plus the batch terms); measured, −372 k. Part of
the saving went into the verifier's code: the reduced opening now walks three segments of each
row (read columns, other columns, quotient) instead of two.

## 3. D: the fused constraint program

`PoolStarkVerifier._evalConstraints` runs a straight-line program generated from the AIR
(`crates/p00r-pool-stark/src/evalgen.rs`, `poolgen sol`): each distinct subexpression is a record
(op, a, b), its result stored in a memory slot. The gas study measured the interpreter's dispatch
(read the record, load two slots, branch, store) at 1.64 M of the 3.34 M gas the program took, and
estimated that fusing records would save about 0.6 M.

**What changed (generator only; the generated file is regenerated, never edited).**

- **Fused records.** A value used exactly once, by an operation that adds, multiplies or subtracts
  it, is not stored: the two operations share one 7-byte record `outer(inner(a, b), c)`. The
  matching is a maximum matching on the single-use edges, taken greedily from the leaves in the
  tape's dependency order; constraint outputs are never fused away.
- **The S-box as one record.** The Poseidon2 S-box `x^7` (`x2 = x·x; x3 = x2·x; x3·x3·x`, four
  records on the tape, the inner values used nowhere else) is one record.
- The values computed are the tape's, in the same order; only the encoding changes. The Rust
  runner of the blob (`Encoded::run`) is compared with the tape's fold at random points, the tape
  with the AIR's symbolic constraints, and the drift test with the committed contract.

| Program | Before D | After D |
|---|---:|---:|
| Records | 5,554 | **2,991** (1,924 fused, 213 S-boxes) |
| Memory slots | 6,368 (203,776 B) | **3,805** (121,760 B) |
| Data blob | 30,088 B in 2 data contracts | **21,121 B in 1** |

| D alone (forge, the same fixture before and after) | After F | After D | Change |
|---|---:|---:|---:|
| `_evalConstraints` alone (`PoolStarkVerifierGas`) | 3,305,425 | **3,103,707** | −201,718 (−6.1 %) |
| `verifyTransact` alone | 6,093,172 | **5,856,185** | −236,987 (−3.9 %) |
| Transfer, execution (in-test call) | 6,596,005 | **6,359,018** | −236,987 |
| Withdrawal, execution (in-test call) | 6,699,965 | **6,465,478** | −234,487 |

**Why less than the estimate.** The study measured the interpreter's dispatch at 1.64 M gas and
expected fusion to remove about 0.6 M. Fusion halved the records (−2,563) and the memory, but
saved about 80 gas a removed record: decode, two loads, the branch and the store. Each fused record
still pays both field operations, and those (an extension multiplication is 16 products and 4
reductions, called as a function) are most of the 3.1 M left. The fold of the 669 constraints with
powers of α is untouched. Cutting further means cheaper field arithmetic, not a smaller program.
The extra memory saving (6,368 → 3,805 slots, 82 kB less) is in these numbers; it overlaps the
study's option C (16-byte slots), which now has less to save.

## 4. Gas and calldata, before and after

**Before** is main 71194584 (savings A, B and H), from [the H record](RECORD-pq13-gas-savings-h-2026-12-05.md).
The receipts are from `scripts/pq13/dry-run.sh` on a local 84532 anvil; the dry run proves fresh,
so its proofs draw their own query indices (each one's length below). F and D share the same
fixtures (D does not change the prover).

| What | Before (H) | After F | After F + D |
|---|---:|---:|---:|
| Transfer proof, fixture | 72,217 B | 68,361 B | 68,361 B |
| Transfer proof, mean of random draws | 73,134 B | **68,686 B** | **68,686 B** |
| `verifyTransact` alone (forge, fixture) | 6,394,905 | 6,093,172 | **5,856,185** |
| `verifyTransact`, the corpus's 6 valid proofs | 6,318,111–6,408,776 | 5,913,101–6,093,184 | **5,678,791–5,858,697** |
| `verifyTransact` fit over those 6 proofs | 4,407,995 + 27.1 gas a byte | 4,019,547 + 30.0 (R² 0.998) | 3,783,092 + 30.1 (R² 0.999) |
| Transfer, execution (forge, in-test call, fixture) | 6,905,161 | 6,596,005 | **6,359,018** |
| Withdrawal, execution (forge, in-test call, fixture) | 6,967,607 | 6,699,965 | **6,465,478** |
| Transfer, dry-run receipt | 7,937,909 (72,644 B; proof 69,397 B) | 7,588,439 (68,932 B; proof 65,685 B) | 7,505,958 (72,356 B; proof 69,097 B) |
| Withdrawal, dry-run receipt | 8,160,500 (76,580 B; proof 73,321 B) | 7,721,585 (70,916 B; proof 67,673 B) | 7,558,251 (72,580 B; proof 69,337 B) |
| **Transfer receipt at the mean proof (model)** | **8,098,925** (76,381 B) | **7,726,485** (71,933 B) | **7,487,011** (71,945 B) |
| PQ9 Fibonacci, `verifyAndLog` receipt (84532 anvil; 42,372 B) | 2,197,850 | 2,229,602 | 2,229,602 (D does not touch it) |
| PQ9 Fibonacci, `verify` (forge, in-test) | 1,504,444 | 1,536,196 | 1,536,196 |
| `PoolStarkVerifier` deploy, dry-run receipt | | 9,165,130 | **7,170,094** (one data contract fewer) |

**Readings.**
- **The model.** Each dry run's proof is a draw: F's transfer was a short one (65,685 B), D's a
  long one (69,097 B). As in the H record, the "model" row moves each dry-run transfer to the
  mean proof at 16 gas (calldata) plus the fitted execution gas per byte (30.0 after F, 30.1 after
  D). The 12 B between F's and D's model calldata is the dry runs' extData, not the proof.
- **F, per proof:** −4,448 B always; −372,440 gas at the mean (receipt, calldata included).
- **D, per proof:** 0 B; −239,474 gas at the mean (receipt), −236,987 on the forge fixture.
- **PQ9 pays a little for F.** Its trace is fully read on the next row, so its layout is
  unchanged, but it now runs the three-segment row loop with an empty middle segment and a third
  `_lazySum`: +31,752 gas a verification (+2.1 %). Not worth a second code path in the shared
  verifier, whose bytes the pool verifier needed after F.

## 5. In dollars, per transaction

| | Base: L2 gas | Base: L1 data fee | **Base total** | **Arbitrum One** |
|---|---:|---:|---:|---:|
| Transfer before, at the mean proof (8,098,925; 76,381 B) | $0.0848 | $0.0792 | **$0.1640** | **$0.611** |
| Transfer after F, at the mean proof (7,726,485; 71,933 B) | $0.0809 | $0.0746 | **$0.1555** (−5.2 %) | **$0.579** (−5.2 %) |
| Transfer after F + D, at the mean proof (7,487,011; 71,945 B) | $0.0784 | $0.0746 | **$0.1530** (−6.7 %) | **$0.571** (−6.5 %) |
| Transfer after F + D, the dry run (7,505,958; 72,356 B) | $0.0786 | $0.0750 | $0.1536 | $0.573 |
| Withdrawal before, the dry run (8,160,500; 76,580 B) | $0.0854 | $0.0794 | $0.1649 | $0.614 |
| Withdrawal after F + D, the dry run (7,558,251; 72,580 B) | $0.0791 | $0.0753 | **$0.1544** (−6.4 %) | **$0.576** (−6.2 %) |

On Base the L1 data fee is now about half the price; F cut it, D cut only the L2 gas. Against the
study's S3 target (6.76 M gas, 71,765 B, $0.1452 on Base, $0.546 on Arbitrum) the transfer is
0.73 M gas and $0.008 away (§9).

## 6. Contract sizes

| Contract | Runtime: H → F → F + D (limit 24,576) | Margin | Initcode: H → F → F + D (limit 49,152) | Margin |
|---|---|---:|---|---:|
| `PoolStarkVerifier` | 10,731 → 11,222 → **11,341 B** | 13,235 B | 48,270 → 48,834 → **37,931 B** | **11,221 B** |
| `FibStarkVerifier` | 10,398 → 10,874 → 10,874 B | 13,702 B | 11,439 → 12,000 → 12,000 B | 37,152 B |

F alone grew the shared verifier by about 490 B (the next-row width, the three-segment row loop,
the third sum) and left the pool verifier **318 B** under the initcode limit. D then took 8,967 B
out of the constraint program's data (30,088 → 21,121 B; fused records are 7 bytes for what took
10), which now fits one data contract: the margin is 11,221 B. Sizes are from the forge artifacts;
the dry runs' deploys sent the same initcode (48,834 B after F, 37,931 B after D).

## 7. The differential corpus

`verdiff gen ../../contracts/test/fixtures/stark/differential 3 20261205`
(`crates/p00r-pool-stark/src/bin/verdiff.rs`) was regenerated for F's layout (out-of-domain offsets
now 16·(393 + 115 + 68) bytes long). Every old class was kept and moved to the new offsets. Three
classes are new, for what F made attacker-visible:

| Class (new) | Cases | Refused, Solidity / Rust | Refused by (Solidity) |
|---|---:|---:|---|
| 39 a ζg value of a column the constraints do not read there, sent (in column order or at the end of the section; its ζ value, zeros, or a neighbour's ζg value; with the length kept or not; re-ground or not) | 168 | 168 / 168 | out-of-domain check 168 |
| 40 a ζg value the constraints read, dropped (first, last and random read columns; zeros appended, or a zero put at the end of the trace section and re-ground) | 72 | 72 / 72 | out-of-domain check 24, non-canonical word 48 |
| 41 out-of-domain values reordered (two ζg values swapped; a read and an unread column's ζ values swapped; the ζ and ζg sections of the read columns exchanged; the unread columns before the ζg section; the ζ section in the AIR's column order; each plain and re-ground) | 72 | 72 / 72 | out-of-domain check 72 |
| **All 42 classes** | **4,309** | **4,303 / 4,303** (+ 6 valid, accepted by both) | **0 disagreements** |

D changes no byte an attacker sends (the program is in the contract), so it has no new class; the
same corpus was run again as a regression.

Full runs, `VERDIFF_STRIDE=1 forge test --match-path test/stark/PoolVerifierDifferential.t.sol --gas-limit 9223372036854775807`:

| Base proof | Accept gas after F | Dearest refusal | Accept gas after D | Dearest refusal |
|---|---:|---:|---:|---:|
| 0 (transfer, repeated index) | 6,014,864 | 6,006,164 | 5,777,965 | 5,771,777 |
| 1 (withdrawal, repeated index) | 5,913,101 | 5,911,895 | 5,678,791 | 5,677,597 |
| 2 (transfer) | 6,085,587 | 6,084,498 | 5,851,100 | 5,850,022 |
| 3 (withdrawal) | 6,093,184 | 6,091,749 | 5,858,697 | 5,857,273 |
| 4 (transfer) | 6,079,706 | 6,078,510 | 5,845,219 | 5,844,034 |
| 5 (withdrawal) | 5,996,959 | 5,995,758 | 5,762,560 | 5,761,371 |

Every refusal is below the acceptance of the proof it was made from (by 1,078 to 8,700 gas; the
dearest overall drops the last node of the last FRI layer's multi-proof, class 31, caught at that
layer's root). Rust judged the 4,309 cases in 7.8 s (4
threads), forge in 71 s after F and 77 s after D. 39 generated mutations were no-ops (the same
bytes as their base) and were dropped.

## 8. Verification

| Check | After F | After F + D |
|---|---|---|
| `cargo test` in `crates/p00r-stark` | release: 16 passed (11 unit, among them the new `only_the_columns_read_on_the_next_row_are_opened_at_zeta_next`: an AIR reading 2 of 3 columns on the next row; its calldata round trip; refused with an extra ζg value, a dropped one, two swapped, or the AIR's column order; 5 integration). The release doc-test fails to compile, as on main | debug: 16 passed |
| `cargo test` in `crates/p00r-pool-stark`, debug and release | 26 passed, 1 ignored (the prove-time bench) each; includes the drift test | 26 passed, 1 ignored each; the drift test pins the regenerated contract, `the_blob_folds_like_the_tape` runs the fused blob against the tape |
| `crates/p00r-pool-wasm`: `cargo test --release --locked`, then `build.sh` | 4 passed; WASM 930,308 B (289,595 gzip) | 4 passed |
| forge: pool, verifier and packing suites | 38 passed | 38 passed |
| forge, full suite | the first 54 suites passed, then the run hit its 50-minute timeout (the compile alone took 33 minutes on the shared PC); not re-run at this commit | 152 suites: **1,187 passed, 0 failed, 2 skipped** (both gated by environment, as on main) |
| Differential corpus, full run | §7: 0 disagreements | §7: 0 disagreements |
| `scripts/pq9/dry-run.sh` (local 84532 anvil) | deploy and `verifyAndLog` status 1 (42,372 B) | not re-run: D does not change `FibStarkVerifier` (same bytecode) |
| `scripts/pq9/mutations.py` against a `FibStarkVerifier` on a local 84532 anvil | real proof true; `QueryOpeningMismatch(0)`, `FriFoldMismatch(3)`, `OodEvaluationMismatch()` | not re-run (same bytecode) |
| `scripts/pq13/dry-run.sh` (local 84532 anvil) | every receipt status 1; 3 deposits, a transfer and a withdrawal landed; the 3 mutations refused | the same |
| `web/app/run-pool.sh` (local anvil, headless Firefox) | not run separately | **gate: pass, 47 of 47** (8 proofs made in the tab, median 233 ms; in-browser transfers 7.40–7.57 M gas, 71.3–72.7 kB of calldata, all four demo assets). The first run failed 1 of 47, a check that predates F and D (below) |

**A web check fixed on the way.** `run-pool.sh` first failed one check: "the same transfer
proven twice gives two different proofs" compared the two proofs' public arguments including
the proof's length. Since saving H the length follows the query indices, so two proofs of one
statement can differ in length; the H record fixed the same comparison in the Rust test but did
not run the web gate. `web/app/pool-worker.js` now leaves the length out, as the Rust test does
(the two proofs differed in 68,423 of 69,156 bytes; nothing else changed). F and D did not cause it.

All of it ran on a local machine; the anvils were started by the scripts (or by a wrapper for
`mutations.py`) and stopped by their PIDs.

## 9. What is left of S3, and what this leaves open

- **C (16-byte slots) and E (one batched inversion for the DEEP denominators)** are the S3
  pieces still open, both verifier-only. The study counted them at about −90 k and −160 k gas; C
  now has less to save, since D already cut the program's memory by 40 %.
- **The gap to the S3 target** is about 0.73 M gas: D's shortfall against its estimate (−0.24 M
  measured, −0.6 M estimated), F's (−0.37 M against −0.51 M), and C and E. With C and E as
  estimated, a transfer would land near 7.24 M gas and $0.150 on Base.
- **Cheaper field arithmetic** is where the constraint program's gas now is (§3): for example
  products of base-field constants folded into the records, or a Karatsuba-style extension
  product. Not studied yet.
- **The masking record's rank test** still checks 50 functionals for every column; after F an
  unread column needs at most 46 of them, a subset, so the test still covers it (§2.2). The claim
  remains our reading of the construction, not a reviewed proof.
- **The browser module** grew from 909,384 B (the H record) to 930,308 B (289,595 gzip): the
  symbolic walk that finds the read columns is now linked into the prover. Not trimmed.

## 10. Reproduce

```
cd crates/p00r-stark && cargo test --offline
cd ../p00r-pool-stark && cargo test --offline --release
cargo run --offline --release --bin poolgen -- sol ../../contracts
cargo run --offline --release --bin verdiff -- gen ../../contracts/test/fixtures/stark/differential 3 20261205
cd ../../contracts
VERDIFF_STRIDE=1 forge test --offline --match-test test_differentialCorpus --gas-limit 9223372036854775807 -vv
cd .. && scripts/pq9/dry-run.sh && scripts/pq13/dry-run.sh
```
