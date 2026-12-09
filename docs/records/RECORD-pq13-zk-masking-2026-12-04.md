# Record: zero-knowledge masking for the pool's hash-based proofs (PQ13, 2026-12-04)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

> **Record as of 2026-12-04 (runs into 2026-12-05). Not updated since.** Later decisions may have
> changed what it says; [`DECISIONS.md`](../DECISIONS.md) has what holds now.

**Status:** built on a branch (`worktree-agent-af62a142b3d990295`, off main 085ffae0), unaudited.
**Stage:** local testing; nothing was broadcast to any network. Gate **PQ-G13** keeps its Result
(**not run**): it is judged on main, and the founder's 84532 deploy is still to come.

**Follows** [the on-chain record](RECORD-pq13-stark-pool-contracts-2026-12-04.md) (its §3 left
the question this record answers), [the prover-side record](RECORD-pq13-stark-pool-prover-2026-12-04.md),
[the web-side record](RECORD-pq13-web-stark-pool-2026-12-04.md) and
[PQ9's verifier record](RECORD-pq9-stark-verifier-2026-12-04.md).

**Tags.** **[measured]** on this PC (12 threads, shared; 1-minute load 1–4 during the runs, after
the L-29 speedrun released its lock); **[counted]** from the code; **[derived]** from stated
formulas. Every economic number is **in ETH and USD only**, at the 2026-12-03 prices
of `an internal record` (ETH $1,615.48, Base 0.00648 gwei a gas, L1 data 0.642
gwei a byte). Data: [pq13-zk-masking-2026-12-04.json](../data/pq13-zk-masking-2026-12-04.json).

## 1. Summary

| Question | Answer | Basis |
|---|---|---|
| What was open | The proofs' trace was blinded by 64 random rows, but the quotient chunks were committed and opened unmasked, the Merkle leaves were unsalted and the FRI batch was a function of the witness: no simulator exists for those openings, so the proofs were not zero-knowledge in the standard sense | §2 |
| Did an attack work before the change? | **No.** Three observers on 96 proofs each: spent commitments recovered 0/16, slot asset read 0/16, linking two proofs of one note z = −1.30, −1.00, +0.91 (three runs); per-byte distributions of two witnesses' openings: omnibus permutation p = 0.94, 0.77, 0.10. The gap was a missing proof, not a demonstrated leak | §3, [measured] |
| What changed | Our own zero-knowledge prover and verifier (`crates/p00r-stark/src/zk.rs`): the quotient split into 16 chunks instead of 8, each committed **masked** (ePrint 2024/1037 §4.2); a 4-column **randomizer** in the FRI batch; **salted** Merkle leaves for the trace and quotient trees | §4 |
| After the change | The same observers fail (0/16, 0/16; linking z = −1.20, +0.71, +0.90; omnibus p = 0.047, 0.99, 0.81), and now the openings have a simulator: the blinding rows cover the 50 functionals per column it needs (full rank in 200/200 draws, 14 rows spare) | §3, §4 |
| Parameters | `PARAMS` unchanged: blowup 16, 21 queries, 16 grinding bits (100 conjectured bits; provable 53, Johnson). Soundness cost of the masking: **below 0.1 bit** in two terms that were already above 110 bits | §5 |
| Proof, calldata | **103,433 B** proof (+4,272, +4.3 %); **106,692 B** `transact` calldata (+4,288) | [measured] |
| Gas (dry run, 84532 anvil) | transfer **9,939,570** (−216,115, −2.1 %), withdrawal **9,986,861** (−214,912); `verifyTransact` alone 7,759,002 (−3.5 %): the chunk recombination is now O(chunks) instead of O(chunks²) with inversions | [measured] |
| Cost on Base in USD | **$0.2147** a transfer (was $0.2125): $0.104 L2 gas + $0.111 L1 data; **+$0.0022 (+1.0 %)** | [derived] from the receipts |
| Prove time, PC | medians 90.0 / 86.8 / 94.4 ms after against 81.0 / 97.7 / 97.1 ms before (three interleaved runs of 21 each; minima 71–73 against 69–74 ms): within noise, at most a few ms | [measured] |
| Contract size | `PoolStarkVerifier` runtime **9,975 B** (limit 24,576), initcode 47,563 B (limit 49,152: **1,589 B to spare**) | [measured] `forge build --sizes` |
| Tests | p00r-stark 10/0; p00r-pool-stark 25/0 (+1 ignored bench); p00r-pool-wasm 4/0; forge pool suites 14/0 (the three named mutations refused); forge full suite 1,161/0 (1 skipped); `run-pool.sh` 44/0, `run-swap.sh` 26/0; dry run: every receipt status 1, 3 mutations refused | [measured] |

## 2. Analysis: what the unmasked quotient openings could give away

Written before the change. The proof as merged: the trace T has N = 128 rows, 64 scheduled and 64
blinding rows of uniform field elements on which every constraint is off (gated by the phase
flags). The constraint polynomial C(X) = Σ_k α^(K−k) c_k(T(X), T(gX)) vanishes on the whole
128-row domain H; the quotient Q = C / Z_H has degree below 8N = 1,024 and was committed as 8
chunks q_0..q_7, q_i the interpolant of Q on the i-th coset D_i (128 points) of the quotient
domain. Opened: every trace column at ζ and ζg (extension points), every trace row at the 21 query
points x_j, every chunk at ζ and at the x_j, FRI's folded values. Merkle leaves unsalted.

**What the blinding rows covered.** A column's value at a point y is
T(y) = Σ_{r<64} L_r(y) w_r + Σ_{r≥64} L_r(y) ρ_r (w the witness, ρ uniform). The openings are
uniform whatever w is as long as the functionals "evaluate at y", restricted to the 64 blinding
rows, are linearly independent: a Cauchy-like matrix, of full rank for distinct points. Per column
the trace openings are ζ and ζg (4 base functionals each) and the 21 x_j: 29 of 64.

**What they did not cover.**
- *The quotient chunks.* Q(y) depends on T(y) and T(gy) only, so the one combination the verifier
  needs, Q(ζ) = Σ_i L_i(ζ) q_i(ζ), is fixed by the opened T(ζ), T(ζg). But a chunk value
  q_i(y) = Σ_{d∈D_i} ℓ_d(y) Q(d) combines Q on all 128 points of D_i, that is T on the 256 points
  D_i ∪ gD_i. The 8 chunks at ζ and at the 21 queries are 8 × 22 extension values (704 base
  values) that depend, through a degree-8 map, on each column at 2,048 points. 64 blinding rows
  make at most 64 functionals per column uniform, so the usual simulator (draw the openings
  uniformly) does not exist for them, and nothing bounded what the 704 values say about the witness.
- *FRI's folded values.* Each is one α-combination of all columns at points nobody opened (the
  sibling −x_j, then the fold points): 21 × 7 extension values a proof, with no randomizer in the
  batch, again functions of the witness.
