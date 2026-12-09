# Record: Merkle multi-proofs in the STARK verifiers, calldata format v2 (PQ13 gas saving H, 2026-12-05)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

> **Record as of 2026-12-05. Not updated since.** Later decisions may have changed what it says;
> [`DECISIONS.md`](../DECISIONS.md) has what holds now.

**Stage: local testing.** Built on this PC (12 threads, shared with other agents; every heavy step
waited for a 1-minute load below 9) on the branch `worktree-agent-a8a95759113a4e8ce`, off main
34d85db5. Nothing was deployed outside a local anvil, nothing was broadcast to any real network,
no key was used. **Every economic number is in ETH and USD only**, with the 2026-12-03 price snapshot of
the [gas study](RECORD-pq13-gas-study-2026-12-05.md): ETH $1,615.48; Base 0.00648 gwei a gas plus
0.642 gwei a calldata byte (L1 data fee); Arbitrum 0.0201 gwei a gas plus 2.82 gwei a byte.

**Follows** [savings A and B](RECORD-pq13-gas-savings-ab-2026-12-05.md) (stack S3 of the gas
study, the target for the invite-only beta) and [the differential corpus](RECORD-pq13-verifier-differential-2026-12-05.md).

## 1. Summary

| Question | Answer |
|---|---|
| What changed | Each of the 9 Merkle trees a proof opens (trace, quotient, 7 FRI layers) now sends **one multi-proof** for all its queries instead of one path per query: a node shared by two paths is sent once, a node the verifier can compute from opened leaves is not sent, and a row opened by two queries is sent once. Same proof system, same values opened |
| Pool transfer proof | **103,433 B → 72,217 B** (the fixture; −30.2 %). The length now depends on the query indices: over 100,000 random draws, mean **73,134 B**, 99 % below 75,385 B, never above 76,313 B (−26 % at worst) |
| PQ9's Fibonacci proof | **80,333 B → 42,125 B** (the fixture; −47.6 %); mean over random draws 40,713 B |
| Per transfer, Base | **$0.2002 → $0.1640** (−18 %), at the mean proof. Arbitrum **$0.764 → $0.611** (−20 %) |
| Security parameters | unchanged: blowup 16, 21 queries, 16 grinding bits; **100 conjectured / 53.3 Johnson / 35.2 unique-decoding bits** |
| Zero knowledge | unchanged: the leaves stay salted, the same values are opened. A repeated index sends its row once; the two copies were byte for byte the same |
| Differential corpus | **3,997 cases** (6 valid, 3,991 mutations in 38 classes, 8 of them new for multi-proofs): **0 disagreements**, **0 mutations accepted** on either side, every refusal cheaper than accepting the same proof |
| Bytecode | `PoolStarkVerifier` initcode **48,270 B: 882 B left** of 49,152 (was 638 left). No trade needed |
| Shared with PQ9 | yes: one code path in `StarkVerifier`, so both verifiers use format v2 (§6) |

## 2. How a multi-proof works

A Merkle proof for one leaf is the list of its siblings, one per level, from the leaf to the root.
Twenty-one queries into a tree of 2,048 leaves send 21 × 11 = 231 siblings, but their paths meet
near the root: the top levels hold the same nodes for many queries, and where two queried leaves
are neighbours, each is the other's sibling and needs no sending at all.

The multi-proof sends each needed node once, in one fixed order:

1. The indices come from the transcript (Fiat-Shamir), as before. Both sides sort them and drop
   repeats; the prover never chooses the order.
2. Level by level from the leaves up, and within a level in ascending order: for each node the
   verifier can compute, its sibling is read from the proof **only if** the verifier cannot
   compute that sibling itself.
3. After the last level one node is left; it must equal the committed root.

So the count of nodes is fixed by the indices: at a level with |S| computable nodes that merge
into |S'| parents, 2|S'| − |S| nodes are read. The verifier computes the expected proof length
from the indices and refuses any other length before it reads a node.

FRI layers work the same way on pairs of positions: a layer's sibling value is sent only when a
pair has one queried position; when both are queried, both values are already known.

**Layout, format v2:**

| Part | Bytes (pool, 21 distinct indices) |
|---|---:|
| Header: degree, two roots, out-of-domain values, 7 FRI roots, final value, grinding nonce (unchanged) | 13,973 |
| One trace row and one quotient row (with their salts) per distinct index, ascending | 21 × 1,876 = 39,396 |
| Trace multi-proof, then quotient multi-proof | 2 × 115 × 32 = 7,360 |
| Per FRI layer: the sibling values, then the layer's multi-proof | 110 × 16 + 304 × 32 = 11,488 |
| **Total (the fixture)** | **72,217** (was 103,433) |

## 3. What protects it

