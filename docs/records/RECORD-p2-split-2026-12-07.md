# RECORD: P2 in two transactions (2026-12-07)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

Stage: **local testing** (this PC, a local anvil, headless Firefox). Nothing deployed. Unaudited.
Every economic number is **in ETH and USD only**, priced at the snapshot of
[the size study](../MODEL-p2-tx-size-v0.1.md) (ETH $1,615.48; Base 0.00648 gwei a gas plus
0.642 gwei a calldata byte of L1 data fee).

**Why.** Base Sepolia refuses any transaction over 131,072 B and a P2 transact is 143–150 KB
([rehearsal](RECORD-p2-local-rehearsal-2026-12-06.md), addendum). The founder chose option (c) of
the [size study](../MODEL-p2-tx-size-v0.1.md) on 2026-12-07 ([DECISIONS](../DECISIONS.md), last
row): the same P2 proof, sent in two transactions.

**Result.** Built and passing at local testing: every signed transaction is at most **82,520 B**
(target 120,000 B); a spend costs **12.86 M gas** in two parts (one transaction: 12.27 M) and
**$0.290** on Base ($0.286 in the model); the split verifier agrees with the one-transaction
verifier on **2,053 cut cases with 0 disagreements**; `POOL_PARAMS=p2 web/app/run-pool.sh` passes
**51 of 51** with all four assets, and the default gate passes unchanged. The soundness is P2's:
154.5 bits conjectured, **101.5 provable bits under the Johnson reading (classical)** if that
reading holds for batched FRI with DEEP, 62.0 under unique decoding [model, unchanged].

## Design

**Independent halves** (the study's §7). The relayer cuts the one-transaction calldata at the
median of the proof's distinct query indices (`p00r_stark::calldata::split_calldata_zk`, in the
browser's pool module: the tab already holds the proof). Each part is the one-transaction format's
query section for its own indices: rows, the two input multi-proofs and the FRI rounds re-encoded
for that subset (nodes both halves need are sent twice); part 1 also carries the header.

- **`verifyPart1(part1, pv)`** (`StarkVerifier5`): the header, the out-of-domain check, grinding,
  the index draw, and the lower half's queries through FRI. Returns the state part 2 needs, 26
  words: the transcript after grinding (`seed`), `n`, keccak of the public values, the trace and
  quotient roots, ζ, the PCS α, the two reduced-opening constants, the final polynomial, the FRI
  roots and betas.
- **`verifyPart2(stateHash, state, part2, pv)`**: `keccak(state) == stateHash`, the public values'
  hash, the degree; redraws the indices from `seed`, recomputes the α powers and ζg; the upper
  half's queries through FRI. Part 1 alone is sound for half the queries, so a part 1 cannot be
  forged cheaply (the reason the "pipeline" variant, which defers every query to part 2, was not
  built: a cheap part 1 would let anyone lock notes).
- **`PrivatePoolV2Split`** (new contract; `PrivatePoolV2` only gains `virtual` on `transact`, and its
  runtime bytecode is identical to before but for the metadata hash [measured, 7,880 B]):
  - `transactPart1(t, h)`: `h` is `ExtData` with the two ciphertexts as their keccak256 (same
    `extHash`). Requires `executor` set and `== msg.sender`; `transact`'s cheap checks; refuses a
    nullifier locked by another part 1 (`NullifierLocked`); `verifyPart1`; stores
    `pending[keccak(seed, sender)] = keccak(stateHash, nf0, nf1, until)` and locks both nullifiers
    through block `until = block.number + 30`.
  - `transactPart2(t, e, state)`: same sender (the executor), the entry must match the state and
    nullifiers, not after `until`; re-derives the outflows and `extHash` from the full `ExtData`;
    `verifyPart2`; deletes the entry and the locks; then `transact`'s effects and transfers (the fee
    is paid only here).
  - `clearExpired(...)`: anyone, after `until`; frees the locks unless a later part 1 holds them;
    the key stays used (`KeyUsed`), so one proof locks at most once.
  - `transact` (one transaction) reverts `SplitOnly`; views `part1State` and `checkPart2` for the
    relayer's preflight.