- *Unsalted leaves.* A sibling's digest keccak(row) is a function of that row; it hides the row only
  while the row has high entropy (true here because of the blinding rows, not by construction).

**What an observer could do with it.** The 704 chunk values are values of degree-8 polynomials in
about 25,000 unknowns (64 × 393 blinding values; the 29 × 393 opened functionals leave about 13,700
free). A candidate-witness test (is this the note I think was spent; is the asset A or B) has to
show the system has no solution for the wrong candidate; with 704 equations in about 13,700
unknowns every candidate has solutions, and we know of no such test. §3 is what we ran.

## 3. The attacks, before and after

`crates/p00r-pool-stark/src/privacy.rs`, test `observers_before_and_after_the_masking`: for each
design, 48 proofs of witness A (two notes of 500 and 300 of asset 1) and 48 of witness B (two notes
of 9,000,000 and 12 of asset 3, other keys), the same AIR and shape. "Before" is PQ13 as merged
(blinding rows, `p00r_stark::prove`); "after" is `p00r_stark::zk`. [measured], three runs:

| Observer | Before | After |
|---|---|---|
| 1. Solve the opened `CM` columns at ζ, ζg for the two spent commitments (the attack that found the PQ13 leak) | 0/16 | 0/16 |
| 2. Read slot 0's asset off the `SA` column at ζ | 0/16 | 0/16 |
| 3. Link: equal low bytes at equal positions, same-note pairs against different-note pairs, over the trace and quotient openings (1/256 = 0.00391) | 0.00382 vs 0.00397 (z −1.30); runs 2, 3: z −1.00, +0.91 | 0.00381 vs 0.00394 (z −1.20); runs 2, 3: z +0.71, +0.90 |
| 4. Distribution: two-sample chi-square on each byte of the opened words, 5 groups (trace at ζ/ζg, quotient round at ζ, trace rows, quotient rows, FRI siblings) × 4 bytes, p from 1,000 relabellings of the proofs | smallest of 20 p: 0.12, 0.10, 0.009; omnibus p 0.94, 0.77, 0.10 | smallest of 20 p: 0.043, 0.24, 0.009; omnibus p 0.047, 0.99, 0.81 |