| Requirement | How it is met | Tested by |
|---|---|---|
| Every opened leaf bound to its root | The verifier hashes each row into its leaf and folds all leaves into one root per tree; any changed row, salt, node or sibling value changes that root | classes 11–18, 31–38 |
| Canonical order, from the transcript | Indices sampled from the transcript, then sorted and de-duplicated on both sides. The prover's bytes carry no index | classes 22 (rows in the transcript's order), 33, 34, 37 |
| Repeated query indices | A repeated index is opened once; all 21 draws are still checked (the same leaf). The corpus has two proofs whose transcript drew an index twice (1 in 10 pool proofs do: 9.7 % over 100,000 draws) | class 35, bases 0 and 1 |
| Surplus or missing nodes | The verifier computes the exact length from the indices and refuses any other (`InvalidProofShape`). With the length restored by padding, the misplaced bytes break a root | classes 31, 32, 36, 38 |
| One encoding only | Solidity: every byte is read at a place fixed by the indices, so any other encoding fails a hash. Rust: the reader expands the multi-proofs to Plonky3's per-query paths, verifies, and **re-encodes**; the bytes must equal the input | the Rust tests; every class |
| Field words | Every FRI sibling value checked below p (`NonCanonical`), as before | class 17 |

Errors changed with the format: `QueryOpeningMismatch(uint256 round)` (0 trace, 1 quotient),
`FriFoldMismatch(uint256 layer)` and `FinalPolyMismatch()`, since a failure is no longer tied to
one query. The checks run in v1's order (header, transcript, grinding, the exact length, then the
openings), so the earlier refusals cost what they did.

## 4. Gas and calldata, before and after

