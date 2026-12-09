# PQ9: a hash-based STARK verifier in Solidity, measured on a local anvil

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

> **Record as of 2026-12-04. Not updated since.** Later decisions may have changed what it says;
> [`DECISIONS.md`](../DECISIONS.md) has what holds now.

> **Stage: local testing.** Built on the branch `worktree-agent-a5b11e6ec49aba095` off main
> 8e6791b0. Everything ran on this PC (12 threads, shared with other sessions; 1-minute load 4–12
> during the runs): cargo, forge, and anvils we started on 127.0.0.1 with `--prune-history 4000`.
> **Nothing was broadcast to any real network.** The deploy to Base Sepolia (84532) is the
> founder's, one command (§6). Unaudited. Tags: **M** measured by us, **S** sourced, **D** derived
> by us from stated formulas, **U** assumption. Every economic result is **in ETH and USD only**.
> **Scenarios, not forecasts.**

Roadmap: [`ROADMAP-post-quantum-v0.1.md`](../archive/ROADMAP-post-quantum-v0.1.md) §PQ9 and §PQ13, v0.2 §1–3.2;
research: [`RESEARCH-post-quantum-v0.1.md`](../RESEARCH-post-quantum-v0.1.md) §2. Gate PQ-G9 in
[`STAGE-GATES-v0.1.md`](../STAGE-GATES-v0.1.md) §7.

## 0. Headline

| question | answer (local testing) |
|---|---|
| **Does it verify a real proof?** | Yes: a Plonky3 uni-STARK made by `crates/p00r-stark` verifies in `FibStarkVerifier` (forge, and receipts on a local anvil for 8 proof shapes) [M]. |
| **The three mutations** | refused, each with its named error: a query opening → `QueryOpeningMismatch(0, 0)`; a FRI fold → `FriFoldMismatch(0, 3)`; a public input → `OodEvaluationMismatch()` [M, §4]. |
| **Parameters** | BabyBear, degree-4 extension; Keccak-256 Merkle trees and transcript; FRI arity 2, blowup 16, 21 queries, 16 grinding bits: **100 conjectured bits**; provable estimates 53 bits (Johnson) and 35 (unique decoding) [D, §2]. |
| **Proof size** | **80,333 B** at 2^10 rows, **157,133 B** at 2^16, **221,773 B** at 2^20 [M]; PQ3's phone-bench proofs were 1.46–1.56 MB (Poseidon2 Merkle trees, 100 queries at blowup 2, a 2,633-column AIR). |
| **Gas per verify** | execution **1.28 M** (2^10) to **2.47 M** (2^20) [M]; the whole transaction **2.6–6.2 M** under the 16/4 calldata rule and **3.2–8.9 M** under EIP-7623's floor, which binds for every shape we measured [M + D, §3]. |
| **The 3–10 M bracket** | **holds, corrected to 2.6–8.9 M** for 2^10–2^20 rows; **calldata 0.08–0.22 MB**, not 0.1–0.2 MB. Calldata is 41–57% of the gas under the 16/4 rule, and the whole bill under EIP-7623's floor: a proof costs what its bytes cost. |
| **L1 or Base** | per dispute, at the 2026-12-03 prices: **Base $0.12–$0.32**, Arbitrum $0.47–$1.30, **Ethereum L1 $35–$97** at 6.76 gwei ($6.2–$17 at 1.188) [D, §5]. Proposed: option (a), the raw STARK, on every chain, L1 included; (b) stays the fallback if L1 calldata is repriced (EIP-7976). |
| **Deploy** | one founder command, rehearsed against a plain anvil on chain id 84532 (§6). Nothing broadcast here. |

## 1. What was built