Opened words a witness (48 proofs): 613,680 before, 656,880 after (the quotient round is wider). The test asserts, for the masked design, 0 recoveries, |z| < 6 and omnibus p > 0.001.

**Reading.** No observer we built recovers, reads or links anything, before or after; per-byte
distributions are indistinguishable at this sample size both times. A first version of test 4 used
the asymptotic chi-square p-value and flagged FRI bytes (p ≈ 0.001) in both designs: FRI's last
layers repeat values within one proof (21 queries on a domain of 32 or fewer points), so a proof's
words are not independent; the permutation test removes that artefact. Statistical tests cannot see
what §2 describes; what the masking changes is that a simulator now exists (§4), so the claim "the
openings are independent of the witness" rests on an argument instead of on failed attacks.

**The rank check** (`the_blinding_rows_cover_every_opening_the_simulator_needs`): per column the
simulator needs ζ, ζg (4 base functionals each) and, per query, x_j and g·x_j (the masked quotient
reveals Q(x_j), a function of T(x_j) and T(g·x_j)): 50 functionals on 64 blinding rows. 200 random
draws of ζ and 21 LDE points: rank = number of distinct functionals in 200/200; at least 14 rows
spare. Plonky3's budget for the same construction, 2 × (21 + 4 × 2) = 58 ≤ 64, holds too
(`zk::random_rows_needed`).

## 4. The construction

Plonky3 0.4.3 (the pinned `-succinct` crates) has **no hiding PCS**: `p3-commit` describes itself
as "not necessarily hiding", `p3-uni-stark` 0.4.3 has no zk path. Later Plonky3 releases have one
(`HidingFriPcs`, `MerkleTreeHidingMmcs`, a randomization polynomial); we read its approach
(`fri/src/hiding_pcs.rs`, which cites ePrint 2024/1037 §4.2) and wrote our own for our Keccak trees,
our transcript and our two transcript fixes (the header, the claimed values observed before FRI's
batching challenge). Followed:

- **U. Haböck and Al Kindi, "A note on adding zero-knowledge to STARKs", IACR ePrint 2024/1037**,
  §4.2 (randomized quotient chunks with Lagrange normalizers) and its treatment of the DEEP batch;
- **E. Ben-Sasson, A. Chiesa, N. Spooner, "Interactive Oracle Proofs", TCC 2016-B**, §6 (the
  BCS transform with hiding Merkle commitments: salted leaves);
- the trace randomization stays PQ13's blinding rows (a random-rows variant of the `Z_H · r`
  randomization), checked by rank as in §3.

**Prover** (`crates/p00r-stark/src/zk.rs`, `prove_zk`):
1. header (AIR id, parameters, log-height, public values) observed; trace committed in a salted
   tree; root observed; α sampled;
2. Q on the quotient domain (1,024 points), as uni-stark computes it; split into **2·qd = 16
   chunks** of 64 points; chunk i committed as **q'_i = q_i + V_i(X) r_i(X)**, V_i(X) = (X/s_i)^64 − 1
   its coset's vanishing polynomial, r_i uniform of degree below 64 (4 base columns), the last
   chosen so that Σ_i r_i / c_i = 0 with c_i = Π_{j≠i} V_j(s_i). Then Σ_i L_i(X) q'_i(X) = Q(X)
   exactly (the masks cancel as polynomials), every q'_i has degree below 128 = N, the trace's
   bound: one FRI, one height, no new round;
3. **randomizer**: 4 uniformly random base columns of degree below N, in the same quotient-round
   matrix (68 columns), so it is committed before ζ and before FRI's batching challenge and opened at
   ζ only. In the batched DEEP polynomial it contributes Σ_k a^(K+k)(R_k(X) − R_k(ζ))/(X − ζ), a
   uniform polynomial of degree below N − 1 (four base columns with independent powers of the
   batching challenge are a uniform extension-field column, unless a falls in a proper subfield,
   probability about 2^−62), so FRI's codewords are uniform apart from their values at the queries;