**Before** is main 34d85db5 (savings A and B), from [their record](RECORD-pq13-gas-savings-ab-2026-12-05.md).
The receipts are from `scripts/pq13/dry-run.sh` on a local 84532 anvil; the dry run proves fresh, so
its proofs have their own indices (below, each one's length).

| What | Before | After | Change |
|---|---:|---:|---:|
| Transfer proof, fixture | 103,433 B | **72,217 B** | −31,216 B (−30.2 %) |
| Transfer proof, mean of 100,000 index draws | 103,433 B | **73,134 B** (sd 1,263) | −30,299 B (−29.3 %) |
| `verifyTransact` alone (forge, fixture) | 6,375,816 | 6,394,905 | +19,089 (+0.3 %) |
| `verifyTransact`, the corpus's 6 valid proofs | 6,344,315–6,352,112 | 6,318,111–6,408,776 | about the same (mean +0.2 %) |
| Transfer, execution (forge, in-test call, fixture) | 6,959,904 | **6,905,161** | −54,743 |
| Withdrawal, execution (forge, in-test call, fixture) | 7,110,391 | **6,967,607** | −142,784 |
| Transfer, dry-run receipt | 8,557,376 (106,692 B) | **7,937,909** (72,644 B; proof 69,397 B) | −619,467 (−7.2 %) |
| Withdrawal, dry-run receipt | 8,604,110 (about 106,700 B) | **8,160,500** (76,580 B; proof 73,321 B) | −443,610 (−5.2 %) |
| Transfer receipt at the mean proof (model, below) | 8,557,376 (106,692 B) | **8,098,925** (76,381 B) | −458,451 (−5.4 %) |
| PQ9 Fibonacci, `verifyAndLog` receipt (84532 anvil) | 3,228,330 (80,580 B; before A and B) | **2,197,850** (42,372 B; A, B and H) | −1,030,480 |
| PQ9 Fibonacci, `verify` (forge, in-test) | | 1,504,444 | |

**Readings.**
- **The saving is in bytes, not in execution.** The multi-proof hashes fewer nodes, but the
  verifier now sorts the indices and keeps leaf buffers in memory, and the two about cancel. What
  drops is calldata: about 30 kB a proof, 16 gas a byte on L2 and the whole L1 data fee.
- Against the study: it estimated a 72,954-B mean proof (Monte Carlo in
  `scripts/pq13/gas_study.py`); this format's length formula over 100,000 draws gives 73,134 B
  (+0.25 %). The study also counted on less hashing gas; measured, execution did not fall.
- Execution still grows with the proof: over the corpus's 6 valid proofs `verifyTransact` costs
  4,407,995 + 27.1 gas a proof byte (R² 0.956). The "model" row moves the dry-run transfer
  (whose 69,397-B proof is a lucky draw, near the 1st percentile) to the mean proof at 16 + 27.1 gas a
  byte.
- The two forge "execution" rows fall by different amounts because the regenerated fixtures drew
  different indices (transfer and withdrawal proofs of 72,217 and 72,197 B).

**In dollars, per transaction:**

| | Base: L2 gas | Base: L1 data fee | **Base total** | **Arbitrum One** |
|---|---:|---:|---:|---:|
| Transfer before (receipt 8,557,376; 106,692 B) | $0.0896 | $0.1107 | **$0.2002** | **$0.764** |
| Transfer after, at the mean proof (8,098,925; 76,381 B) | $0.0848 | $0.0792 | **$0.1640** (−18 %) | **$0.611** (−20 %) |
| Transfer after, the dry run (7,937,909; 72,644 B) | $0.0831 | $0.0753 | $0.1584 | $0.589 |
| Withdrawal before (8,604,110; about 106,700 B) | $0.0901 | $0.1107 | $0.2007 | $0.765 |
| Withdrawal after, the dry run (8,160,500; 76,580 B) | $0.0854 | $0.0794 | **$0.1649** (−18 %) | **$0.614** (−20 %) |

The L1 data fee is now under half the Base price. The next S3 steps (F: open at ζg only the
columns read there; D: the fused constraint program) cut execution again.

## 5. Contract sizes

| Contract | Runtime before → after (limit 24,576) | Margin | Initcode before → after (limit 49,152) | Margin |
|---|---|---:|---|---:|
| `PoolStarkVerifier` | 10,898 → **10,731 B** | 13,845 B | 48,514 → **48,270 B** | **882 B** |
| `FibStarkVerifier` | 10,570 → **10,398 B** | 14,178 B | 11,688 → **11,439 B** | 37,713 B |

The first version was 251 B over the initcode limit (49,403 B): the row combination (`_dotRow`,
unrolled 8 values a step) and the leaf hash were inlined twice, once per tree. Calling each once,
from a two-step loop over the trace and the quotient rows, saved 1.1 kB (sizes from the forge artifacts; the dry run's deploy of `PoolStarkVerifier` sent 48,270 B of initcode); the verifier came out
smaller than before. No trade was needed (unrolling 4 instead of 8, or a shared library, stay
available).

## 6. One format for both verifiers

PQ9's `FibStarkVerifier` inherits the same `StarkVerifier`. Keeping v1 for it would have meant
keeping v1's query path beside v2's in the shared code, which the pool verifier's 882 B margin may
not hold (not measured: not built). Sharing the format saves bytes there too (80,333 → 42,125 B, −47.6 %; a narrow trace is
mostly Merkle nodes). So both use format v2. The PQ9 checks were updated:
`scripts/pq9/mutations.py`, `DeployStarkVerifier.s.sol` and the tests now take the mutated offsets
from the fixture's `meta.json` (`layout`, written by `p00r-stark prove`), and
`scripts/pq9/error-selectors.json` has the new selectors. The pool's fixtures carry the same
`layout` in `scenario.json` (`poolgen fixtures`).

## 7. The differential corpus, extended

`verdiff gen ../../contracts/test/fixtures/stark/differential 3 20261205`
(`crates/p00r-pool-stark/src/bin/verdiff.rs`) now reads each base proof's layout from its
transcript. History 0's two proofs are proved again until their transcript draws an index twice
(27 proofs for the 6 bases), so the corpus holds repeated indices. Two new edit operations
(delete and insert bytes) let a case drop or add a node. Every old class was kept and moved to the
v2 offsets.

Full run, `VERDIFF_STRIDE=1 forge test --match-test test_differentialCorpus --gas-limit 9223372036854775807`:

| Class (new) | Cases | Refused, Solidity / Rust | Refused by (Solidity) |
|---|---:|---:|---|
| 31 a node dropped (and the length restored, or not) | 89 | 89 / 89 | length 30, trace or quotient root 24, FRI root 35 |
| 32 an extra node (zeros, a copy, with and without the length restored) | 81 | 81 / 81 | length 30, root 33, non-canonical sibling value 18 |
| 33 two nodes swapped (same level, first and last, across trees, across FRI layers) | 72 | 72 / 72 | trace or quotient root 30, FRI root 42 |
| 34 a node moved to another query's path (same level, two levels up) | 54 | 54 / 54 | trace or quotient root 24, FRI root 30 |
| 35 a duplicated query index: a row pair sent twice (also the transcript's repeated index) | 28 | 28 / 28 | length 14, root 14 |
| 36 a node computable from the opened leaves sent, or put in a sent node's place | 77 | 77 / 77 | length 30, root 39, non-canonical 8 |
| 37 the path of a different index (an own subtree as a sibling, levels 0, 1, 4; sibling values exchanged) | 45 | 45 / 45 | trace or quotient root 33, FRI root 12 |
| 38 a FRI sibling value the verifier computes sent, or a needed one dropped | 66 | 66 / 66 | length 27, FRI root 28, non-canonical 11 |
| **All 39 classes** | **3,997** | **3,991 / 3,991** (+ 6 valid, accepted by both) | **0 disagreements** |

Gas: valid proofs 6,318,111–6,408,776; the dearest refusal is a moved node caught at the last FRI
layer, still 962 to 8,560 gas below the acceptance of the proof it was made from. The forge test
now checks refusals against their own base proof (the lengths, and so the accept gas, differ
between bases); the first full run failed the old global check (dearest refusal 6,407,625 against
the cheapest acceptance 6,318,111, which belongs to another proof), with no disagreement. Rust
judged the 3,997 cases in 9.2 s (4 threads), forge in 52 s.

## 8. Verification

| Check | Result |
|---|---|
| `cargo test` in `crates/p00r-stark`, debug and release | 15 passed (10 unit, among them the multi-proof round trip, a moved node or leaf moving the root, and a proof with repeated indices and full levels that reads back, verifies, and is refused with a row sent twice or a node too many; 5 integration). In release the doc-test step fails to compile, as on main (`DebugConstraintBuilder` exists only in debug builds of `p3-uni-stark`) |
| `cargo test` in `crates/p00r-pool-stark`, debug and release | 26 passed, 1 ignored (the prove-time bench) each; includes the drift test of the generated verifier |
| `crates/p00r-pool-wasm`: `cargo test --release --locked` (as `web/app/run-pool.sh`), then `build.sh` | 4 passed: the browser prover's calldata is checked against the pool's layout and verified by the Rust verifier on the exact bytes. One test compared the proof length of two provings of one statement; it now leaves the length out. WASM 909,384 B (282,647 gzip) |
| forge: pool, verifier and packing suites | 38 passed |
| forge, full suite | 152 suites: **1,187 passed, 0 failed, 2 skipped** (both gated by environment: the gas study, `GAS_STUDY=1`, and `test_burn_root_real_tool`); includes the sampled differential run |
| Differential corpus, full run | §7 |
| `scripts/pq9/dry-run.sh` (local 84532 anvil) | deploy and `verifyAndLog` status 1; 42,125-B proof; the three simulated mutations refused |
| `scripts/pq9/mutations.py` against a `FibStarkVerifier` on a local 84532 anvil | real proof true; `QueryOpeningMismatch(0)`, `FriFoldMismatch(3)`, `OodEvaluationMismatch()` |
| `scripts/pq13/dry-run.sh` (local 84532 anvil) | every receipt status 1; 3 deposits, a transfer and a withdrawal landed; the 3 mutations refused |

**Not moved.** The gas-study prototypes in `contracts/test/gasstudy/` (skipped unless
`GAS_STUDY=1`) still read format v1 offsets; they are the study's record, not production.

## 9. What changed, file by file

| Where | Change |
|---|---|
| `crates/p00r-stark/src/multiproof.rs` (new) | the multi-proof: which nodes are sent, encode, decode |
| `crates/p00r-stark/src/calldata.rs` | format v2: `layout` from the transcript's indices, the encoder, the strict reader (expands to Plonky3's paths, then requires the canonical re-encoding), `challenges_of` |
| `contracts/src/stark/StarkVerifier.sol` | the exact length from the indices, index sort and de-duplication, `_mroot` (the multi-proof root in place), the layer-by-layer fold, the new errors |
| `crates/p00r-pool-stark` (`prover`, `scenario`, `poolgen`, `privacy`, `verdiff`), `crates/p00r-pool-wasm` | the new encoder; `calldata_layout`, `verify_calldata`; fixtures with their layout |
| Fixtures | `contracts/test/fixtures/stark/{pool-v2,fib-n10,differential}` regenerated |
| Tests and scripts | `PrivatePoolV2.t.sol`, `PoolV2Smoke.s.sol`, `FibStarkVerifier.t.sol`, `DeployStarkVerifier.s.sol`, `PoolVerifierDifferential.t.sol`, `scripts/pq9/*`, a text line in `infra/evm-private/basetest.sh` |

## 10. Reproduce

```
cd crates/p00r-stark && cargo test --offline
cd ../p00r-pool-stark && cargo test --offline --release
cargo run --offline --release --bin verdiff -- gen ../../contracts/test/fixtures/stark/differential 3 20261205
cd ../../contracts
VERDIFF_STRIDE=1 forge test --offline --match-test test_differentialCorpus --gas-limit 9223372036854775807 -vv
cd .. && scripts/pq9/dry-run.sh && scripts/pq13/dry-run.sh
```

## 11. What is left of S3

F (open at ζg only the 115 columns read there), then D (the fused constraint program); C and E
can go with either. F changes the out-of-domain section of the header, the last large block of
bytes.