- **Relayer** (`pool-relayer`, `src/poolrelay.rs`): one request carries `data` (`transactPart1`)
  and `data2` (`transactPart2` with an empty state). It checks the two calls name the same spend
  (`split_mismatch`), runs `transact`'s checks, reads the state with `part1State` (which verifies
  part 1), checks part 2 against it with `checkPart2`, refuses any signed transaction over 120,000 B
  (`too_large`), prices both (part 1's estimate + `checkPart2`'s + 650,000 for part 2's effects),
  sends part 1, waits for its receipt, then sends part 2 (tried twice; `part2_failed` after part
  1). No new Rust dependency in the worker: the cut happens in the tab.
- **App**: "step 1 of 2" when the request goes out, "step 2 of 2" once part 1 has landed; both
  receipts are checked; the gate reports each part's size and gas.
- **Deploy**: `DeployPoolV2` with `POOLV2_SPLIT=1` (needs a P2 `POOLV2_VERIFIER`); default unchanged.

The one-transaction encoder and the degree-4 verifier are untouched: `PoolStarkVerifier` inherits
`StarkVerifier`, not `StarkVerifier5`; `p00r-pool-stark`'s tests pass in both configurations (28
and 28) [measured]. The refactor of `StarkVerifier5` for the split made the one-transaction P2
verification 31,054 gas cheaper (mean of the 14 corpus bases, 9,311,572 → 9,280,518) [measured].

## Sizes and gas [measured]

**Tab-made proofs, the real relayer** (`POOL_PARAMS=p2 web/app/run-pool.sh`; 4 transfers and 4
withdrawals; the 3 fee-note transfers are not in these rows):

| asset | action | part 1 signed B | part 1 gas | part 2 signed B | part 2 gas | both, gas |
|---|---|---:|---:|---:|---:|---:|
| test zZEC | transfer | 79,288 | 8,659,021 | 72,376 | 4,147,925 | 12,806,946 |
| test zZEC | withdrawal | 80,824 | 8,711,830 | 69,016 | 4,132,168 | 12,843,998 |
| pUSD | transfer | 81,592 | 8,758,603 | 71,128 | 4,084,604 | 12,843,207 |
| pUSD | withdrawal | 80,664 | 8,712,169 | 71,288 | 4,203,912 | 12,916,081 |
| pBTC | transfer | 79,704 | 8,657,451 | 70,680 | 4,384,035 | 13,041,486 |
| pBTC | withdrawal | 82,520 | 8,782,505 | 67,352 | 4,078,255 | 12,860,760 |
| pETH | transfer | 79,064 | 8,623,720 | 69,784 | 4,226,219 | 12,849,939 |
| pETH | withdrawal | 79,064 | 8,626,909 | 67,928 | 4,072,231 | 12,699,140 |

Signed bytes are calldata + 116 (the envelope measured on Base Sepolia). The 14 corpus proofs, cut
by `verdiff split`: part 1 74,637–82,465 B and part 2 62,948–69,476 B of proof
(`test/fixtures/stark/differential-p2/split-sizes.tsv`).

| | model (study §7) | measured |
|---|---:|---:|
| largest signed transaction, part 1 / part 2 | 84,556 / 77,070 B (p99.9) | **82,520 / 72,376 B** (max of 8) |
| gas of a spend, both parts | 12.40 M (+0.9 % on 12.29 M) | **12.86 M** (12.70–13.04 M), +4.8 % on the same gate's one-transaction 12.27 M ([rehearsal](RECORD-p2-local-rehearsal-2026-12-06.md)) |
| part 1 / part 2 gas | ~8.2 M / ~4.2 M | **8.69 M / 4.17 M** (means) |
| calldata of a spend | 150,774 B | **150,052 B** (mean) |
| Base cost of a spend in USD | $0.286 | **$0.290** ($0.285–0.293) |

