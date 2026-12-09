# Record: the pool's STARK verifier, Solidity against Rust (PQ13 pre-audit hardening, 2026-12-05)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

**Status:** built on a branch (`worktree-agent-aee005d7e46dd7b52`), unaudited. **Stage:** local testing; nothing was broadcast to any network, no key was used. This is one of the checks that come "before real value" for the hash-based pool (gate PQ-G13 and the paid audit); it does not replace the audit.

**Follows** [the pool contracts record](RECORD-pq13-stark-pool-contracts-2026-12-04.md), [the zero-knowledge masking record](RECORD-pq13-zk-masking-2026-12-04.md) and [PQ9's verifier record](RECORD-pq9-stark-verifier-2026-12-04.md).

**Tags.** **[measured]** on this PC (12 threads, shared with a container rehearsal; every heavy step waited for a 1-minute load below 9); **[counted]** from the code.

## 1. Summary

| Question | Answer | Basis |
|---|---|---|
| What was compared | `PoolStarkVerifier.verifyTransact` (generated Solidity) and the Rust verifier (`p00r_stark::zk::verify_zk` with the pool's AIR), on the **same bytes**: each case's calldata and public values are hashed on both sides and the hashes must match | [counted] |
| Corpus | **6 valid proofs** (3 transfers, 3 withdrawals, each with its own keys, amounts, assets, recipient and extHash) and **3,477 mutations** in **30 classes**: every field of the proof, bit flips, truncations, extensions, swapped and copied queries, public values, replays, zero and identity sections, splices | [counted] |
| Agreement | **3,483 of 3,483** cases get the same verdict from Solidity and Rust. **0 disagreements** | [measured] |
| Mutations accepted | **0 of 3,477**, on both sides | [measured] |
| Field-element edge cases | every word written as value + p, as p, as 2^32 − 1 or as 0, in each place a field element sits; public values as value + p, p, value + 2^32 and 2^256 − 1; every one refused on both sides (§5) | [measured] |
| Replay | a valid proof with another proof's public values (all of them, or one group: root, either nullifier, either commitment, slot 0's asset and outflow, extHash with the recipient and fee; or one value at a time), with and without a fresh grinding nonce: **495 cases (147 whole or by group, 348 one value at a time), all refused** (§6) | [measured] |
| Gas, reject against accept | accepts **7,727,501–7,735,298**; the dearest reject **7,726,493**; every reject is at least **1,553 gas** below the accept of the proof it was made from (§7) | [measured] forge |
| Findings | **2, both low, both fixed on this branch**: the Rust bincode path (the local check, not the chain) accepted a field word ≥ p and bytes after the proof, which the on-chain verifier refuses (§8) | [measured] |
| Run time | Rust: 6 proofs in 0.7–1.5 s, 3,483 verdicts in 3.6 s (4 threads). Forge: the full corpus in 56.3 s; the default sampled run (93 cases) in 3.1 s | [measured] |

## 2. What existed before

| Where | What it covers | Same bytes on both sides? |
|---|---|---|
| `contracts/test/stark/FibStarkVerifier.t.sol` (PQ9) | 15 tests on the Fibonacci stand-in: the shape, a real proof (twice), one mutation each of a query opening, a quotient path, a FRI fold, a public input, each public input, the length, the public-value count, a non-canonical public value, the grinding nonce, the final value, an out-of-domain value; other parameters | no: Solidity only, on a Rust-made fixture |
| `scripts/pq9/mutations.py` | the same fixture and 3 mutations against a deployed Fibonacci verifier, read-only (`eth_call`) | no |
| `contracts/test/private/PrivatePoolV2.t.sol` (PQ13) | 13 tests: honest deposit, transfer, withdrawal; refusals of a query opening, a FRI fold, the relayer fee (extHash), a wrong nullifier, a double spend, a non-canonical encoding, an unbalanced transfer, a wrong asset, an unknown root and a wrong commitment | no: Solidity only, 2 fixture proofs |
| `contracts/test/private/PoolStarkVerifierGas.t.sol` | gas of the generated constraint program | – |
| `crates/p00r-pool-stark/src/tests.rs` | honest transfer and withdrawal; changed outflow, asset, extHash and root; wrong nullifier; broken Merkle path; unbalanced transfer; 17 byte flips in the **bincode** proof; another height; a deposit proof given as a transact proof | no: Rust only, bincode |
| `crates/p00r-pool-stark/src/evalgen.rs` | the generated Solidity program equals the AIR's constraints at random points; the committed `.sol` equals the generator's output | the constraint program only |
| `crates/p00r-stark` | prove and verify, changed public value, other AIR id or parameters, a false trace, salted openings, masked chunks | no |

So before this record no test gave the **same calldata** to both verifiers and compared the answers, and the pool verifier had about 10 on-chain mutation cases.

## 3. What was built

| Piece | File | What it does |
|---|---|---|
| Calldata reader | `crates/p00r-stark/src/calldata.rs`, `from_calldata_zk` | The inverse of `to_calldata_zk`: rebuilds the Rust proof object from the exact calldata bytes. Refuses a length other than the format's for the degree byte, and any 4-byte word that is not a canonical field element (< p). A test reads a proof back, re-serializes it to the same bytes and verifies it |
| Corpus generator and Rust judge | `crates/p00r-pool-stark/src/bin/verdiff.rs` | Proves N transfers and N withdrawals, derives the mutations from a seed, judges every case in Rust (the pool's own checks: 58 public values, each < p, height pinned to 2^7; then `verify_zk`), writes `cases.bin` (edits + Rust verdict + keccak256 of the exact calldata and public values), `rust.tsv` and `classes.tsv` |
| Solidity judge | `contracts/test/stark/PoolVerifierDifferential.t.sol` | Rebuilds each case from its edits, checks both hashes against Rust's, calls `verifyTransact`, requires the same verdict, requires every mutation refused and every reject no dearer than the cheapest accept; writes one line a case to `out/verdiff-sol.tsv`. A second test sends malformed ABI encodings (§5.3) |
| Corpus | `contracts/test/fixtures/stark/differential/` | 6 proofs (101 KB each), their public values, `cases.bin` (419 KB), the Rust verdicts; 1.5 MB in all |

**Why a re-grind class.** A change to anything the transcript reads (a root, an out-of-domain value, a public value) changes the grinding check's input, so it fails there with probability 1 − 2^-16 before the checks behind it run. To reach those checks, classes 29 and 30 make the change and then search a fresh grinding nonce for the changed transcript (about 2^16 hashes; the generator replicates the transcript and checks the replica against each real nonce first). These cases pass the grinding check and are refused by the out-of-domain identity or the query openings.

**The order of checks differs, the verdict must not.** The Solidity verifier checks the out-of-domain identity before FRI; Plonky3's verifier on the Rust side checks the openings (grinding first) and the identity last. So the first failing check, and its error, often differ (§4's last two columns). Only accept or refuse is compared.

## 4. Results per mutation class

Every row: refused by Solidity = refused by Rust = cases, but class 0 (accepted by both). Reasons are the Solidity error and the Rust error, with counts.

| # | Class | Cases | Refused (Sol / Rust) | Solidity reasons | Rust reasons | Reject gas min / median / max |
|---|---|---|---|---|---|---|
| 0 | valid proof | 6 | 0 / 0 | – | – | accept 7,727,501–7,735,298 |
| 1 | degree byte, every other value (2 proofs) | 510 | 510 / 510 | InvalidProofShape 510 | shape: degree 466, length 44 | 1,258 / 1,258 / 1,258 |
| 2 | trace commitment root (bit flips, zero, the other root) | 60 | 60 / 60 | OodEvaluationMismatch 60 | grinding 60 | 3,698,054 / 3,698,054 / 3,698,055 |
| 3 | quotient commitment root | 60 | 60 / 60 | OodEvaluationMismatch 60 | grinding 60 | 3,698,054 / 3,698,054 / 3,698,055 |
| 4 | out-of-domain trace values at zeta | 252 | 252 / 252 | OodEvaluationMismatch 144, NonCanonical 108 | grinding 144, NonCanonical 108 | 40,133 / 3,698,054 / 3,698,055 |
| 5 | out-of-domain trace values at zeta·g | 252 | 252 / 252 | NonCanonical 108, InvalidPowWitness 80, OodEvaluationMismatch 64 | grinding 144, NonCanonical 108 | 120,008 / 3,698,054 / 4,866,718 |
| 6 | out-of-domain masked quotient chunks | 252 | 252 / 252 | OodEvaluationMismatch 144, NonCanonical 108 | grinding 144, NonCanonical 108 | 203,931 / 3,698,054 / 3,698,055 |
| 7 | out-of-domain randomizer columns | 168 | 168 / 168 | InvalidPowWitness 96, NonCanonical 72 | grinding 96, NonCanonical 72 | 217,349 / 4,866,717 / 4,866,718 |
| 8 | FRI layer roots (each of 7) | 84 | 84 / 84 | InvalidPowWitness 84 | grinding 84 | 4,866,717 / 4,866,717 / 4,866,718 |
| 9 | FRI final value | 42 | 42 / 42 | InvalidPowWitness 24, NonCanonical 18 | grinding 24, NonCanonical 18 | 4,866,348 / 4,866,717 / 4,866,718 |
| 10 | grinding nonce | 48 | 48 / 48 | InvalidPowWitness 30, NonCanonical 18 | grinding 30, NonCanonical 18 | 4,866,380 / 4,866,717 / 4,866,718 |
| 11 | query: trace row value | 48 | 48 / 48 | QueryOpeningMismatch 48 | Merkle 24, NonCanonical 24 | 4,954,757 / 6,721,821 / 7,673,268 |
| 12 | query: trace leaf salt | 48 | 48 / 48 | QueryOpeningMismatch 48 | Merkle 24, NonCanonical 24 | 4,954,757 / 6,721,821 / 7,673,268 |
| 13 | query: trace Merkle path (every level of query 0) | 84 | 84 / 84 | QueryOpeningMismatch 84 | Merkle 84 | 4,954,757 / 4,954,787 / 7,673,268 |
| 14 | query: quotient row value | 48 | 48 / 48 | QueryOpeningMismatch 48 | Merkle 24, NonCanonical 24 | 4,971,513 / 6,738,622 / 7,690,024 |
| 15 | query: quotient leaf salt | 48 | 48 / 48 | QueryOpeningMismatch 48 | Merkle 24, NonCanonical 24 | 4,971,513 / 6,738,622 / 7,690,024 |
| 16 | query: quotient Merkle path | 84 | 84 / 84 | QueryOpeningMismatch 84 | Merkle 84 | 4,971,513 / 4,971,573 / 7,690,024 |
| 17 | query: FRI sibling value (each layer, first and last query) | 252 | 252 / 252 | NonCanonical 168, FriFoldMismatch 84 | NonCanonical 168, FRI Merkle 84 | 4,986,245 / 7,704,320 / 7,726,493 |
| 18 | query: FRI Merkle path | 96 | 96 / 96 | FriFoldMismatch 96 | FRI Merkle 96 | 4,988,449 / 6,755,467 / 7,726,493 |
| 19 | random bit flips anywhere (40 a proof) | 240 | 240 / 240 | QueryOpeningMismatch 134, FriFoldMismatch 74, OodEvaluationMismatch 25, InvalidPowWitness 6, NonCanonical 1 | Merkle 132, FRI Merkle 74, grinding 31, NonCanonical 3 | 162,821 / 6,194,792 / 7,723,314 |
| 20 | truncated (−1, −4, −32 bytes, −1 query, half, header only, 1 byte, empty) | 48 | 48 / 48 | InvalidProofShape 48 | shape 48 | 1,187 / 3,449 / 3,451 |
| 21 | extended (+1, +4, +32 bytes, +the last query again) | 24 | 24 / 24 | InvalidProofShape 24 | shape 24 | 3,475 / 3,476 / 3,479 |
| 22 | swapped queries (5 pairs) and a query copied over another (3) | 48 | 48 / 48 | QueryOpeningMismatch 48 | Merkle 48 | 4,954,760 / 5,498,581 / 7,537,113 |
| 23 | each of the 58 public values +1 mod p | 348 | 348 / 348 | OodEvaluationMismatch 348 | grinding 348 | 3,698,054 / 3,698,054 / 3,698,055 |
| 24 | public values non-canonical; 57, 59 or 0 of them | 42 | 42 / 42 | NonCanonical 24, PublicValuesLength 18 | NonCanonical 24, count 18 | 1,306 / 6,557 / 21,077 |
| 25 | replay: all public values of another proof | 30 | 30 / 30 | OodEvaluationMismatch 30 | grinding 30 | 3,698,054 / 3,698,054 / 3,698,055 |
| 26 | replay: one group of another proof's public values | 78 | 78 / 78 | OodEvaluationMismatch 78 | grinding 78 | 3,698,054 / 3,698,054 / 3,698,055 |
| 27 | zero and identity sections (every OOD value 0, every OOD value 1, all-zero proof, every query zero, final value and nonce zero) | 30 | 30 / 30 | OodEvaluationMismatch 18, QueryOpeningMismatch 6, InvalidPowWitness 6 | grinding 24, Merkle 6 | 3,698,054 / 3,698,058 / 4,954,803 |
| 28 | splice: another proof's queries, or its FRI part and queries | 12 | 12 / 12 | QueryOpeningMismatch 6, InvalidPowWitness 6 | Merkle 6, grinding 6 | 4,866,717 / 4,954,758 / 4,954,803 |
| 29 | a transcript change (public value, root, FRI root, OOD value, final value) + a fresh valid grinding nonce | 102 | 102 / 102 | OodEvaluationMismatch 75, QueryOpeningMismatch 27 | Merkle 102 | 3,698,054 / 3,698,054 / 4,954,833 |
| 30 | replay of one group + a fresh valid grinding nonce | 39 | 39 / 39 | OodEvaluationMismatch 39 | Merkle 39 | 3,698,054 / 3,698,054 / 3,698,055 |
| | **total** | **3,483** | **3,477 / 3,477** | | | |

"grinding" is Rust's `FriError(InvalidPowWitness)`, "Merkle" its `InputMmcsError`, "FRI Merkle" its `CommitPhaseMmcsError`. 1,746 cases come from withdrawals, 1,737 from transfers. 27 mutations that changed no byte (a zero written over a zero) were dropped before judging.

Two rows read differently from the rest and are expected:
- **Classes 5 and 7, `InvalidPowWitness` on Solidity.** 80 trace-at-zeta·g changes and every randomizer change pass the out-of-domain identity: not every column is read on the next row by a constraint, and the randomizer is in no constraint by design (it masks the FRI batch). Those values are still bound by the opening proof: the transcript catches them first, and with a fresh nonce (class 29) the query openings refuse them (27 `QueryOpeningMismatch`).
- **Classes 11, 12, 14, 15, half NonCanonical on Rust.** The `+p` mutation of a row or salt word is refused by Rust's reader (word ≥ p) and by Solidity's Merkle check (the hashed bytes changed). Same verdict, different first check.

## 5. Field-element edge cases

### 5.1 Inside the proof

| Place | Value + p (same residue) | = p | 2^32 − 1 | Zero / one | Solidity / Rust |
|---|---|---|---|---|---|
| out-of-domain values (trace, next, chunks, randomizer) | refused (NonCanonical) | refused | refused | refused (changed value) | agree, 924 cases |
| FRI final value | refused | refused | refused | refused | agree, 42 |
| grinding nonce (a base element) | refused | refused | refused | refused | agree, 48 |
| FRI sibling values (an extension element) | refused | refused | – | – | agree, 252 |
| trace and quotient row words, salts | refused (Merkle on Solidity, reader on Rust) | – | – | – | agree, 192 |

No length field exists inside the proof: every length follows from the contract's constants and the degree byte, which `verifyTransact` pins to 7 (all 255 other values refused, class 1), and the total length must equal the format's (classes 20–21).

### 5.2 Public values

| Mutation | Cases | Refused (Sol / Rust) |
|---|---|---|
| value + p, = p, value + 2^32, 2^256 − 1 | 24 | 24 / 24 (`NonCanonical`) |
| 57, 59, 0 values | 18 | 18 / 18 (`PublicValuesLength`) |

### 5.3 The ABI around the proof (Solidity only; the Rust side has no ABI)

`test_malformedAbiIsRefused`: every malformed encoding is refused by Solidity's ABI decoder before the verifier runs, for at most **808 gas**.

| Encoding of `verifyTransact(bytes, uint256[])` | Result | Gas |
|---|---|---|
| bytes length 2^256 − 1 | refused | 629 |
| bytes length past the data | refused | 663 |
| bytes length 2^64 | refused | 629 |
| bytes offset 2^255 | refused | 561 |
| bytes offset past the calldata | refused | 592 |
| public values length 2^256 − 1 | refused | 771 |
| public values length 2^64 | refused | 771 |
| public values offset past the calldata | refused | 734 |
| calldata one byte short | refused | 808 |
| one byte after the encoding | accepted: the ABI ignores it; the proof bytes are unchanged | – |
| a nonzero padding byte after the proof's last byte | accepted: the same | – |

The last two are not proof changes: the verifier reads `proof` and `publicValues` as decoded, and both are the valid ones. The pool calls the verifier with its own encoding.

On the Rust side the matching question is bincode's length prefixes: a vector length of 2^64 − 1 is refused (`Malformed: unexpected end of file`) without a panic or an allocation (`the_bincode_path_refuses_reencodings`).

## 6. Replay across public inputs

The pool contract builds the 58 public values itself (root, nullifiers, commitments, per-slot asset and outflow limbs, extHash of recipient, executor, withdrawals, fee, fee slot, gas drop, validity window and both ciphertexts) and passes them to the verifier. A replay is therefore a valid proof checked against public values it was not made for.

| Replayed | Cases | Fresh nonce? | Refused (Sol / Rust) |
|---|---|---|---|
| all 58 values of another proof (transfer ↔ withdrawal, and across histories) | 30 | no | 30 / 30 |
| root of another proof | 9 + 3 | no + yes | 12 / 12 |
| nullifier 0, nullifier 1 | 24 + 12 | no + yes | 36 / 36 |
| commitment 0, commitment 1 | 24 + 12 | no + yes | 36 / 36 |
| slot 0 asset and outflow | 9 + 6 | no + yes | 15 / 15 |
| extHash (recipient, relayer fee and the rest) | 12 + 6 | no + yes | 18 / 18 |
| each single value +1 (every root, nullifier, commitment, asset, outflow and extHash word) | 348 | no | 348 / 348 |

The group rows total 117 (classes 26 and 30: 78 + 39). 27 group replays changed nothing and were dropped: the slot 1 group is zero in every proof of this corpus (nothing leaves through slot 1), the transfers' slot 0 group is zero too, and a history's transfer and withdrawal share their root (the withdrawal is proved against the same tree). Slot 1's asset and outflow words are still covered one by one in the +1 row. With a fresh nonce the out-of-domain identity refuses every replay (39 of 39). The pool-level tests already refuse a changed relayer fee (`test_refuses_mutatedPublicInput_relayerFee`) and a wrong asset (`test_refuses_wrongAsset`) through `PrivatePoolV2` itself.

## 7. Gas: a reject is never dearer than an accept

| Measure | Gas |
|---|---|
| accept, 6 proofs (the call to `verifyTransact`, execution only) | 7,727,501–7,735,298 |
| reject, median over 3,477 | 3,698,054 (the out-of-domain check) |
| reject, mean | 3,460,097 |
| reject, maximum (case 1,275: the last query's last FRI layer) | 7,726,493 |
| largest reject minus the accept of its own proof | **−1,553** (case 2,685, the last query's last FRI path) |
| rejects within 1% of the cheapest accept | 238 of 3,477 |
| ABI-level rejects | ≤ 808 |

Reading: the verifier is one straight sequence of checks that each revert, so a reject runs a prefix of its proof's accept path; the test asserts the dearest reject (7,726,493) is below the cheapest accept (7,727,501). A mutation deep in the last query costs nearly a full verification (238 cases within 1%): someone who submits a bad proof pays about what a good one costs, never more. Accepts differ by 7,797 gas between proofs (the query indices set the field multiplications of each query point).

## 8. Findings

| # | Severity | What | Where | Status |
|---|---|---|---|---|
| F1 | low | The Rust bincode path accepted a proof whose field word was written as value + p (non-canonical). `BabyBear`'s deserializer (p3-baby-bear 0.4.3) reduces a word ≥ p instead of refusing it; the on-chain verifier refuses the same encoding | `crates/p00r-pool-stark/src/prover.rs` `verify` (the web app's local check and the wasm bench) | fixed here |
| F2 | low | The same path accepted bytes after the proof (bincode 1.3 ignores trailing bytes; the height pin reads the last 8, so appending `07 00 00 00 00 00 00 00` passed it) | same | fixed here |

Neither touches the chain: the contract and the calldata path refuse both. Neither changes what is proved: the decoded proof and its statement are the same. The risk is proof-byte malleability in Rust, for anything that would key on a proof's bytes (a cache, a deduplication) or compare the local verdict with the chain's.

**Minimal reproducer** (before the fix; `the_bincode_path_refuses_reencodings` in `crates/p00r-pool-stark/src/tests.rs`):

```rust
let proof = prove_transact(DEPTH, &w, &p);        // bincode bytes
let mut b = proof.clone();                         // byte 72: trace_local[0]'s first word (LE)
let v = u32::from_le_bytes(b[72..76].try_into().unwrap());
b[72..76].copy_from_slice(&(v + 2013265921).to_le_bytes());
verify_transact(DEPTH, &p, &b);                   // was Ok(()), now Err(Malformed)
let mut c = proof.clone();
c.extend_from_slice(&7u64.to_le_bytes());
verify_transact(DEPTH, &p, &c);                   // was Ok(()), now Err(Malformed)
```

**Fix:** after decoding, `verify` re-encodes the proof and requires the same bytes ("not the canonical encoding" otherwise): one encoding per proof, as on chain. Cost: one serialization of ~100 KB per verification.

**Residual, noted not fixed:** in a build that keeps debug assertions in the Plonky3 crates (this crate's profiles turn them off), the same deserializer panics on a word ≥ p instead of returning an error, before the new check runs; a crash of a local check, not a wrong verdict. A strict reader before bincode (as `from_calldata_zk` is for calldata) would close it if such a build ever ships.

**Not findings** (expected, explained above): the different first-failing check on each side (§3); trace-at-zeta·g and randomizer values that only the opening proof binds (§4); the ABI's tolerance of trailing calldata and padding (§5.3).

## 9. Limits

- **Structured, not exhaustive.** 6 base proofs, one seed (20261205), mostly single-site mutations. A random bit flip lands in a query path most of the time (query data is 86% of the bytes); the structured classes cover the header, the out-of-domain section and the FRI header by name.
- **The Rust side's front door mirrors the contract.** The 58-value count, the public values below p, the height pin and the exact length are written in `verdiff.rs` and `from_calldata_zk` to match the contract (as `prover::verify` does for bincode). The verdicts behind them, Merkle openings, transcript, grinding, FRI and the out-of-domain identity, come from Plonky3's verifier and our `zk.rs`, independent of the Solidity.
- **Where the forge test ran.** This worktree's `contracts/lib` submodules were not checked out (and fetching them was not allowed), so the test ran in a scratch project with the same `src/stark` files, the same test file, the main checkout's `forge-std` and the same compiler settings (solc 0.8.33, via-IR, optimizer 200 runs, cancun). The in-tree run should be repeated on main after the merge (§10).
- **What is not compared.** `PrivatePoolV2` around the verifier (its existing 13 tests stand), deposits (they carry no proof on chain), the Fibonacci verifier, other parameter sets.
- **Default suite.** Without `VERDIFF_STRIDE=1` and a raised gas limit, the forge test runs the 6 valid proofs and every 40th case (93 cases, 3.1 s), so `forge test` stays inside forge's default 2^30 gas a test.

## 10. Runs and how to repeat

| Step | Result | Time |
|---|---|---|
| `cargo test --offline -j4` in `crates/p00r-stark` | 11 passed, 0 failed (6 unit, 5 integration) | < 1 min |
| `cargo test --offline -j4 --release` in `crates/p00r-pool-stark` | 26 passed, 0 failed, 1 ignored (the prove-time measurement in `privacy.rs`) | 29.6 s tests, 61 s with the build |
| `verdiff gen … 3 20261205` | 6 proofs, 3,483 cases, 0 unexpected Rust verdicts | 6.3 s wall, 17 MB peak |
| forge, full corpus (`VERDIFF_STRIDE=1`, `--gas-limit 9223372036854775807`) | pass: 0 disagreements, 0 accepted mutations | 56.3 s (+14 s compile) |
| forge, default (sampled) + malformed ABI | 2 passed | 3.1 s |

```sh
cd crates/p00r-pool-stark
cargo run --offline -j4 --release --bin verdiff -- gen ../../contracts/test/fixtures/stark/differential 3 20261205
cd ../../contracts
VERDIFF_STRIDE=1 forge test --match-path test/stark/PoolVerifierDifferential.t.sol --gas-limit 9223372036854775807 -vv
```

A new `gen` makes new proofs (the prover's randomness is the operating system's), so the corpus changes; the counts per class stay the same, the gas figures move by a few thousand.
