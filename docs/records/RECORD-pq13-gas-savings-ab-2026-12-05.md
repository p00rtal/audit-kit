# Record: the first two gas savings in the pool's STARK verifier (PQ13, 2026-12-05)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

> **Record as of 2026-12-05. Not updated since.** Later decisions may have changed what it says;
> [`DECISIONS.md`](../DECISIONS.md) has what holds now.

**Stage: local testing.** Built on this PC (shared with a container rehearsal and another agent)
on the branch `worktree-agent-a2dd870d18b6a79cd`, off main 8affb3a4. Nothing was deployed outside
a local anvil and nothing was broadcast to any real network. **Every economic number is in ETH and USD
only**, with the 2026-12-03 price snapshot the [gas study](RECORD-pq13-gas-study-2026-12-05.md)
uses (on Base 1 M gas is $0.0105; on Arbitrum $0.0325).

**Follows** [the gas study](RECORD-pq13-gas-study-2026-12-05.md) (§3: savings A and B, the first
two pieces of stack S3, the target for the invite-only beta).

## 1. What changed

Two changes in `contracts/src/stark/StarkVerifier.sol`, the hand-written verifier that the
generated `PoolStarkVerifier` (and PQ9's `FibStarkVerifier`) inherit. The generator
(`crates/p00r-pool-stark/src/evalgen.rs`, `poolgen sol`) does not emit this code: it was re-run
and produced `PoolStarkVerifier.sol` byte for byte unchanged (its drift test passes).

| Saving | Where | What it does |
|---|---|---|
| **A. Packed powers** | `_dotRow`, per query: the trace row (393 values) and the quotient row (68) combined with powers of the batching challenge | Each power is kept as two words with two coefficients each, in 128-bit lanes. One multiplication handles two coefficients; the lanes are split and reduced once, at the end. Eight row values are read per calldata word. |
| **B. Lazy reduction** | `_reducePrep`, once a proof: the powers and the two constant sums over the 854 opened values | The sums are kept unreduced (two to a word, 128-bit lanes) and reduced once per section instead of after every term. |

**Same answers, by construction.** Both compute the same integers as before and reduce them at
the end, so every intermediate value the verifier compares (c1, c2, alpha^W, each row's
combination) is bit for bit the earlier one. Proof format, transcript, security parameters (blowup
16, 21 queries, 16 grinding bits: 100 conjectured / 53.3 Johnson / 35.2 unique-decoding bits) and
zero knowledge are unchanged. No prover change.

**A deviation from the study's prototype.** The study packed four 64-bit lanes into one word and
bounded a lane by 4 (p − 1)² < 2^64. That bound assumes the row values are below p, but the
verifier does not check query rows for canonicity (they are only hashed into the Merkle leaf). A
dishonest prover can send a 32-bit value up to 2^32 − 1, and then 4 (2^32 − 1)(p − 1) > 2^64: a
lane would carry into its neighbour and the verdict could change. The production version uses
128-bit lanes instead, which hold any 32-bit row value with room to spare, and was measured
faster than the prototype anyway (below).

## 2. The overflow bounds

Stated in the code comments; tested in `contracts/test/stark/StarkVerifierPacking.t.sol`.

| Accumulator | One term adds at most | Lane | Safe for | Pool's largest |
|---|---|---|---|---|
| A, `_dotRow` | (2^32 − 1)(p − 1) < 2^63 (any 32-bit row value times a canonical coefficient) | 2^128 | count < 2^65 terms | 393 |
| B, `_lazySum` | 34 products < 2^63 each, so < 2^69 (lane u0: a0 y0 + 11 (a1 y3 + a2 y2 + a3 y1)) | 2^128 | count < 2^59 terms | 393 per section, 854 in all |

The tests compare both helpers with a term-by-term reduced reference at 0, 1, p − 2, p − 1, p,
p + 1, 2^31, 2^31 − 1, 2^32 − 2, 2^32 − 1 for row values and power coefficients, at counts that
hit both the 8-value loop and the remainder (1, 7, 8, 9, 68, 393), with distinct lanes, and at the
largest accumulations: 8,192 row values of 2^32 − 1 times powers of p − 1 (20× the pool), and
4,096 terms of y = 2^32 − 1 in every coefficient times powers of p − 1 (4.8× the pool), checked
against the closed form. Plus 512 fuzz runs each.

## 3. Gas, before and after

All measured on this PC, same fixtures, same proofs.

| What | Before | After | Change |
|---|---:|---:|---:|
| `verifyTransact` alone (forge) | 7,759,002 | **6,375,816** | −1,383,186 (−17.8 %) |
| of which A only (B left out) | | 6,528,334 | −1,230,668 |
| of which B on top of A | | | −152,518 |
| Transfer, execution (forge, in-test call) | 8,343,090 | **6,959,904** | −1,383,186 |
| Withdrawal, execution (forge, in-test call) | 8,493,577 | **7,110,391** | −1,383,186 |
| Transfer, dry-run receipt (84532 anvil, `scripts/pq13/dry-run.sh`) | 9,939,570 | **8,557,376** | −1,382,194 (−13.9 %) |
| Withdrawal, dry-run receipt | 9,986,861 | **8,604,110** | −1,382,751 (−13.8 %) |
| 21 trace-row combinations, isolated (393 values each) | 1,696,948 | **621,147** | −63 % (study prototype: 678,078) |

Calldata is unchanged (106,692 B a transfer). B saved less than the study's isolated 0.25 M: the
first version, a straight copy of the prototype, made the verifier **260 k gas dearer** in
production (most likely the IR compiler moving its 22 live variables to memory; not
inspected); split into two small functions with packed lane sums it saves 152 k. The "before" receipts are from the
[zero-knowledge record](RECORD-pq13-zk-masking-2026-12-04.md) (same code as main 8affb3a4,
whose forge figure 7,759,002 this run reproduced exactly).

**In dollars, per transfer:**

| Chain | Before | After | Change |
|---|---:|---:|---:|
| Base (L2 gas + L1 data fee) | $0.2145 | **$0.2000** | −$0.0145 (−6.8 %) |
| Arbitrum One | $0.808 | **$0.763** | −$0.045 (−5.6 %) |

The L1 data fee (about half the Base price) does not move: these savings are execution only.
Multi-proofs (saving H, next in S3) are the ones that cut bytes.

## 4. Verification

| Check | Result |
|---|---|
| forge, full suite | 151 suites: **1,173 passed, 0 failed, 1 skipped** (1,174; the skip is as on main). Includes the sampled differential run and the new tests |
| forge, new boundary tests (`StarkVerifierPacking.t.sol`) | 8 passed (6 unit, 2 fuzz × 512 runs) |
| forge, pool and verifier suites (`PrivatePoolV2`, `FibStarkVerifier`, `PoolStarkVerifierGas`) | 29 passed, 0 failed; the named mutations refused with their named errors |
| Differential corpus (branch `worktree-agent-aee005d7e46dd7b52`, commit 381e254a; full run, `VERDIFF_STRIDE=1`) | 3,483 cases: **6 valid accepted, 3,477 mutations refused, 0 disagreements** with the Rust verifier. Accepts 6,344,315–6,352,112 gas (were 7,727,501–7,735,298); dearest refusal 6,343,310 (was 7,726,493): still below every acceptance. Malformed ABI: all refused. The corpus pins no gas or bytecode: nothing regenerated |
| `scripts/pq9/mutations.py` against a `FibStarkVerifier` deployed on a local anvil | real proof true; query opening, FRI fold, public input reverted with `QueryOpeningMismatch(0,0)`, `FriFoldMismatch(0,3)`, `OodEvaluationMismatch()` |
| `scripts/pq13/dry-run.sh` (local 84532 anvil) | every receipt status 1; 3 deposits, transfer and withdrawal landed; 3 mutations refused |
| `cargo test` in `crates/p00r-stark`, debug and release | 11 passed, 0 failed (6 unit, 5 integration). In release the doc-test step fails to compile (`DebugConstraintBuilder` exists only in debug builds of `p3-uni-stark`); there are no doc tests, `src/lib.rs` is unchanged, it happens on main too |
| `cargo test` in `crates/p00r-pool-stark`, debug and release | 26 passed, 0 failed, 1 ignored (the prove-time bench) each; includes the drift test of the generated verifier |

## 5. Contract sizes

| Contract | Runtime before → after (limit 24,576) | Margin | Initcode before → after (limit 49,152) | Margin |
|---|---|---:|---|---:|
| `PoolStarkVerifier` | 9,975 → 10,898 B | 13,678 B | 47,563 → **48,514 B** | **638 B** |
| `FibStarkVerifier` | 9,645 → 10,570 B | 14,006 B | 10,735 → 11,688 B | 37,464 B |
| `PrivatePoolV2` | 7,368 B (unchanged) | 17,208 B | 8,842 B | 40,310 B |
| `P00rtalEscrow` | 23,422 B (unchanged) | 1,154 B | 39,046 B | 10,106 B |
| `P00rtalEscrowExt` | 21,786 B (unchanged) | 2,790 B | 41,552 B | 7,600 B |
| `P00rtalEscrowExt2` | 11,343 B (unchanged) | 13,233 B | 15,438 B | 33,714 B |

**The tight one is `PoolStarkVerifier`'s initcode: 638 B left** (was 1,589). The unrolled
8-value loop costs about 0.9 kB of code. The next S3 pieces must keep it in view: the fused
program (D) changes the generated data blob that dominates the initcode, and can buy room back;
the loop can also be unrolled 4 instead of 8 if needed.

## 6. Reproduce

```
cd contracts
forge test --offline --match-path 'test/{private/PrivatePoolV2,private/PoolStarkVerifierGas,stark/FibStarkVerifier,stark/StarkVerifierPacking}.t.sol' -vv
VERDIFF_STRIDE=1 forge test --offline --match-path test/stark/PoolVerifierDifferential.t.sol --gas-limit 9223372036854775807 -vv
cd .. && scripts/pq13/dry-run.sh
```

## 7. What is left of S3

In the study's order of work: multi-proofs (H, calldata format v2, −30 kB), then opening at ζg
only the 115 columns read there (F), then the fused constraint program (D); C (16-byte slots) and
E (one batched inversion for the DEEP denominators) are small verifier-only steps that can go with
any of them.