Where the model is low: verification alone costs 509,133 gas more in two parts than in one (mean of
the 14 bases: one transaction 9,281,315; part 1 7,246,364; part 2 2,544,084)
(`test/p2split/P2SplitVerifier.t.sol`). Part 2 rebuilds the field tables and the α powers, redraws
the 46 indices from the transcript, and both halves send their shared Merkle nodes; the model
counted only the stored hash, the second transaction and the repeated bytes. Part 2's effects
(entry and locks, nullifiers, leaves, root, transfers) cost 482,532 gas above its verification on a
transfer (`test_checkPart2AndPart2Overhead`). Every part is far under EIP-7825's 16,777,216.

## The differential [measured]

`verdiff split` (Rust) cuts every case of the P2 corpus (4,442 cases, 44 mutation classes) that the
strict encoder accepts (1,045; the 3,397 others are malformed, refused by the one-transaction
verifier too) and adds 1,008 split-only mutations (classes 100–111: part 2 of another proof, part
1 of another proof with this proof's part 2, the parts swapped, a cut one index off the median,
parts truncated or extended, random bit flips in either part, a multi-proof node dropped or added,
a row pair duplicated, a non-canonical sibling or row word, the one-transaction calldata as either
part). `test/p2split/P2SplitDifferential.t.sol` (`SPLIT_STRIDE=1`) runs all 5,450 entries:

- **2,053 cases with both verdicts, 0 disagreements**: the split accepts exactly what the
  one-transaction verifier accepts (6 honest bases, 8 prover-built `v + p` bases), every corpus
  mutation class is still refused across the split, and all 1,008 split-only mutations are
  refused.
- Per-case TSV: `contracts/out/verdiff-p2-split-sol.tsv`.

## Attacks [measured: `test/p2split/PrivatePoolV2Split.t.sol`, 14 of 14 pass; `P2SplitVerifier.t.sol` 3 of 3]