4. **salted leaves** (`crates/p00r-stark/src/salted.rs`): leaf = keccak256(row words ‖ 4 salt
   words), the salt in the opening; salts = keccak256("p00r-stark/salt" ‖ seed ‖ tree ‖ leaf) mod p
   from a 256-bit seed drawn from the prover's randomness (the OS; in a tab, `crypto.getRandomValues`).
   FRI's commit-phase trees stay unsalted (their polynomial is uniform after step 3; an expert
   question, §9).

**Simulator sketch** (what the change buys): draw the trace openings at ζ, ζg, x_j and the values at
g·x_j uniformly (the rank check); compute Q(ζ) and Q(x_j) from them; draw the masked chunks' openings
uniformly subject to the one relation Σ_i L_i(y) q'_i(y) = Q(y) per point (at a query inside a
chunk's coset that chunk shows Q(x_j), which is already determined); draw R's openings uniformly;
draw the batched polynomial uniformly subject to its values at the queries and run FRI honestly;
unopened siblings are hashes of salted leaves. Every step is independent of the witness. This is our
reading of the construction, not a reviewed proof (§9).

**Verifier** (Rust `verify_zk`; Solidity `StarkVerifier` with `zk = true`): the same checks as
before. The recombination of the 16 chunks at ζ uses V_j(ζ) = u·w^−j − 1 (u = (ζ/31)^64, w a 16th
root of unity) and the common denominator Π_{k=1}^{15}(w^k − 1) = −16, with prefix and suffix
products: linear in the number of chunks, one inversion. The randomizer's columns enter only the FRI
batch. Leaves are hashed over row ‖ salt as they lie in calldata.