| part | where | what |
|---|---|---|
| prover | `crates/p00r-stark` | Plonky3 0.4.3-succinct uni-STARK (the crates the PQ3 probe already locks) with our Keccak-256 Merkle hasher (big-endian words), our Keccak-256 duplex transcript and `ObservingPcs` (below); a Fibonacci-lanes AIR; the calldata serializer; a CLI `p00r-stark prove OUT --lanes L --log-n N`. 7 Rust tests. |
| verifier | `contracts/src/stark/` | `BabyBear4.sol` (base and degree-4 extension arithmetic), `StarkVerifier.sol` (abstract: transcript, out-of-domain check, PCS reduction, FRI query phase, Merkle paths; one AIR per child contract), `FibStarkVerifier.sol` (the AIR). Hashes and field arithmetic only. |
| tests | `contracts/test/stark/FibStarkVerifier.t.sol` | the committed fixture `contracts/test/fixtures/stark/fib-n10/` (80,333 B) accepted; the three mutations refused with their named errors; 11 more refusals (§4). |
| measurement | `scripts/pq9/params.py`, `scripts/pq9/measure.py` | sizes and security bits per option (D); prove, deploy and `verifyAndLog` on a local anvil per proof shape, one receipt each (M). Data: [`an internal record`](../data/pq9-stark-gas-2026-12-04.json). |
| deploy | `contracts/script/DeployStarkVerifier.s.sol`, `scripts/pq9/dry-run.sh` | deploy, one `verifyAndLog`, the three mutations simulated; refuses any chain but 84532 and 31337. Dry-run against a plain anvil on chain id 84532 (§6). |

**Two transcript fixes over `p3-uni-stark` / `p3-fri` 0.4.3.** (1) In `TwoAdicFriPcs::open` and
`verify` the batching challenge is sampled **before** the claimed evaluations `p_i(z)` are observed.
A prover who knows that challenge first can claim false evaluations that keep the batched quotient
low-degree (one linear condition per opening point) and then satisfy the out-of-domain check with a
false trace. `ObservingPcs` observes every claimed value first and then calls the pinned PCS
unchanged; later Plonky3 releases do the same. (2) `p3-uni-stark` 0.4.3 observes neither the public
values nor the trace height; we observe a header first: AIR id, log blowup, queries, grinding bits,
log trace height, the number of public values and the values. A changed public value therefore moves
every challenge, which is why mutation 3 fails at the out-of-domain check.

## 2. The parameters, with the alternatives