| attack | result |
|---|---|
| one-transaction `transact` on the split pool | refused (`SplitOnly`) |
| part 1 replayed by another sender | refused (`NotExecutor`); naming the copier as executor changes `extHash`, so the proof fails; `executor = 0` refused |
| part 2 from another sender (fee front-running) | refused (`NotExecutor`); the entry is keyed by part 1's sender; the fee is paid only in part 2, to its sender |
| part 2 with another proof's half (same spend proved again; another statement; one bit changed) | refused by the verifier |
| part 2 with a forged state (each of 26 words flipped), another proof's state, swapped nullifiers | refused (`NoPending`) |
| part 2 with a changed `ExtData` or commitment | refused (`SplitStateMismatch`: the public values' hash differs) |
| a state changed in any word with its hash recomputed (a caller that skips the binding) | refused by `verifyPart2` itself, 52 of 52 flips, and short, long and other-public-values states |
| part 2 after the lock | refused (`Expired`); in the lock's last block it lands |
| a double spend during the lock (another proof of the same notes; the unbalanced proof) | refused (`NullifierLocked`) through the last block; `NullifierSpent` after part 2 |
| a stale entry using a later lock | refused (`NoPending`); clearing it keeps the later lock |
| reorg drops part 1 | part 2 finds no entry and reverts; part 1 re-included later, then part 2, lands (part 2 shares the sender's nonces, so it never lands without part 1) |
| the unbalanced proof | refused in part 1 |
| `transact`'s cheap checks in part 1 (window, root, nullifiers, canonical, asset named) and part 2 (gas drop, ciphertexts) | refused with `transact`'s errors |
| relayer: mismatched parts, a state filled by the wallet, a part over 120,000 B, either half's proof refused, a spent nullifier, a fee for one part only | refused before part 1 is sent (`split_mismatch`, `too_large`, `simulation_failed`, `nullifier_spent`, `underpaid_fee`; 2 worker tests, 31 of 31 `poolrelay` tests pass) |

**Lock griefing, bounded.** Only the executor the proof names can send part 1 (a third party
cannot lock anything). That relayer can lock a note for at most 30 blocks (60 s on Base) per proof
the owner hands it, since a cleared key stays used; it pays part 1 each time, about 8.69 M gas and
80 kB, **$0.174** in USD, with no fee (the fee is paid only by part 2). The victim loses at
most 60 s per proof given to that relayer and can re-prove for another relayer (a tab proof takes
0.4–2.0 s here). Holding one note locked for an hour would cost a griefing relayer about $10.44, and
it needs the owner to keep handing it proofs. A relayer that loses part 2 (a crash between the
parts) leaves the same 60-second lock; the relayer checks both halves before sending part 1, so an
honest relayer never locks a note it cannot spend.

**Fee front-running.** No new exposure: part 2 must come from part 1's sender, the executor the
proof binds; Base has no public mempool.

## End to end [measured]

`POOL_PARAMS=p2 web/app/run-pool.sh` (forge 1.4.4, anvil 31337, headless Firefox, the worker's
real `pool-relayer`): **deploy PASS** (`PrivatePoolV2Split` on `PoolStarkVerifierP2`, no
Groth16 pool); **page 51 of 51** (deposit, transfer and withdrawal of all four assets, plus one
split-size check per asset); relayer sent 15 (4 deposits, 11 split spends), refused 0; leak check
PASS for each part (a transfer's part names only test zZEC, a withdrawal its own asset and test
zZEC); nothing stored in the browser; Firefox peak 448 MiB; whole page run 28 s (22 s in one
transaction). The default `web/app/run-pool.sh` (no switch), after the change: **gate pass**,
deploy PASS (`PrivatePoolV2` on `PoolStarkVerifier`), page 47 of 47, relayer sent 15 and refused 0,
leak check PASS; a transfer 7,380,250 gas with 71,268 B of calldata, as before.

## What an 84532 deploy needs

1. `script/DeployPoolStarkVerifierP2.s.sol` (as on 2026-12-06), then `DeployPoolV2` with
   `POOLV2_VERIFIER=<it>` and `POOLV2_SPLIT=1` (the founder's broadcast).
2. The relayer built from this branch (`pool-relayer` with the split path; no new dependency),
   `POOLRELAY_POOLS` naming the split pool. The proxy's body cap for `/poolrelay/` at 512 KiB (two
   calldatas as hex are about 300 KB).
3. The web app built with `POOL_PARAMS=p2` and its config's pool entry `"split": true`, `"params":
   "p2"`, the relay gas bounds 15.20 / 15.25 M.
4. On Base Sepolia, the measured part sizes (≤ 82,520 B signed) are under the 131,072-byte limit
   the probe found; a live send of both parts is the gate's next check.

Open: the split verification's extra 0.5 M gas (part 2's table and α-power rebuild, the index
redraw, the shared nodes) has not been optimised; it is not needed for the size limit.

## The 84532 wiring

Stage: **private testnet** (Base Sepolia). Scripted, tested, **not yet run on 84532**.

**The deploy step.** `infra/evm-private/basetest.sh` has a `poolp2` step (also
`deploy-84532.sh ... poolp2`, named explicitly only, after pool-v2). It deploys **beside** pool-v2:
`PrivatePoolV2` `0xdef6418b…` and `PoolStarkVerifier` `0x4fa16a4a…` are not touched. It is built
from `contracts-84532-poolp2.pin` (commit 308f9baa: main 607e4245 plus one script change) and,
like the other steps, needs a fork dry run from the deployer's current nonce before its deploy.

1. `DeployPoolStarkVerifierP2` with `P2_LOG_PROOF=false`. The script's logged proof (143,172 B of
   calldata) is over the 131,072-byte transaction limit, so the step does not send it. The honest
   proof and the three mutations are still checked, by simulation.
2. `DeployPoolV2` with `POOLV2_VERIFIER` set to step 1's address (taken from its receipt),
   `POOLV2_SPLIT=1` and no new `DepositRelay`. The step reuses pool-v2's relay, which serves any
   pool because the owner's signed `Deposit` names the pool. Tokens, caps and minimum deposits are
   pool-v2's: the core tokens, the deposit caps 100 zZEC / 1,000,000 pUSD / 10 pBTC / 600 pETH,
   the total caps 2,100 / 20,000,000 / 100 / 5,000, and minimum deposits of a millionth of each
   deposit cap (DeployPoolV2's default). The step refuses any value that differs from pool-v2's
   entry in `addresses-84532.json`.
3. Checks: no transaction may carry over 120,000 B of calldata (the fork has no size limit, so the
   dry run would not catch it otherwise). The step reads back the pool's `verifier()`, `hasher()`,
   `LOCK_BLOCKS` (30), its four tokens and the verifier's `NUM_QUERIES` (46). It records
   `addresses-84532.json` `poolp2`, and `check` re-reads its code hashes and the pool's verifier.

The step's two scripts measured on a local anvil with chain id 84532 (forge 1.4.4, the pinned
sources) [measured]:

| transaction | gas | calldata |
|---|---:|---:|
| CREATE `PoolStarkVerifierP2` (+ its data contract) | 7,594,173 | 39,692 B |
| CREATE `Poseidon2BB24Hasher` | 762,175 | 3,311 B |
| CREATE `PrivatePoolV2Split` | 2,448,205 | 13,549 B |
| **total, 3 transactions** | **10,804,553** | 56,552 B |

That is about 0.000065 test ETH plus L1 data fees at the gas price the badge deploy paid on
2026-12-07 [estimate]. The fork dry run prints the exact figure.

**After the deploy: the follow-up wiring.** Every address comes from `addresses-84532.json`
(`poolp2`), never typed.

- **Relayer** (`pool-relayer`, a worker built from main at or after 607e4245):
  `POOLRELAY_POOLS=<PrivatePoolV2Split>,<PrivatePoolV2>`. The relayer handles both: a request
  with `data2` goes to the split path, one without goes to `transact`. Keep the old pool on the
  list while its notes withdraw. `POOLRELAY_DEPOSIT_RELAY` stays pool-v2's `DepositRelay`, and
  `POOLRELAY_PRICES` and `POOLRELAY_FEE_ASSET` are unchanged (same tokens). The web box's Caddy
  `/poolrelay/` cap is already `max_size 512KB`.
- **App config** (the page's `pool` entry): `address` the split pool; `verifier` the
  `PoolStarkVerifierP2`; `depositRelay` pool-v2's; `fromBlock` the split pool's receipt block;
  `"split": true`; `"params": "p2"`; the relay gas bounds
  `"gas": {"deposit": 1050000, "transfer": 15200000, "withdrawal": 15250000}`. The `"assets"`,
  prices and `feeAsset` stay as they are.
- **Web build:** the pool module from `POOL_PARAMS=p2 crates/p00r-pool-wasm/build.sh`, then
  `web/app/build.py --pool` with it (build.py pins its SHA-256).
- **The `poolp2` branch (code):** `render.py deployment` now writes `poolp2-84532.json` (the
  split pool, pool-v2's relay, `"split": true`, `"params": "p2"`, its receipt block, and pool-v2
  in `previousPools`) as `POOL_DEPLOYMENT`, with `POOL_PARAMS=p2`, and
  `POOLRELAY_POOLS=<PrivatePoolV2Split>,<PrivatePoolV2>`; `pool-v2-84532.json` stays beside it.
  `infra/rehearsal/run.sh` builds the pool module with the deployment's parameters (it records
  them in `state/pool-pkg/params` and refuses a mismatch), and its pool config carries `split`,
  `params` and the split pool's gas bounds. `render.py web-config` derives box C's two app
  configs from its live `config.json`, and `infra/private-testnet/deploy-web-p2.sh` builds and
  lays out both pages.

**Old and new pool in one app: no, the app must switch.** The page has one `pool` entry
(`cfg.pool`), and a build carries one pool module compiled for one parameter set. The P2 build
cannot prove spends of old notes, and the old build cannot prove for the split pool. Switching
moves new deposits to the split pool. Notes in `PrivatePoolV2` stay spendable only through the old
build. Either keep the old build served at another path for withdrawals, with the relayer keeping
both pools in `POOLRELAY_POOLS`, or teach the page to load two pinned modules and choose by pool
(not built). The first is built: the old build is served at `/app/v1/app/` (under Caddy's
existing `/app/*` route, so no Caddy change), its config marks the pool `"withdrawOnly": true`,
and the page then hides deposit, send and swap and says "previous p00l (withdraw only)". A
withdrawal of an asset other than test zZEC still needs a test zZEC note in pool-v2 for the
relayer's fee.