**Calldata** (`calldata::to_calldata_zk`, `expected_len_zk`): PQ9's layout with the quotient round
at ζ as 68 extension values (16 chunks × 4, then the randomizer's 4) and, per query, each input row
followed by its 4 salt words. `StarkVerifier` gains immutables `ZK`, `LOG_NUM_CHUNKS`,
`QUOTIENT_WIDTH`, `SALT_WORDS`; `FibStarkVerifier` passes `zk = false` and keeps PQ9's format and
fixtures. `PoolStarkVerifier` is regenerated by `poolgen sol` (the drift test passes);
`PoolV2Smoke.s.sol` and `PrivatePoolV2.t.sol` read the new offsets.

**Web module** (`crates/p00r-pool-wasm`): unchanged API; proves through `prover::prove_proof`, so the
masks and salts come from the same OS randomness as the blinding rows. `setupInfo` reports
`zeroKnowledge: true`, the page's parameter check requires it.

## 5. Soundness

`PARAMS` (`crates/p00r-stark/src/lib.rs`, re-exported by the pool's `config.rs`) are unchanged: blowup
16, 21 queries, 16 grinding bits. The masking changes no FRI parameter: every committed polynomial
still has degree below N = 128 at rate 1/16, the query and grinding terms are PQ9's: **100
conjectured bits**, provable 53 (Johnson) and 35 (unique decoding) as in PQ9's record §2.2.
What moves [derived]:

| Term | Before | After | Change |
|---|---|---|---|
| Out-of-domain identity's degree: Z_H · Σ_i L_i q_i, over \|F^4\| ≈ 2^124 | 128 + 7·128 + 127 = 1,151 | 128 + 15·64 + 127 = 1,215 | log2 1,215 − log2 1,151 = **0.08 bit** |
| Batched columns in FRI (2 × 393 trace + quotient round) | 818 | 854 | log2(854/818) = **0.06 bit** |

Both terms sit near 2^−114 (times the list size in the provable reading), far from the 100-bit
budget. The masks and the randomizer give a cheating prover nothing: the verifier treats the
committed chunks as arbitrary low-degree polynomials either way (the same linear recombination),
and the randomizer enters only the batch, committed before the batching challenge. Salting adds
input to a collision-resistant hash; binding is unchanged. **Soundness impact: below 0.1 bit; the
headline 100 / 53 / 35 bits stand.**

## 6. Cost

| | Before (PQ13 as merged) | After | Change |
|---|---:|---:|---:|
| Proof (calldata of `verifyTransact`) | 99,161 B | **103,433 B** | +4,272 B (+4.3 %) |
| `transact` calldata | 102,404 B | **106,692 B** | +4,288 B |
| Quotient round | 8 chunks, 32 columns | 16 chunks + randomizer, 68 columns | |
| Salt per query | 0 | 2 × 16 B | |
| `verifyTransact` alone (forge) | 8,043,982 | **7,759,002** | −284,980 (−3.5 %) |
| transfer, execution (forge) | 8,616,737 | 8,343,090 | −273,647 |
| transfer, dry-run receipt | 10,155,685 | **9,939,570** | −216,115 (−2.1 %) |
| withdrawal, dry-run receipt | 10,201,773 | **9,986,861** | −214,912 |
| `_evalConstraints` | 3,324,305 | 3,324,305 | 0 (same AIR) |
| **USD a transfer on Base** | $0.2125 | **$0.2147** | **+$0.0022 (+1.0 %)** |
| of which L2 gas / L1 data | $0.106 / $0.106 | $0.104 / $0.111 | |
| USD a withdrawal | $0.2130 | $0.2152 | +$0.0022 |
| Prove, PC, medians of 21 (three interleaved runs) | 81.0 / 97.7 / 97.1 ms | 90.0 / 86.8 / 94.4 ms | within noise |
| Prove, PC, `starkbench prove transact`, 21 | | median 113.6 ms, min 81.2 (load 4) | |
| `PoolStarkVerifier` runtime / initcode | | 9,975 B / 47,563 B | under 24,576 / 49,152 |

The gas fell although the proof grew: the old recombination ran 8 × 7 base inversions and products;
the new one is linear with one inversion, which more than pays for 36 more batched columns and the
salt bytes. EIP-7623's floor (10 gas a token) stays below the execution gas (about 4.25 M against
9.94 M). The initcode margin (1,589 B) is the tight one: the generated program's data blob is in
the constructor; a larger AIR would need a third data contract.

## 7. Tests

- `crates/p00r-stark`: **10/0** (`cargo test`): 5 unit (the salted tree refuses a changed salt or
  row; masked chunks recombine to Q and differ chunk by chunk; a zk proof verifies and a changed
  public value does not; two transcript tests), 5 integration (PQ9's, unchanged). `--release`'s
  doctest pass fails to compile the debug-only `ProverAir` alias (`DebugConstraintBuilder`), code
  this branch does not touch; the tests themselves pass in both profiles.
- `crates/p00r-pool-stark` `--release`: **25/0**, 1 ignored (the prove-time bench): honest proofs,
  refusals (wrong nullifier, broken path, unbalanced, wrong asset, mutated proof), the generator
  against the AIR (`the_tape_computes_the_airs_constraints`, `the_blob_folds_like_the_tape`, the
  drift test on the regenerated `.sol`), the scenario, and the three privacy tests of §3.
- `crates/p00r-pool-wasm` `--release`: **4/0**.
- forge, `test/private/P*V*.t.sol`: **14/0**; mutations refused by name: query opening
  `QueryOpeningMismatch(0, 0)`, FRI fold `FriFoldMismatch(0, 3)`, public input (relayer fee,
  recipient) `OodEvaluationMismatch()`; also wrong nullifier, double spend, non-canonical, unbalanced,
  wrong asset, unknown root, wrong commitment.
- forge full suite (`forge test -j2 --offline`): **1,161 passed, 0 failed, 1 skipped** (148 suites), the same counts as the on-chain record's run: PQ9's Fibonacci verifier and its fixtures unchanged.
- Dry run (`scripts/pq13/dry-run.sh`, anvil 127.0.0.1:19913, chain id 84532, `--prune-history 4000`):
  hasher, verifier (+2 data contracts), pool; no Groth16 pool; 3 deposits, the transfer and the
  withdrawal, every receipt status 1; the query opening, the FRI fold and the fee mutation refused.
- `web/app/run-pool.sh` (ports 19971–19974): **44 PASS, 0 FAIL**, the page 47 of 47, gate pass: the
  page's new check reads "zero-knowledge masking on"; 8 STARKs proven in headless Firefox, median 338 ms,
  longest 401 ms (the web record: 270 / 405 ms, another load); 106,692 B and 9.84–10.05 M gas a
  transfer or withdrawal; the tab's two proofs of one statement differ in 102,974 of 106,692 bytes;
  the relayer sent 12, refused 0. Module 886,892 B wasm (275,100 gzip -9; was 940,423 / 285,954).
- `web/app/run-swap.sh` (ports 19981–19985): **26 PASS, 0 FAIL**, the page 27 of 27, gate pass; the
  swap run 53 s after a 229 s build.

## 8. What is left

- **The expert's review** (§9): the simulator argument, the FRI trees unsalted, the randomizer's size.
- The relayer's synthetic test (`crates/p00r-worker/src/poolrelay.rs`) still builds a 102,404-byte
  call; the real calldata is 106,692 B, well inside its 256 KiB body cap. Update with the next worker
  change.
- On main: merge, re-run `run-pool.sh`, then the founder's 84532 deploy (`DeployPoolV2`), which now
  deploys the zero-knowledge verifier.
- Prove time on the real phones (PQ-G3).

## 9. Questions for the cryptographer (the founder's letter, PQ-G12)

The letter's first question stays the burn keys under ZIP 2005 (PQ12). The pool's proofs add these;
each names what to read.

1. **The simulator.** Is §4's sketch enough for honest-verifier zero knowledge of the interactive
   protocol, and does it carry over through Fiat-Shamir (Keccak-256 transcript) to the
   non-interactive proof a chain observer sees? `crates/p00r-stark/src/zk.rs`.
2. **Blinding rows instead of `Z_H · r`.** The trace is randomized by 64 random rows on which every
   constraint is switched off by selector columns, not by a random multiple of the vanishing
   polynomial. Is the rank condition of §3 (50 functionals per column on 64 rows; Plonky3's budget
   58) the right one, and can the gating leak through the boundary rows 63 → 64 and 127 → 0?
   `crates/p00r-pool-stark/src/air.rs`.
3. **The masked chunks.** 16 chunks masked with V_i·r_i, the last r fixed by Σ r_i / c_i = 0, as we
   read ePrint 2024/1037 §4.2. Is one relation per opening point all they reveal, including at a
   query inside a chunk's coset (that chunk's mask vanishes there and it shows Q(x))?
4. **FRI trees unsalted.** We salt the trace and quotient trees, not FRI's commit-phase trees,
   arguing the batched polynomial is uniform once the randomizer is in it; Plonky3's hiding PCS
   salts both. Sound, or salt them too (about 4 words a layer a query, roughly 2.4 KB a proof)?
5. **One randomizer column, opened at ζ only.** Enough at 21 queries, or does the batch need the
   extra random codewords Plonky3 adds (`num_random_codewords`)?
6. **Salts from a Keccak PRF**, four words (about 124 bits) a leaf from a 256-bit OS seed. Enough?
7. **Soundness.** We count the masking's cost below 0.1 bit (§5). Anything missing, e.g. a cheating
   prover's freedom in the masks or the randomizer?
8. **Audit scope.** `StarkVerifier.sol`'s zk mode, the generated `PoolStarkVerifier` and its
   interpreter, before real value (the same request as PQ-G9's).

## 10. Reproduce

```
cd crates/p00r-stark && cargo test --offline -j4
cd ../p00r-pool-stark && cargo test --offline -j4 --release
cargo test --offline -j4 --release -- --nocapture observers        # §3's numbers
cargo test --offline -j4 --release -- --ignored --nocapture prove_time
cargo run --offline -j4 --release --bin poolgen -- sol ../../contracts
cargo run --offline -j4 --release --bin poolgen -- fixtures ../../contracts/test/fixtures/stark/pool-v2 \
  31337 0xc7183455a4C133Ae270771860664b6B7ec320bB1 0x00000000000000000000000000000000000beef1
cd ../../contracts && forge test --match-path 'test/private/P*V*.t.sol' -vv && forge build --sizes
cd .. && PQ13_PORT=19913 scripts/pq13/dry-run.sh
ANVIL_PORT=19971 WEB_PORT=19972 MARIONETTE_PORT=19973 RELAY_PORT=19974 web/app/run-pool.sh
ANVIL_PORT=19981 WEB_PORT=19982 MARIONETTE_PORT=19983 RELAY_PORT=19984 DESK_PORT=19985 web/app/run-swap.sh
```