**Chosen** (`p00r_stark::PARAMS`, the deploy script's constants):

| | value | why |
|---|---|---|
| field | BabyBear, p = 2^31 − 2^27 + 1; challenges in F_p[x]/(x^4 − 11) (~2^124) | the PQ3 probe's and SP1's field; 31-bit words: four products fit a 256-bit word with no reduction |
| Merkle and transcript hash | Keccak-256 | 30 + 6/word gas on the EVM; a Poseidon2 permutation in Solidity costs thousands of gas [U: no in-repo measurement; `Poseidon2T3Code.sol` is BN254-only] |
| FRI | arity 2, blowup **16** (log 4), **21** queries, **16** grinding bits, final polynomial constant | Plonky3 0.4.3 supports arity 2 and a constant final polynomial only |
| security, conjectured | **100 bits** = 21 × 4 + 16 (ethSTARK conjecture) | the level SP1 and the PQ3 probe's settings run at |
| security, provable | **53 bits** (Johnson-bound estimate), **35 bits** (unique decoding) [D, §2.2] | below the conjectured level; see §2.2 |
| proof size (calldata) | **80,333 B** at 2^10 rows, **157,133 B** at 2^16, **221,773 B** at 2^20 (one lane) [M] | Plonky3's own bincode encoding of the same proofs: 83,420 / 161,228 / 226,540 B |

### 2.1 Alternatives at 100 conjectured bits (calldata is the cost that matters)

From `python3 -I scripts/pq9/params.py` [D; the formula matches every measured proof byte for
byte]. Calldata gas: 16 per nonzero byte (4 per zero; 0.4% of the bytes are zero); EIP-7623's floor
is 40 per nonzero byte when calldata outweighs execution.

| trace rows | blowup | queries (16 grinding bits) | calldata B | calldata gas 16/4 | EIP-7623 floor | prover LDE |
|---:|---:|---:|---:|---:|---:|---:|
| 2^10 | 4 | 42 | 127,877 | 2.04 M | 5.10 M | 4× |
| 2^10 | 8 | 28 | 96,181 | 1.53 M | 3.84 M | 8× |
| 2^10 | **16** | **21** | **80,333** | **1.28 M** | **3.20 M** | 16× |
| 2^10 | 64 | 14 | 64,485 | 1.03 M | 2.57 M | 64× |
| 2^16 | 8 | 28 | 193,141 | 3.08 M | 7.70 M | 8× |
| 2^16 | **16** | **21** | **157,133** | **2.51 M** | **6.27 M** | 16× |
| 2^16 | 64 | 14 | 121,125 | 1.93 M | 4.83 M | 64× |
| 2^20 | **16** | **21** | **221,773** | **3.54 M** | **8.84 M** | 16× |
| 2^20 | 64 | 14 | 167,845 | 2.68 M | 6.69 M | 64× |

Blowup 16 is the knee: from 8 to 16 saves 16–20% of calldata at twice the prover's LDE; from 16 to
64 saves another 23% at four times the LDE, and the dispute's recursion prover is already the
memory-hungry step (25 GiB+, research §8). 20 grinding bits instead of 16 would save one query (4–5%)
for 16× the grinding (about 1 s more per proof on this PC [U]).

**Not built, the biggest lever left:** batched Merkle openings (siblings shared between queries
sent once, FRI pairs hit by two queries sent once). Monte Carlo over uniform query indices
(`pruned_len` in params.py) [D]: 80,333 → 39,728 B at 2^10 (−51%), 157,133 → 95,439 B at 2^16
(−39%), 221,773 → 146,020 B at 2^20 (−34%). It needs a v2 calldata format and a sorted-queue Merkle
check in the verifier, no change to the prover.

### 2.2 Security: conjectured against provable

| reading | formula | 2^10 rows | 2^16 | 2^20 |
|---|---|---:|---:|---:|
| conjectured (ethSTARK conjecture) | 21 × log2(16) + 16 | 100 | 100 | 100 |
| provable, Johnson-bound regime (BCIKS20 as summarised by Haböck 2022), m = 3 | ε = commit-phase + (√ρ (1 + 1/2m))^21 · 2^-16 | 53.3 | 53.3 | 53.1 |
| provable, unique decoding (BCIKS20 Thm 1.2) | ε = (L − 1 + n)·|D|/|F| + ((1 + ρ)/2)^21 · 2^-16 | 35.2 | 35.2 | 35.2 |

The query phase limits the provable numbers at 21 queries; the field limits them at more queries.
**100 provable bits are out of reach with the degree-4 extension** at any query count once the trace
reaches 2^16 rows: the commit-phase term caps the Johnson reading at 64 bits (2^16) and 56 (2^20),
and the unique-decoding reading at 99 and 95. With the **degree-5 extension** (x^5 − 2, ~2^155, in
`p3-baby-bear` 0.4.3) and 20 grinding bits, unique decoding reaches 100 bits with 88 queries:
**334,933 B at 2^10 and 656,149 B at 2^16**, 4.2× today's calldata, about **26 M gas** of EIP-7623
floor at 2^16: above the 16,777,216 gas cap per transaction of EIP-7825 [S: eips.ethereum.org], so the
proof would be split over two or three transactions (the cap is our reading of EIP-7825, in
Ethereum's Fusaka upgrade; not re-read today, and Base's adoption of it not checked). These are estimates from the stated bounds, to
be re-checked by a cryptographer before any real value; they are not proofs.

**Reading for the proof of concept:** 100 conjectured bits is the level the STARK systems we build on
run at, and on 84532 every coin is a test coin. Before real value (option B) the choice is between
(i) accepting the conjecture, written down as such, and (ii) the degree-5 extension with ~88 queries
and a split verifier. It is a founder decision with a cryptographer's note; §7 lists it.

## 3. Gas and calldata per verification [M]

`python3 -I scripts/pq9/measure.py an internal record --shapes
1x10,1x13,1x16,1x18,1x20,16x10,16x16,64x13 --hardfork cancun` [M]: for each shape (lanes × log2
rows) a fresh `FibStarkVerifier` on our own anvil (127.0.0.1, `--prune-history 4000`), then one
`verify` and one `verifyAndLog` transaction, receipts read. Under `cancun` a receipt is 21,000 +
calldata (16 per nonzero byte, 4 per zero) + execution, so execution is read off it; the EIP-7623
column is the larger of that receipt and the floor (21,000 + 10 per token, 4 tokens per nonzero
byte), which is what a Prague-rules chain charges [D]. Deploy: **1,940,017 gas**, init code 9,801 B, runtime **8,747 B**
(36% of the 24 KiB limit) [M, forge gas report].

| shape (lanes × rows) | trace width | proof B | prove, this PC | execution `verify` | execution `verifyAndLog` | tx gas, 16/4 rule | tx gas, EIP-7623 | calldata share, 16/4 rule |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 × 2^10 (the fixture) | 2 | 80,333 | 0.18 s | 1,282,516 | 1,328,902 | 2,632,834 | **3,228,330** | 49% |
| 1 × 2^13 | 2 | 115,709 | 1.4 s | 1,605,425 | 1,679,015 | 3,547,411 | **4,639,490** | 52% |
| 1 × 2^16 | 2 | 157,133 | 6.1 s | 1,955,280 | 2,066,844 | 4,595,736 | **6,290,730** | 55% |
| 1 × 2^18 | 2 | 188,109 | 25.0 s | 2,205,517 | 2,349,759 | 5,373,055 | **7,526,740** | 56% |
| 1 × 2^20 | 2 | 221,773 | 76.5 s (133 s, 4.85 GB peak, alone at load 11) | 2,469,544 | 2,653,463 | 6,213,775 | **8,869,280** | 57% |
| 16 × 2^10 | 32 | 83,813 | 0.09 s | 1,582,847 | 1,633,259 | 2,992,603 | **3,366,860** | 45% |
| 16 × 2^16 | 32 | 160,613 | 5.7 s | 2,254,481 | 2,372,521 | 4,956,513 | **6,428,480** | 52% |
| 64 × 2^13 | 128 | 130,325 | 1.3 s | 2,862,592 | 2,959,076 | 5,059,908 | **5,220,580** | 41% |

(Calldata share: calldata gas at 16/4 over the 16/4 receipt of `verifyAndLog`. Under EIP-7623 the
floor binds in every row, so execution is paid inside it.) `verifyAndLog` adds 46–184 k for hashing the proof into the event.

**Reading.**
- **Execution grows with the trace's log-height, not its size:** +119 k gas per doubling of the rows
  (1.28 M at 2^10 to 2.47 M at 2^20), from 21 queries × (two more Merkle levels per input round and
  one more FRI layer). Width costs 10 k gas per extra column (2 → 128 columns at 2^13: +1.26 M).
- **The calldata floor binds in every shape.** Under EIP-7623 the transaction pays 40 gas per
  nonzero byte whenever execution is below 24 gas per byte; ours is 11–22 (`verify`'s execution over its transaction bytes). Cutting execution
  further buys nothing on a Prague-rules chain; cutting bytes does (§2.1's batched openings:
  −34% to −51%).
- **The research bracket (3–10 M, 0.1–0.2 MB) holds for this verifier: 2.6–8.9 M gas and
  0.08–0.22 MB** for traces of 2^10–2^20 rows. Under EIP-7976's proposed floor (64 per nonzero
  byte) the 2^20 proof would be about 14.2 M gas [D], still under EIP-7825's per-transaction cap of
  16,777,216; a 100-provable-bit proof (§2.2) would not be, and would be split.
- In-test gas (forge) agrees: `verify` 1,282,516 gas of execution for the fixture, as the anvil
  receipt.

## 4. The three mutations, and the other refusals [M]

`forge test --match-path 'test/stark/*'`: **15 passed, 0 failed** [M].

| mutation (gate PQ-G9) | what the test changes | error |
|---|---|---|
| **1. a query opening** | query 0's first trace value, +1 mod p | `QueryOpeningMismatch(0, 0)` (the trace round's Merkle path no longer reaches the trace root) |
| 1b. a Merkle sibling | one byte of query 0's quotient path, level 5 | `QueryOpeningMismatch(0, 1)` |
| **2. a FRI fold** | query 0's sibling value in folding layer 3 (coefficient 3), +1 mod p | `FriFoldMismatch(0, 3)` (layer 3's pair no longer reaches its commitment) |
| **3. a public input** | x (lane 0's last value), +1 mod p; also each of a, b, x by +7 | `OodEvaluationMismatch()` (the header moves every challenge; the claimed values no longer satisfy the constraints at the new zeta) |
| a claimed evaluation at zeta | coefficient 3 of the first trace value at zeta | `OodEvaluationMismatch()` |
| the grinding witness | +1 | `InvalidPowWitness()` |
| the FRI final value | +1 | reverts (the query indices move; the first opening fails) |
| one extra byte; a verifier with 20 queries | | `InvalidProofShape()` |
| two public values; a public value ≥ p | | `PublicValuesLength()`; `NonCanonical()` |

The Rust tests refuse a changed public value, another AIR id, other parameters, and a proof made
for a false x (7 tests, `cargo test` in `crates/p00r-stark`).

## 5. L1 or Base

`python3 -I scripts/pq9/costs.py an internal record` [D]. **Prices are an
assumption, not fetched today:** the snapshot of the research (`tools/econ/gasnow.py fetch`,
2026-12-03T16:20Z): ETH $1,615.48; Ethereum 6.76 gwei (single source) and the models' launch level
1.188 gwei; Base 0.00648 gwei of L2 gas plus 0.642 gwei per byte of L1 data fee; Arbitrum One
0.0201 gwei plus 2.82 gwei per byte. Proof bytes are taken as incompressible. Gas is the EIP-7623
total (the higher reading); USD only.

| trace | Ethereum L1, 6.76 gwei | L1, 1.188 gwei | Base | of which L1 data fee | Arbitrum One | Base Sepolia |
|---|---:|---:|---:|---:|---:|---:|
| 2^10 rows | $35.26 | $6.20 | $0.117 | 71% | $0.47 | $0 (test ETH) |
| 2^13 | $50.67 | $8.90 | $0.169 | 71% | $0.68 | $0 |
| 2^16 | $68.70 | $12.07 | $0.229 | 71% | $0.92 | $0 |
| 2^20 | $96.86 | $17.02 | $0.323 | 71% | $1.30 | $0 |

Against the research's estimates (L1 $50–$144, Base $0.15–$0.35, Arbitrum $0.61–$1.34): lower,
because the measured bytes and gas sit at the low half of the bracket. Against today's planned
Groth16 wrap (280 k gas: $3.10 on L1, $0.003 on Base): 11–31× on L1, 40–110× on Base, per dispute.

**The L1 choice (gate PQ-G9), proposed:** option **(a), the raw STARK verified on chain, on L1 as on
Base and Arbitrum.** At $35–$97 per dispute on L1 today it costs about what the research estimated
for (b) ($28–$80), resolves in one transaction instead of about 40 moves and up to 7 days, needs no
second code path (the same verifier on every chain), and disputes are rare: 0 challenges in 72
offers in the 6-hour rehearsal [M, B2a]; at 2 disputes a month on L1, $70–$194 a month at 6.76 gwei,
$12–$34 at 1.188 [D]. Batched openings (§2.1) would bring L1 to about $20–$64 [D]. **(b) stays the
fallback** if L1 calldata is repriced (EIP-7976 would add 60% to the bytes' gas) or if a proof grows
past one transaction's gas cap. Wiring into disputes stays at the public testnet, with the SP1
guests; this record changes no contract the proof of concept deploys.

## 6. The founder's deploy (84532) and what to check

A side deploy: one new contract, `FibStarkVerifier` (1 lane, blowup 16, 21 queries, 16 grinding
bits, traces up to 2^20 rows), no link to any proof-of-concept contract, no owner, no upgrade, no
funds held. Two transactions: the deploy and one `verifyAndLog` with the committed fixture.

**Before.** Main includes this branch; `contracts/lib` submodules present (`forge build` passes);
the deployer account funded with Base Sepolia test ETH. At 0.00648 gwei of L2 gas the two
transactions are about 5.2 M gas and 80.6 kB of L1 data: well under 0.0001 test ETH [D]; any
faucet amount covers it. The account is the one DECISIONS 2026-11-30 names for 84532 deploys
(`p00rtal-deployer` by default); forge asks for its keystore password, the script never reads it.

**Dry run first (local, no network):** `scripts/pq9/dry-run.sh` from the repository root. It starts
a plain anvil on 127.0.0.1 with `--chain-id 84532` (no fork), runs the same script with the same
flags but anvil's unlocked dev account, and prints each transaction's gas and bytes.
Run on 2026-12-04 (anvil, `--hardfork prague`, chain id 84532) [M]:

| transaction | status | gas used | input bytes (zero) |
|---|---|---:|---:|
| deploy `FibStarkVerifier` | 0x1 | 1,940,017 | 9,801 (1,926) |
| `verifyAndLog(proof, [0, 1, 95215208])` | 0x1 | **3,228,330** | 80,580 (529) |

The `verifyAndLog` receipt equals the EIP-7623 floor to the unit: on a Prague-rules chain the
proof's bytes set the price, not its execution. The script's simulation refused the three mutations
with their named errors, and `scripts/pq9/mutations.py` against the dry-run contract printed
`true`, `QueryOpeningMismatch(0,0)`, `FriFoldMismatch(0,3)`, `OodEvaluationMismatch()` [M].
A first run without `--slow` hung: forge sent the `verifyAndLog` before the deploy was mined and
anvil kept it queued; both the dry run and the command below pass `--slow`. It was not a gas
limit: 3.85 M of transaction gas limit against a 30 M block.

**The command (the only broadcast to a real network; from `contracts/`):**

```
forge script script/DeployStarkVerifier.s.sol:DeployStarkVerifier \
  --rpc-url https://sepolia.base.org --chain-id 84532 \
  --account <ACCOUNT> --sender <ADDRESS> --broadcast --slow -v
```

`<ACCOUNT>` is the founder's Foundry keystore account name (`p00rtal-deployer` by default),
`<ADDRESS>` its address. The script refuses any chain id but 84532 and 31337, deploys, sends
`verifyAndLog`, simulates the three mutations and stops if any is not refused with its error, then
writes `contracts/deployments/pq9-stark-verifier-84532.json` (address, proof hash, parameters).

**After: what to check (each read-only, against the public RPC):**

1. `contracts/broadcast/DeployStarkVerifier.s.sol/84532/run-latest.json`: two transactions, both
   `status 0x1`. Record each `gasUsed` and the second's input length (80,580 bytes) in the gate's
   evidence. Expected: the deploy about 1.94 M gas, `verifyAndLog` about 3.23 M (2.63 M if Base
   does not apply EIP-7623's floor; either is in the corrected bracket).
2. `cast code <VERIFIER> --rpc-url https://sepolia.base.org | wc -c`: about 17,500 hex characters
   (8,747 bytes of runtime code, as on the dry run). `cast call <VERIFIER> "NUM_QUERIES()(uint256)"` → 21, `LOG_BLOWUP()` → 4,
   `POW_BITS()` → 16.
3. The event: `cast logs --address <VERIFIER> --rpc-url https://sepolia.base.org` shows one
   `ProofVerified` with `degreeBits` 10.
4. The three mutations against the live contract, with `cast call` (no transaction, no gas):
   from the repository root, `python3 -I scripts/pq9/mutations.py <VERIFIER>
   https://sepolia.base.org` prints the real proof's result (`true`) and the revert of each
   mutation: `QueryOpeningMismatch(0,0)`, `FriFoldMismatch(0,3)`, `OodEvaluationMismatch()`.
5. Paste the address, both transaction hashes, the gas lines and the mutations' output into
   PQ-G9's evidence in `an internal record`, and flip it if all hold.

Nothing else on 84532 changes: the proof of concept's contracts (P-07) are deployed by their own
script and do not reference this verifier.

## 7. What PQ13 reuses, and what it still needs

**Reused as is.** The field (`BabyBear4.sol`, `p3-baby-bear`), the hash and transcript
(`hash.rs`, `challenger.rs`, the `_t*` functions), `ObservingPcs`, the calldata layout, and
`StarkVerifier`'s whole path: header, out-of-domain check with any quotient degree up to 8 chunks
(`LOG_QUOTIENT_DEGREE` ≤ 3), the PCS reduction, FRI, Merkle paths. A new AIR is a Rust `Air` impl
plus one Solidity contract that implements `_evalConstraints` in the same constraint order, as
`FibStarkVerifier` does. A Poseidon2 transfer AIR has degree-7 constraints, so 8 quotient chunks:
supported, at +16 × 8 B per query and 32 more opened values.

**Not covered here, PQ13's own work.** (1) Zero knowledge: `p3-uni-stark` 0.4.3 has no hiding
(no blinding of the trace or the quotient), and the pool's proofs must hide their witness; a
hiding PCS or blinding columns are needed before the pool uses it. (2) Several tables, lookups or
preprocessed columns: uni-stark is one trace. (3) The pool's own security level (§2.2) and the
v2 calldata format (§2.1) if transfers are verified on chain per proof. (4) A phone-side verifier
in WASM: the Rust verifier is `p00r_stark::verify`; its size and time on the phone-class profile
were not measured here (the PQ3 probe's are, for Poseidon2 Merkle trees).

**Open for the founder (proposed, none decided here):**

1. Security reading before real value (§2.2): the conjecture as written, or the degree-5
   extension with ~88 queries and a verifier split across transactions.
2. Build the batched-opening v2 format (−34% to −51% calldata) before the dispute path is wired
   at the public testnet.
3. The challenger bond's gas constant (800,000 today, a v0.12 parameter): **9,000,000** covers a
   2^20-row proof under EIP-7623 (8.87 M measured). The bond max(0.02 ETH, 9 M × basefee) is then
   0.061 ETH on L1 at 6.76 gwei; at 1.188 gwei and on Base the 0.02 ETH floor covers it [D].

## Sources

- FRI: E. Ben-Sasson, I. Bentov, Y. Horesh, M. Riabzev, "Fast Reed-Solomon Interactive Oracle Proofs
  of Proximity", ICALP 2018.
- DEEP: E. Ben-Sasson, L. Goldberg, S. Kopparty, S. Saraf, "DEEP-FRI: Sampling Outside the Box
  Improves Soundness", ITCS 2020.
- ethSTARK documentation v1.2, StarkWare, IACR ePrint 2021/582 (the conjecture, §5.10.1).
- E. Ben-Sasson, D. Carmon, Y. Ishai, S. Kopparty, S. Saraf, "Proximity Gaps for Reed-Solomon
  Codes", FOCS 2020 (BCIKS20).
- U. Haböck, "A summary on the FRI low degree test", IACR ePrint 2022/1216.
- Plonky3 0.4.3-succinct source (`p3-uni-stark`, `p3-fri`, `p3-merkle-tree`, `p3-commit`), read in
  the local cargo registry; the verifier follows its verification algorithm, written anew.
- EIP-7623 (calldata floor), EIP-7976 (proposed higher floor), EIP-7825 (transaction gas cap),
  eips.ethereum.org, as cited in the research §2.2.
- Prices: research §0 (`tools/econ/gasnow.py fetch`, 2026-12-03T16:20Z).
