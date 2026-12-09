# Record: the private pool with hash-based proofs, on-chain side (PQ13, 2026-12-04)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

**Status:** built on a branch (`worktree-agent-a7460789375446621`), unaudited. **Stage:** local testing; nothing was broadcast to any network. Gate **PQ-G13** stays **not run**: its `web/app/run-pool.sh` check needs the web app on the new prover (§8), and the gate is judged on main.

**Follows** [the prover-side record](RECORD-pq13-stark-pool-prover-2026-12-04.md) (its §8–§9 lists) and [PQ9's verifier record](RECORD-pq9-stark-verifier-2026-12-04.md). The deposit rule is DECISIONS 2026-12-04 ("Pool deposits carry no proof in PQ13").

**Tags.** **[measured]** on this PC (12 threads, shared; 1-minute load 4–6 during the runs); **[counted]** from the code; **[estimate]** with its formula. Every economic number is **in ETH and USD only**, with the 2026-12-03 prices of `an internal record` (ETH $1,615.48, Base 0.00648 gwei, L1 data 0.642 gwei a byte).

## 1. Summary

| Question | Answer | Basis |
|---|---|---|
| What exists | `PrivatePoolV2` (deposits computed on chain, transfers and withdrawals with STARK proofs), `PoolStarkVerifier` (PQ9's `StarkVerifier` with the pool's AIR), `Poseidon2BB24Hasher`, the 84532 deploy script, its dry run, forge tests on real proofs | [counted] |
| Proof system and parameters | PQ9's `p00r-stark`, unchanged: BabyBear, Keccak-256 trees and transcript, blowup 16, 21 queries, 16 grinding bits (100 conjectured bits; provable 53, Johnson). One config place: `crates/p00r-stark` `PARAMS`, re-exported by `crates/p00r-pool-stark/src/config.rs` | [counted] |
| Transfer, one transaction (dry run, 84532 anvil) | **10,155,685 gas**, **102,404 B** of calldata (proof 99,161 B) | [measured] |
| Withdrawal | **10,201,773 gas**, 102,404 B | [measured] |
| Deposit | **370,139–433,496 gas** (token transfer, 2 commitment hashes, tree), 1,380 B, at 0–2 leaves | [measured] |
| Cost on Base in USD | **$0.213** a transfer ($0.106 L2 gas + $0.106 L1 data), the top of the prover record's $0.14–0.21; **~$0.006** a deposit | [estimate] from the receipts |
| Privacy finding | An unblinded proof gave away the spent commitments and the asset; fixed with random blinding rows (§3). The quotient chunks are still unmasked: a cryptographer's check before real value | [measured] |
| Mutations | query opening → `QueryOpeningMismatch(0,0)`; FRI fold → `FriFoldMismatch(0,3)`; public input (relayer fee, recipient) → `OodEvaluationMismatch()`; also refused: wrong nullifier, double spend, non-canonical encoding, unbalanced transfer, wrong asset, wrong commitment, unknown root | [measured] forge |
| 84532 deploy | `contracts/script/private/DeployPoolV2.s.sol`: hasher, verifier, pool; **no Groth16 pool, no development-key verifier**. Dry run: every receipt status 1 | [measured] §6 |

## 2. Task 1: one prover for the pool and PQ9

`p00r-pool-stark` now depends on `p00r-stark` and proves with it (commit 8a179d92):
- `config.rs` re-exports PQ9's `Config`, `Params`, `PARAMS`, challenger and calldata; the pool has two AIR ids, `ptx1` (transact) and `pdp1` (deposit). The `params-pq2` feature (8×, 34 queries) stays as an explicit override; nothing changed silently.
- `prover::to_calldata` writes PQ9's calldata format; `p00r_stark::calldata` gained `opened_values` and `commitments` for the privacy test.
- The pool's own `BoundPcs` and keccak challenger are gone. `cargo test` in `crates/p00r-stark`: 7/0.

## 3. Privacy: blinding rows

The founder's first priority. Plonky3 0.4.3 has no hiding PCS: the out-of-domain openings are evaluations of the trace's low-degree extension, and the transact AIR holds the spent commitments, the slot assets and the nullifier key constant over whole blocks of rows. `src/privacy.rs` replays the transcript as an observer would and solves for them from one proof's openings.

- **Before** [measured]: from a PQ13 proof the observer recovered **both spent commitments** and **the slot asset**.
- **Fix** (`air.rs`, `prover.rs`): the trace is 2H rows, H scheduled rows then H rows of uniformly random field elements (OS randomness, rejection-sampled) with every phase flag 0. Each constraint is gated by `active` (the sum of the phase flags) or its role flag; the last row must have `active = 0`, which pins the height to 2H. The base-4 digit check (degree 4, gated 5) keeps the quotient degree at 8.
- **After** [measured]: the same observer gets a wrong answer for each value; the test `an_observer_learns_nothing_from_the_openings` asserts it.
- **Cost:** transact AIR 377 → **393 columns**, 64 → **128 rows**, 653 → **669 constraints**; proof 88,873 → **99,161 B**.
- **Left (cryptographer's question):** the quotient chunks are committed and opened unmasked. The blinding rows make the trace openings uniform; whether the quotient openings leak anything about the witness is not analysed here. Due before any real value, with PQ-G12's cryptographer.

## 4. The contracts

**`PrivatePoolV2`** (`contracts/src/private/v2/`), v0.1's eager-root pool with:
- packed 8-lane digests (lane i in bits 32i); every root, nullifier, commitment and deposit part must have canonical lanes (< p), so a note has one spent-set key (`NonCanonical`);
- `deposit(asset, amount, p, ct)`: no proof; `cm = h(av, h(p, leafIndex, R), CM)` computed on chain;
- `transact(TxArgs, ExtData)`: builds the proof's **58 public values** from its own state and arguments (root, 2 nullifiers, 2 commitments, per-slot asset and four 24-bit outflow limbs, `extHash` as 8 big-endian words mod p) and calls `verifier.verifyTransact`. The relayer fee, fee slot, recipient, executor, gas drop, validity window and both ciphertexts are inside `extHash`, so a changed fee fails the proof;
- a ring of 256 recent roots; the Groth16 pools are untouched.

**`Poseidon2BB24Hasher`** (generated): `staticcall(abi.encodePacked(a, b, tag))` returns `h(a, b, tag)`. It refuses another length, a non-canonical lane, a tag ≥ 2^31. The first, unrolled version was 34,748 B of runtime, over EIP-170's 24,576 B (forge tests do not enforce the limit; the dry run would have failed). Rolled: **3,283 B**, **95,420 gas** a warm hash (77,464 unrolled).

**`PoolStarkVerifier`** (generated): `StarkVerifier(ptx1, width 393, log quotient degree 3, 58 public values, log blowup 4, 21 queries, 16 bits, degree bits 7)` with `_evalConstraints` from a generator.

**The generator** (`crates/p00r-pool-stark/src/evalgen.rs`, binary `poolgen sol`):
- reads the AIR's symbolic constraints (`get_symbolic_constraints`, the same `eval` the prover uses), hash-conses them into a straight-line program with constant folding: 6,358 slots, 5,554 records, 245 constants;
- encodes it as a 30,088-byte blob (5-byte records), stored in two data contracts the verifier deploys in its constructor and reads with `extcodecopy`; a Yul interpreter folds `acc = acc·α + c`;
- **checked against the Rust AIR**: `the_tape_computes_the_airs_constraints` (the program equals the AIR's constraints at random points), `the_blob_folds_like_the_tape`, and a drift test that the committed `.sol` files equal the generator's output.

## 5. Gas and calldata per action

**Forge** (in-test calls; execution gas excludes the 21,000 base and calldata):

| Item | Gas | Notes |
|---|---:|---|
| deposit, average of 3 | 360,236 | small tree |
| transfer, execution | 8,616,737 | input 102,404 B |
| withdrawal, execution | 8,756,899 | |
| `verifyTransact` alone | 8,043,982 | PQ9's fixture verify was 1.3–3.0 M; the pool's 393 columns and 669 constraints |
| of which `_evalConstraints` | 3,324,305 | about 600 gas a record |
| one tree hash by staticcall | 95,420 warm / 97,567 cold | |

**Dry run** (receipts, scripts/pq13/dry-run.sh, [data](../data/pq13-pool-v2-dryrun-2026-12-04.json)):

| Action | gasUsed | Calldata | EIP-7623 floor | USD L2 | USD L1 data | **USD** |
|---|---:|---:|---:|---:|---:|---:|
| deposit 1 | 370,139 | 1,380 B | 71,610 | 0.0039 | 0.0014 | **0.005** |
| deposit 2 | 416,388 | 1,380 B | 71,580 | 0.0044 | 0.0014 | **0.006** |
| deposit 3 | 433,496 | 1,380 B | 71,640 | 0.0045 | 0.0014 | **0.006** |
| transfer | 10,155,685 | 102,404 B | 4,084,790 | 0.106 | 0.106 | **0.213** |
| withdrawal | 10,201,773 | 102,404 B | 4,083,800 | 0.107 | 0.106 | **0.213** |

In ETH and USD, on Base at the 2026-12-03 prices. Against the estimate:
- **$0.21 a transfer, the top of the $0.14–0.21 range** [estimate]; about 30× v0.1's Groth16 transfer (~$0.007). The relayer's fee passes it to the user.
- **Tree growth** [estimate from the code]: an insert hashes once per trailing one of the leaf index and the root fold once per set bit; near 2^24 leaves that is about 14 hashes a deposit (~1.3 M gas, ~$0.014) and about 13 more a transfer (+1.2 M, ~$0.013). The dry run's 0–6 leaves understate it. The lazy root of `an internal record` removes the fold from each action.
- **Where the gas goes**: verify 8.0 M of 10.2 M; of the verify, 3.3 M is the constraint interpreter and most of the rest is the 393 columns' openings (hashing 21 × 393 words a query set). Two savings not taken here: compile the program to straight Yul instead of interpreting it (bounded by EIP-170, so split across contracts), and fewer columns.

## 6. The 84532 deploy and its dry run

`contracts/script/private/DeployPoolV2.s.sol` refuses every chain but 84532, 31337 and 31338. It deploys the hasher, `PoolStarkVerifier` and `PrivatePoolV2` (with `POOLV2_TOKENS`, or `POOLV2_TEST_TOKENS=1` for two fresh test assets), imports neither `PrivatePoolLazyRoot` nor `PoolTransactVerifier`, and checks that the pool's verifier is the STARK one. `PoolV2Smoke.s.sol` then runs the scenario with proofs `poolgen fixtures` makes for the deployed address and chain id.

`scripts/pq13/dry-run.sh` (from the repository root): a plain anvil on 127.0.0.1:19713, `--chain-id 84532 --prune-history 4000 --hardfork prague`; both scripts with `--broadcast --slow` under `timeout 600`; anvil's first dev account, unlocked. **[measured], 2026-12-04:**
- created contracts, from the broadcast log: `TestAsset` ×2 (895,812 gas each), `Poseidon2BB24Hasher` (762,163), `PoolStarkVerifier` plus its two data contracts (8,705,175, 46,488 B), `PrivatePoolV2` (1,676,195). **No Groth16 pool, no development-key verifier** (`"groth16Pool": false` in the deploy's JSON);
- three deposits whose on-chain commitments equal the prover's; the transfer and the withdrawal; **every receipt status 1**;
- simulated against the deployed pool and refused with their named errors: a query opening, a FRI fold, a public input (the relayer's fee).

The founder's command for the real 84532 deploy is in the script's header. Its token list (`POOLV2_TOKENS`) is the demo's test assets; nobody has broadcast it.

## 7. Tests

- `cargo test` in `crates/p00r-pool-stark`: **23/0** (honest proofs, refusals, blinding, the privacy test, the generator's three checks, the scenario's proofs verify and the unbalanced one does not).
- `cargo test` in `crates/p00r-stark`: **7/0**.
- `forge test --match-path 'test/private/P*V*.t.sol'`: **13/0** in `PrivatePoolV2.t.sol` plus 1/0 in `PoolStarkVerifierGas.t.sol`. The whole suite, `forge test -j2` at 2ff51384: **1,161 passed, 0 failed, 1 skipped** (148 suites): the existing pools and scripts unbroken.

## 8. What is left

For PQ-G13 (the web half; L-20, L-21, L-22 go stale when the pool changes): **Items 1–5 and 7 built on a branch (2026-12-04, `worktree-agent-a9674aace88baaccc`); item 6 not needed while roots are eager: [the web-side record](RECORD-pq13-web-stark-pool-2026-12-04.md).**
1. **`p00r-pool-wasm` on the STARK prover.** Swap `p00r-pool-circuit` (Groth16) for `p00r-pool-stark`'s prover and `to_calldata`; keys as BabyBear digests (`sk` from the ZIP 32 note key bytes, reduced to 8 lanes with a domain tag); `deposit_commitment` with the new hash (`scenario::deposit_commitment`).
2. **Note encryption v2** with 8-lane `blinding` and `rho`; the scanner checks `cm` with the new hash.
3. **`web/app/pools.js` and `pool-worker.js`**: `transact(TxArgs, ExtData)` with the ~100 KB proof; no proving key to download.
4. **The relayer** forwards ~102 KB of calldata; its fee quote uses §5's gas.
5. **`web/app/run-pool.sh`** against `DeployPoolV2` (today it deploys `DeployDemoPool`'s Groth16 pool).
6. **The fold keeper / lazy root** with the new hasher (`an internal record`).
7. Re-run **L-20, L-21, L-22**; check **P-15, P-16, L-29** on the new pool; time the prover on the phones (PQ-G3).

Before real value:
- the quotient-chunk question (§3) to a cryptographer;
- an audit of the generated verifier and its interpreter;
- the gas savings of §5 if Base fees make $0.21 a problem.

## 9. Reproduce

```
cd crates/p00r-pool-stark && cargo test --offline -j4 --release
cargo run --offline -j4 --release --bin poolgen -- sol ../../contracts          # regenerates the two .sol files
cargo run --offline -j4 --release --bin poolgen -- fixtures ../../contracts/test/fixtures/stark/pool-v2 \
  31337 0xc7183455a4C133Ae270771860664b6B7ec320bB1 0x00000000000000000000000000000000000beef1
cd ../../contracts && forge test --match-path 'test/private/P*V*.t.sol' -vv
cd .. && scripts/pq13/dry-run.sh
```
