# Record: the private pool with hash-based proofs, prover side (PQ13, 2026-12-04)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

**Status:** proposed design with a working prover, built on a branch. **Stage:** local testing. Unaudited; nothing here holds value. Gate **PQ-G13** stays **not run**: it needs the pool contract on 84532 checking these proofs with PQ-G9's verifier, and that contract is not built (§9).

**What exists.** `crates/p00r-pool-stark`: the pool's statements as STARK AIRs, a native prover and verifier, the wasm32 build of both, tests, benches, and a generator for the Solidity hash. **What does not:** the pool contract, its verifier adapter, the web app's switch. Those are the follow-up lists in §9 and §10.

**Tags.** **[measured]** on this PC (12-thread x86-64 laptop CPU, shared with other sessions; load average 4.6 to 6.7 during the final runs), alone or under the `sim/devices` cgroup profiles; **[counted]** from the code; **[estimate]** with its formula; **[sourced]** with its source and date. Every economic number is **in ETH and USD only**: costs in ETH and USD only.

**Profiles** (`crates/p00r-pool-stark/bench/profiles.sh`, the limits of `sim/devices`): **pc-1t** one thread, no quota; **lowend-1cpu** 1 CPU, 1 GiB, no swap; **phone-class** 0.5 CPU (10 ms period), 512 MiB, no swap. A real phone is a LAN-testing task (PQ-G3).

## 1. Summary

| Question | Answer | Basis |
|---|---|---|
| Proof system | Plonky3 uni-STARK 0.4.3 (the version already locked in the repo), BabyBear with its degree-4 extension, FRI with arity 2, Keccak-256 Merkle trees and transcript | [counted] |
| Hash inside the statements | Poseidon2 width 24 over BabyBear, x^7, 8 full and 21 partial rounds (Grassi, Khovratovich, Schofnegger, "Poseidon2", ePrint 2023/323); digests are 8 field elements, packed in one `uint256` on chain | [counted]; §3 |
| Transfer proof | **92,520 B** (bincode); **88,873 B** in PQ9's calldata format | [measured] |
| Transfer prove time, native | **65 ms** pc-1t, **64 ms** lowend-1cpu, **130 ms** phone-class, under 5.1 MiB peak memory | [measured], medians of 3 × 11 runs |
| Transfer prove time, wasm32 in V8 | **80 ms** pc-1t, **119 ms** lowend-1cpu, **179 ms** phone-class, 68 MiB peak (the whole Node process) | [measured] |
| Transfer verify time | **8.3 ms** pc-1t, **18 ms** phone-class (native); 9.4 / 19 ms in wasm32 | [measured] |
| Where proving runs | **In the tab or phone.** Today's Groth16 transfer takes 2.8–4.6 s in a Firefox tab; this one takes 0.08–0.18 s in V8 | §6 |
| Deposits | **Recommend: no proof.** The contract computes the commitment with 2 on-chain hashes, as v0.1 does with its hash. A deposit proof would add 54,905 B of calldata and a verification, about **$0.10–0.17** a deposit on Base | §7; founder question |
| PQ9 alignment | PQ9 committed `p00r-stark` at 9f184c39 on its branch. **This AIR proves and verifies unchanged under PQ9's configuration** (blowup 16, 21 queries, 16 grinding bits), and the proof converts to PQ9's calldata | [measured]; §5.3, §8 |
| Transfer cost on Base, proof only | **$0.14–0.21** (1.35 M calldata gas + 3–10 M verify gas + 88,873 B of L1 data) vs **$0.005** of L2 gas for today's Groth16 transfer | [estimate]; §5.4 |
| On-chain tree hash | **74,277 gas** a Poseidon2BB24 hash (7.5× v0.1's 9,916); about 0.97 M gas (~$0.01 on Base) of tree work per transfer at 2^24 leaves | [measured] forge; §3 |

## 2. The statements

The statements are v0.1's (`crates/p00r-pool-circuit`, the Groth16 circuit), with BabyBear digests in place of BN254 field elements. `h(a, b, tag)` is one Poseidon2-24 permutation of `[a (8), b (8), tag, 0 × 7]`; its output is the first 8 elements. The tags separate domains: NODE 1, PK 2, NK 3, P 4, R 5, CM 6, NF 7.

**Notes** [counted, `src/note.rs`]:
- spending key `sk` (8 elements); `pk = h(sk, 0, PK)`, `nk = h(sk, 0, NK)`;
- `P = h(pk, blinding, P)`: the recipient's address for this note;
- `av = [asset, v0, v1, v2, v3, 0, 0, 0]`: value in four 24-bit limbs, so a value is below 2^96;
- **commitment** `cm = h(av, h(P, rho, R), CM)`;
- **nullifier** `nf = h(nk, cm, NF)`.

An output's `rho` is the nullifier of the input in the same position, so output commitments are unique without a counter, as in v0.1.

**Tree.** A lean incremental Merkle tree (LeanIMT: a node with no right sibling passes up unchanged), depth 24, nodes `h(left, right, NODE)`. This is the same shape as v0.1's tree, with the new hash.

### 2.1 Transact (2 inputs, 2 outputs, two asset slots)

One AIR covers transfers, withdrawals and mixes. Publicly:
- **input i:** `nf_i` is the nullifier of a note whose commitment is a leaf under `root`, and the prover knows its `sk`. The path is checked only when the input's value is nonzero, so a zero-value input is a dummy;
- **output j:** `cm_j` is the commitment of a note with `rho_j = nf_j`;
- **every note** carries its slot's asset, and each limb is below 2^24;
- **per slot:** the inputs add up exactly to the outputs plus `out_s`, the slot's outflow (withdrawal and fee). `pa_s` must equal the slot's asset whenever `out_s` is nonzero;
- **`extHash`** (recipient, relayer, fee, deadline, ciphertexts, chain id, pool address) is a public value bound by the transcript. As in v0.1, the proof commits to it and the contract recomputes it.

**AIR layout** [counted, `src/air.rs`]. The AIR does one Poseidon2 permutation per row, so the trace is 64 rows of 377 columns:
- **24 state columns + 213 S-box columns.** The S-box output is a column, so each constraint is degree 7 or less;
- **a one-hot phase (64 columns).** It fixes which row does what (the schedule in `air::schedule`: for each input nk, pk, P, R, cm, 24 path levels, nf; then each output's R and cm). It also pins the trace height. Plonky3 0.4.3 has no preprocessed or periodic columns, so the phase is witnessed and constrained;
- **carried registers.** `nk`, `cm`, the running Merkle node, the per-slot value sums and the slot assets carry from row to row, so a later row can't swap in another value;
- **path bits** `right` and `empty` per level;
- **range checks.** 32 base-8 digit columns constrained by `d (d-1) … (d-7) = 0` (degree 8) rebuild the four 24-bit limbs;
- **balance.** Eight limb accumulators and six carries in [-3, 2] check the balance limb by limb at the last row.

| AIR | Width | Rows | Constraints | Max degree | Public values |
|---|---:|---:|---:|---:|---:|
| transact | 377 | 64 | 653 | 8 | 58 |
| deposit | 317 | 4 | 297 | 8 | 29 |

Constraint degree 8 needs `log_blowup ≥ 3`, and the quotient splits into 8 chunks. Both configurations below meet that.

**Public values, transact (58 BabyBear elements):**

| Offset | Value |
|---|---|
| 0–7 | `root` |
| 8–15, 16–23 | `nf0`, `nf1` |
| 24–31, 32–39 | `cm0`, `cm1` |
| 40, 41–44 | `pa0`, `out0` (4 limbs) |
| 45, 46–49 | `pa1`, `out1` (4 limbs) |
| 50–57 | `extHash` |

v0.1 has 8 BN254 inputs (root, nf0, nf1, cm0, cm1, slot0, slot1, extHash). The packing changes, not the content.

### 2.2 Deposit (optional, §8)

The deposit AIR proves `cm = h(av, h(P, rho, R), CM)` for a public asset, amount, rho, cm and extHash, with `P` private. It runs 2 permutations plus 2 padding rows. Public values (29): `asset`, 4 amount limbs, `rho` (8), `cm` (8), `extHash` (8).

### 2.3 Tests

18 tests, all passing [measured, `cargo test`]. 11 are statement tests in `src/tests.rs`:
- **honest proofs verify:** a transfer, a withdrawal, a deposit, a dummy input;
- **a wrong nullifier is refused**, both a wrong public value and a trace whose nullifier row hashes another key;
- **a broken Merkle path is refused**, both a flipped sibling and a note not in the tree;
- **an unbalanced transfer is refused**, and so is value moved across slots;
- **wrong publics are refused:** a withdrawal claiming another asset, a deposit of another amount;
- **mutated proofs are refused:** 17 single-byte flips, a wrong trace height, a deposit proof offered as a transact;
- **the constraint counts are pinned.**

The other 7 cover the hash and the notes: round numbers, internal-matrix invertibility, the external layer against Plonky3's, stable and distinct constants, domain tags and the trace, limb recomposition, and the frontier's root against the full tree's. Dishonest traces are built directly, and `src/check.rs` names the row and constraint each one breaks, so a refusal comes from the intended constraint, not from a malformed proof.

## 3. The hash, and the on-chain tree

**Choice: Poseidon2 width 24 over BabyBear**, with our own round constants: keccak256 of `"p00rtal poseidon2 babybear w24 v1"` and a counter, reduced by rejection sampling. The internal matrix is `J + diag(-2, 2^0 … 2^16, 2^18 … 2^23)`; the external layer is the paper's `circ(2·M4, M4, …)`. Width 24 takes two 8-element digests and a tag in one permutation. A width-16 permutation would need two calls per node.

**Why not keccak inside the AIR** [measured, same configuration]. A Merkle path of 24 keccak nodes needs about 64 Keccak-f permutations per input. An AIR with only those 64 permutations is 2,633 columns × 2^11 rows. It takes **5.2 s** to prove on pc-1t and **16.5 s** under phone-class, at 400,480 B and 352 MiB. The whole Poseidon2 transfer is 65 ms / 130 ms. A keccak pool would keep the tree's on-chain gas but move proving to a worker. That trade is §6's, and it loses.

**What changes on chain.** v0.1's tree hashes with a BN254 Poseidon2 (t = 3) contract, 9,916 gas a hash warm [measured, v0.1]. The new tree hashes with `Poseidon2BB24`, which `starkbench sol` generates: an unrolled Yul permutation over packed `uint256` digests, lane i in bits 32i. A forge test checks it against the Rust hash.

| Per hash or insert | Gas | Basis |
|---|---:|---|
| `Poseidon2BB24.hash` | **74,277** | [measured] forge, solc 0.8.33, optimizer 200 |
| keccak256 of the same 96-byte input | 217 | [measured] same test |
| LeanIMT insert and root fold, Poseidon2BB24, average of 64 | **228,907** | [measured] |
| LeanIMT insert and root fold, keccak, average of 64 | 6,865 | [measured] |
| v0.1 BN254 Poseidon2 hash, warm | 9,916 | [measured] `an internal record` |

**Tree hashes per operation** [counted, `starkbench tree`, the frontier model]:
- at 1 M leaves: **9.88** per deposit, **10.88** per transfer;
- at 2^24 leaves: **12** and **13**.

**The hash costs 7.5× v0.1's** (74,277 vs 9,916 gas) [measured]: the EVM has no 31-bit arithmetic, so each of the 213 S-boxes and 30 linear layers pays full 256-bit `mulmod`/`mod` and memory traffic. Per transfer at 2^24 leaves (13 hashes) that is about **0.97 M gas** of tree work, about **$0.010** on Base at the §5.4 prices [estimate]; per deposit (2 commitment hashes + 12 tree hashes) about 1.04 M gas. It is real but small next to the proof's calldata and verification (§5.4). Ways down, not built: a hand-scheduled stack version of the permutation (the generated one keeps the state in memory and reduces every lane each round); the lazy root and shared fold of `an internal record`, which takes the fold hashes off each user operation; or a keccak tree with keccak in the AIR, which the keccak comparison above rejects on proving time.

**Canonical lanes.** A BabyBear element has many 32-bit encodings below 2^32. The contract must reject any lane ≥ p = 2^31 − 2^27 + 1 in a nullifier, commitment or root it receives. Otherwise one nullifier has several encodings, and the spent-set check can be passed twice. The Rust verifier canonicalises. The contract has to check, since it keys storage by the packed word.

## 4. Configuration (one place)

`crates/p00r-pool-stark/src/config.rs` holds the field, the FRI hash, `LOG_BLOWUP`, `NUM_QUERIES`, `POW_BITS` and the transcript. Cargo features switch it:

| Build | Blowup | Queries | Grinding | Conjectured bits | FRI hash |
|---|---:|---:|---:|---:|---|
| default (PQ9's working choice) | 16 | 21 | 16 | 100 | Keccak-256 |
| `params-pq2` | 8 | 34 | 16 | 118 | Keccak-256 |
| `fri-poseidon2` (comparison only) | 16 | 21 | 16 | 100 | Poseidon2 BabyBear-16 |

Conjectured bits are queries × log2(blowup) + grinding (ethSTARK documentation, ePrint 2021/582, §5.10.1). The proven-soundness reading is lower; PQ9's `scripts/pq9/params.py` computes both. A cryptographer should re-check before real value.

**Transcript binding** [counted]. Plonky3's `prove` and `verify` don't observe the public values or the trace height, so we observe a label, the parameters, the height and the public values first. p3-fri 0.4.3 also samples its batching challenge before the opened values enter the transcript. `config::BoundPcs` observes them first, the same fix as PQ9's `ObservingPcs`. The verifier pins the trace height read from the proof before deserialising.

## 5. Numbers

### 5.1 Native, by profile

Default configuration. Each cell is the median over 3 interleaved repetitions of the per-run median of 11 proofs; each proof is a different transcript, so the 16-bit grinding's luck averages out. Data: `crates/p00r-pool-stark/bench/stark-local.jsonl`.

| | pc-1t | lowend-1cpu | phone-class |
|---|---:|---:|---:|
| transact prove (ms) | 65.3 | 63.8 | 130.1 |
| transact verify (ms) | 8.3 | 8.6 | 18.0 |
| deposit prove (ms) | 27.3 | 27.9 | 50.0 |
| deposit verify (ms) | 6.4 | 6.4 | 11.0 |
| peak memory, prove / verify | 5.0 / 3.7 MiB | 5.0 / 3.7 MiB | 5.0 / 3.7 MiB |

**Proof sizes:** transact **92,520 B**, deposit **57,880 B** (bincode).

**`params-pq2`** (8×, 34 queries; `bench/stark-local-8x34.jsonl`) [measured]:
- transact: 133,060 B; prove 51 / 54 / 97 ms; verify 13 / 14 / 29 ms (pc-1t / lowend-1cpu / phone-class);
- deposit: 82,596 B.

So 18 more conjectured bits cost 44 % more bytes and no more prove time (51 vs 65 ms on pc-1t: fewer, cheaper rows in the LDE outweigh the extra queries).

**`fri-poseidon2`** (pc-1t only; `bench/stark-local-fri-poseidon2.jsonl`) [measured]: prove 148 ms, verify 11 ms. That is 2.3× slower to prove than keccak, and the EVM has no cheap Poseidon2, so it stays a comparison.

### 5.2 wasm32, in V8

`bench/wasm-profiles.sh` runs the same prover compiled to wasm32 in Node 24's V8 (the engine of Chrome), single thread. Each cell is the median of 3 × 11 runs; data in `bench/stark-wasm-local.jsonl`.

| | pc-1t | lowend-1cpu | phone-class |
|---|---:|---:|---:|
| transact prove (ms) | 79.5 | 119.3 | 178.5 |
| transact verify (ms) | 9.4 | 10.4 | 19.1 |
| deposit prove (ms) | 33.9 | 42.8 | 62.0 |
| peak memory, whole Node process | 68 MiB | 68 MiB | 68 MiB |

- **Module size:** 684,094 B, 154,395 B gzip -9.
- **A mutated proof is refused** in wasm too.
- Firefox's engine and real phones are not measured. The phone check is LAN testing (PQ-G3).

### 5.3 With PQ9's code

A scratch crate proved this repository's `PoolAir` with `p00r_stark::prove` and `PARAMS` from PQ9's commit 9f184c39, unmodified on both sides. It then verified the proof, refused a wrong public value, and serialised the proof with `calldata::to_calldata` [measured, one run, pc]:

| | transact | deposit |
|---|---:|---:|
| verifies / wrong public refused | yes / yes | yes / yes |
| prove / verify (ms) | 58 / 8.6 | 23 / 6.9 |
| calldata (PQ9's format) | **88,873 B** (82,637 non-zero) | **54,905 B** (45,081 non-zero) |
| `calldata::expected_len` formula | matches | matches |

### 5.4 Cost on Base, per proof

**[estimate], in ETH and USD only**, with the 2026-12-03 prices of `an internal record` [sourced there]: ETH $1,615.48, Base 0.00648 gwei, L1 data 0.642 gwei/byte.

**Inputs:**
- **calldata gas:** 16 per non-zero byte and 4 per zero byte. That is 1,347,136 for a transact proof and 760,592 for a deposit proof;
- **EIP-7623 floor:** 3,388,840 and 1,922,480. The floor applies only when execution gas is lower;
- **verify gas:** not measured yet. PQ-G9's bracket is 3–10 M;
- **ciphertexts:** the same as v0.1's in both cases, so left out.

| Proof | L2 gas | USD L2 | USD L1 data | **USD total** |
|---|---:|---:|---:|---:|
| transact, verify 3 M | 4.37 M | 0.046 | 0.092 | **0.14** |
| transact, verify 10 M | 11.37 M | 0.119 | 0.092 | **0.21** |
| deposit, verify 3 M | 3.78 M | 0.040 | 0.057 | **0.10** |
| v0.1 Groth16 transfer, whole tx | 457,369 | 0.005 | ~0.002 | **~0.007** |

A STARK transfer is about **20–30×** today's Groth16 transfer on Base. That is still cents, and the relayer's fee (gas × 1.2) passes it to the user. PQ9's pruned-calldata option would lower the L1 part (shared Merkle siblings, `scripts/pq9/params.py`).

## 6. Where proving runs

**In the user's tab or phone, not in a prover worker.**

| | Groth16 v0.1 | STARK (this) |
|---|---:|---:|
| transfer prove in the tab | 2.8–4.6 s, Firefox [measured, BLACKPAPER §9.7] | 0.08 s pc / 0.18 s phone-class, V8 [measured] |
| memory | tens of MiB plus the proving key | 5 MiB native, 68 MiB for the whole Node process |
| artifact to download | the Groth16 proving key | the 154 KB (gzip) wasm module, no key |

- **Speed:** proving is 15–60× faster than what the tab does today, and under 200 ms even at half a CPU. A worker would add a network hop longer than the proof itself.
- **Privacy:** a worker would see the spending witness: `sk`, the notes, the path.
- **Size:** the proof is 92 KB. That matters for gas (§5.4), not for where it is made.

A worker only makes sense for the keccak-in-AIR design (16.5 s at phone-class), which §3 rejects.

## 7. Deposits: with or without a proof

**Recommendation: deposits stay proof-less**, as in v0.1. The contract receives `asset`, `amount` and `P` from the depositor, and computes `cm = h(av, h(P, leafIndex, R), CM)` itself with 2 `Poseidon2BB24` calls, about 148,600 gas [measured: 2 × 74,277]. `rho` is the leaf index, so it is unique.

The depositor is public anyway: the tokens come from their address. `P` is a one-time address that reveals nothing about `pk`. A deposit proof would only hide `P`'s link to the commitment, which nobody but the depositor can use. It costs a 54,905-byte proof and its verification, **$0.10–0.17 a deposit** (§5.4), against about 1.04 M gas (~$0.011 on Base) for the proof-less deposit's hashes (§3).

The gate's text says "accepts deposits … only with hash-based (STARK) proofs". With a proof-less deposit no proof is involved, so no pairing-based proof is either. **The founder decides** whether that reading meets the gate. The deposit AIR is built and tested in case it doesn't.

## 8. The PQ9 alignment list

PQ9's prover is committed on branch `worktree-agent-a5b11e6ec49aba095` (9f184c39, `crates/p00r-stark`). Its Solidity verifier (`contracts/src/stark/StarkVerifier.sol`, an abstract contract with `_evalConstraints` per AIR) is still uncommitted, and its record is not written. §5.3 shows the AIR already works with PQ9's prover. To make the pool use PQ9's code:

1. **Parameters: aligned.** blowup 16, 21 queries, 16 grinding bits, keccak FRI. If PQ9's record picks other values, change the three constants in `config.rs` (or enable `params-pq2` for 8×/34). The AIR needs `log_blowup ≥ 3` (degree 8).
2. **Merkle leaf encoding: differs.** PQ9 hashes a row's u32 words **big-endian** (its `KeccakRowHash`). Ours is Plonky3's `SerializingHasher32`, little-endian. Compression is the same (keccak of left ‖ right).
3. **Transcript: differs.** PQ9 has its own `KeccakChallenger`: state starts at keccak256("p00r-stark/v1"); observations append BE 4-byte words or 32-byte digests; a sample is keccak(state ‖ pending) as a 256-bit BE integer mod p. Ours is Plonky3's `SerializingChallenger32` over a keccak `HashChallenger`. The Solidity verifier speaks PQ9's.
4. **Header: differs.** PQ9 observes `air_id, log_blowup, num_queries, pow_bits, degree_bits, len, publics`. We observe a label's bytes, then the same fields. Under PQ9's code the pool needs two AIR ids, one each for transact and deposit; §5.3 used ASCII "ptx1" and "pdp1" mod p.
5. **Opened-value binding: equivalent.** Our `BoundPcs` and PQ9's `ObservingPcs` both observe the claimed evaluations before FRI's batching challenge. Keep one, PQ9's.
6. **Limits.** PQ9's `MAX_LOG_LDE` is 27; transact's LDE is 2^10, deposit's 2^6. The verifier's `MAX_DEGREE_BITS` immutable needs ≥ 6 for transact.
7. **Proof format on chain.** PQ9's `calldata::to_calldata` (88,873 B for transact) replaces bincode on chain. Keep bincode only for the Rust verifier and the web app's local check, or drop it.
8. **Constraint evaluation in Solidity.** `PoolTransactVerifier is StarkVerifier` needs `_evalConstraints` for 653 constraints in the AIR's exact order: width 377, `LOG_QUOTIENT_DEGREE` 3, 58 public values. Write it with a generator from `PoolAir::eval` (a symbolic builder), not by hand. The Fibonacci child is 4 constraints per lane, which shows the shape.

**Simplest path:** once PQ9 lands on main, make `config.rs` re-export `p00r_stark::{config, Params, PARAMS}` and its prove/verify with two AIR ids. That turns items 1–5 into one import and deletes our `BoundPcs` and keccak challenger. The AIR, witness generation and tests don't change (§5.3).

## 9. Follow-up: the on-chain half (PQ-G13's contracts)

Not started here. PQ8 and PQ9 have contracts in flight, and no existing contract was edited.

1. **`PrivatePoolV2`.** v0.1's pool with:
   - `Poseidon2BB24` as the tree hasher;
   - packed 8-lane digests;
   - the canonical-lane check (§3) on `root`, `nf`, `cm`;
   - `transact(bytes proof, …)` building the 58 public values from its own state and arguments: `extHash` recomputed and split into 8 lanes, `out_s` split into 4 limbs, `pa_s`;
   - `deposit` computing `cm` on chain (§7).
2. **The verifier adapter.** `PoolTransactVerifier` (and `PoolDepositVerifier`, if the founder wants deposit proofs), children of PQ9's `StarkVerifier`, with generated `_evalConstraints` (§8 item 8). Gate: accept a real proof from `starkbench`, refuse the three PQ-G9 mutations plus a wrong nullifier, a wrong root and a wrong `extHash`.
3. **`extHash` to field.** v0.1's `extHash` is keccak mod the BN254 order. The new pool needs keccak → 8 lanes of 31 bits, with one encoding shared by the contract and `note::ExtData::hash`. Ours: 8 big-endian u32 words, each mod p.
4. **Gas and calldata, measured.** Per transfer: calldata, verify, tree inserts, nullifier stores, against §5.4's estimate and PQ-G9's 3–10 M bracket. Write them into `an internal record`.
5. **The lazy root / fold keeper** (`an internal record`). The same design with the new hash. Re-run its gas model with 228,907 gas per eager insert and root fold [measured, §3].
6. **Root history.** The ring of 256 recent roots, as v0.1; a root is one packed word.
7. **The 84532 deploy.** The deploy script deploys `PrivatePoolV2` and its verifier, and not the Groth16 pool or its development-key verifier. The dry run lists both absent: PQ-G13's evidence.
8. **`forge test`** for the new pool, plus `web/app/run-pool.sh` against it.

## 10. Follow-up: the web app and WASM

1. **`p00r-pool-wasm` on the new prover.** Swap `p00r-pool-circuit` (Groth16) for `p00r-pool-stark`'s `prove_transact`. The keys become BabyBear digests: `sk` from the ZIP 32 note key bytes, reduced to 8 lanes with domain separation.
2. **Note encryption v2.** Ciphertexts carry `blinding` and `rho` as 8-lane digests. Scanning checks `cm` with the new hash.
3. **The relayer** forwards a ~90 KB proof and the 58 public values; its fee quote takes §5.4's gas.
4. **The fold keeper** runs with the new hasher (§9 item 5).
5. **L-20, L-21, L-22 re-run on the new pool.** Their passes go stale when the pool changes. Then check **P-15, P-16 and L-29** on it.
6. **Phones.** Time `prove_transact` on the two phones and the tablet in a real browser (PQ-G3's harness, `scripts/pq3/run.py`). §5.2 is a stand-in.

## 11. Reproduce

From `crates/p00r-pool-stark` (standalone workspace; every crate version is already locked elsewhere in the repo, and `scripts/check-dep-age.py` passes):

```
cargo test -j4                                              # 18 tests
bench/profiles.sh bench/stark-local.jsonl 3                  # native, three profiles
FEATURES=params-pq2 bench/profiles.sh bench/stark-local-8x34.jsonl 3
bench/wasm-profiles.sh bench/stark-wasm-local.jsonl 3       # needs wasm-bindgen-cli 0.2.129, node
cargo run --release --bin starkbench -- sol bench/sol && (cd bench/sol && forge test -vv)
cargo run --release --bin starkbench -- tree 1048576         # hashes per insert
```

`bench/sol/` is generated and ignored by git. The PQ9 check of §5.3 was a scratch crate depending on both crates by path; it is not committed, since PQ9's crate is not on main.
