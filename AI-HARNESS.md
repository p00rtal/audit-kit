# Guidance for AI audit agents

For automated reviewers (an LLM agent, a fuzzing harness, a symbolic-execution run) working on this
kit. Read [AUDIT-SCOPE.md](AUDIT-SCOPE.md) first: its §4 lists the invariants to break, and §6 the
known issues, which are not new findings. Everything here is **unaudited and test-network-only**.

## Hard rules

- **No mainnet.** Never deploy, broadcast or send a transaction to any mainnet, and never use a key
  that holds value. Local anvil (chain 31337) or in-process `forge test` / `forge script` only; the
  deploy scripts refuse every chain but 31337 and 84532, and nothing here needs 84532.
- **Memory.** Compiling `PoolStarkVerifierP2.sol` (profiles `p2`, `p2split`, `default`) takes one
  solc process of about **8.5–9.5 GB** for 10–25 minutes. Run it only on a machine with **≥ 12 GB**
  of RAM, **one compile at a time**, never two harness workers compiling in parallel. On smaller
  machines use `FOUNDRY_PROFILE=light` and the Rust tests only. Cargo: `-j2` on shared machines.
- **Do not edit the generated contract** (`PoolStarkVerifierP2.sol`) to test a hypothesis about the
  AIR: change `crates/p00r-pool-stark/src/air.rs` or `src/evalgen.rs` and regenerate (`poolgen sol`
  with `--features params-p2`), or you test a verifier nobody ships. Mutate **inputs**, not the code
  under test, unless you are writing a mutation-testing report and say so.
- **Report a finding with a reproducer**: the exact bytes (or a test that builds them), the
  function called, the expected and the observed verdict, and which invariant (AUDIT-SCOPE §4)
  it breaks. A disagreement between Solidity and Rust is a finding even if neither side is
  obviously wrong.
- Do not overwrite the committed fixtures unless you are regenerating them on purpose
  (`verdiff gen` overwrites `differential-p2/`).

## File map

In scope (lines):

| File | Lines | What |
|---|---:|---|
| `contracts/src/stark/StarkVerifier5.sol` | 1,172 | the protocol: transcript, header and length checks, out-of-domain check, grinding, index draw, multi-proof Merkle checks, FRI folding, the split (`verifyPart1`, `verifyPart2`, `_packState`); much of it inline assembly |
| `contracts/src/stark/BabyBear5.sol` | 211 | BabyBear and F_p[x]/(x^5 − 2), packed in one word (`c0 << 128 \| … \| c4`) |
| `contracts/src/stark/PoolStarkVerifierP2.sol` | 204 | generated: parameters, `verifyTransact`, `_evalConstraints` (a Yul interpreter over a 21,121-byte record blob, `DATA0`, one line of about 42 KB) |
| `contracts/src/private/v2/PrivatePoolV2Split.sol` | 274 | the split p00l: `transactPart1`, `transactPart2`, `clearExpired`, `part1State`, `checkPart2`, `extHashHead` |
| `contracts/src/private/v2/PrivatePoolV2.sol` | 516 | the p00l: `IPoolStarkVerifier`, `publicValues`, `extHash`, `_canonical`, `_outflows`, tree and accounting |
| `contracts/script/DeployPoolStarkVerifierP2.s.sol` | 87 | deploy + one honest proof + three mutations refused |
| `crates/p00r-stark/src/calldata.rs` | 966 | calldata format v2: encoder, strict reader (`read_calldata_zk`, `from_calldata_zk`), layout, `split_calldata_zk` |
| `crates/p00r-stark/src/zk.rs` | 876 | zero-knowledge prover and verifier (`prove_zk`, `verify_zk_raw`), masked quotient, randomizer |
| `crates/p00r-stark/src/challenger.rs` | 153 | the Keccak-256 Fiat–Shamir transcript the Solidity side mirrors |
| `crates/p00r-stark/src/salted.rs`, `multiproof.rs`, `hash.rs`, `pcs.rs`, `lib.rs` | 270, 198, 55, 104, 161 | salted leaves, multi-proofs, leaf/node hashing, PCS, parameters (`PARAMS_P2`) |
| `crates/p00r-pool-stark/src/air.rs` | 452 | the transact and deposit AIRs (669 transact constraints, width 393, 256 rows) |
| `crates/p00r-pool-stark/src/evalgen.rs` | 1,293 | the generator of `_evalConstraints` and the drift tests |
| `crates/p00r-pool-stark/src/prover.rs` | 492 | traces, blinding rows, `prove_transact`, `verify_calldata`, `split_calldata` |
| `crates/p00r-pool-stark/src/note.rs`, `poseidon2.rs`, `config.rs` | 332, 288, 85 | notes, nullifiers, Poseidon2 width 24, the configuration |
| `crates/p00r-pool-stark/src/bin/verdiff.rs` | 1,567 | the differential corpus: `gen`, `split`; documents `cases.bin` |
| `scripts/pq9/params.py` | 199 | the soundness arithmetic behind the claim (`--p2`: 154.5 / 101.5 / 62.0 bits) |

Tests: `contracts/test/stark/PoolStarkVerifierP2.t.sol` (197), `PoolVerifierDifferentialP2.t.sol`
(442), `BabyBear5.t.sol` (103), `contracts/test/p2split/P2SplitVerifier.t.sol` (118),
`P2SplitDifferential.t.sol` (446), `PrivatePoolV2Split.t.sol` (590), `P2SplitStateMachine.t.sol`
(532), `P2SingleGas.t.sol` (47); Rust tests in `crates/p00r-pool-stark/src/tests.rs` (453) and in
the modules, `crates/p00r-stark/tests/prove_verify.rs`.

Context (degree-4, same structure): `StarkVerifier.sol` (955), `BabyBear4.sol` (170),
`FibStarkVerifier.sol` (55), `PoolStarkVerifier.sol` (185).

## Entry points

Solidity (all `view` unless noted):

- `PoolStarkVerifierP2.verifyTransact(bytes proof, uint256[] publicValues) returns (bool)`: reverts
  with a named error on any failure (`InvalidProofShape`, `PublicValuesLength`, `NonCanonical`,
  `OodEvaluationMismatch`, `InvalidPowWitness`, `QueryOpeningMismatch(round)`,
  `FriFoldMismatch(layer)`, `FinalPolyMismatch`, `SplitStateMismatch`).
- `StarkVerifier5.verify(proof, publicValues)`, `verifyAndLog(proof, publicValues)` (non-view: emits).
- `StarkVerifier5.verifyPart1(bytes part1, uint256[] publicValues) returns (bytes state)`.
- `StarkVerifier5.verifyPart2(bytes32 stateHash, bytes state, bytes part2, uint256[] publicValues)`.
  Note: anyone may call it with a self-consistent state; it is the **p00l** that binds `stateHash`
  to a part 1 it has seen. A finding needs to go through `PrivatePoolV2Split`.
- `PrivatePoolV2Split.transactPart1(TxArgs, ExtHead) returns (bytes32 key)` (state-changing),
  `transactPart2(TxArgs, ExtData, bytes state)` (state-changing, payable), `clearExpired(...)`,
  `part1State(TxArgs, ExtHead)` and `checkPart2(TxArgs, ExtData, bytes state)` (views the relayer
  calls), `transact` (must always revert `SplitOnly`).

Rust (`crates/p00r-pool-stark/src/prover.rs` unless noted):

- `prove_transact(depth, &witness, &public) -> Vec<u8>`, `to_calldata(&air, &public, &bytes)`,
  `verify_calldata(&air, &public, &calldata) -> Result<(), VerifyError>`,
  `split_calldata(&air, &public, &calldata)`, `calldata_layout(...)`.
- `p00r_stark::calldata::read_calldata_zk`, `from_calldata_zk`, `split_calldata_zk`, `layout_of_zk`,
  `challenges_of`; `p00r_stark::zk::verify_zk_raw`.
- The verdict the differential trusts: `verdiff.rs` (`gen`), which calls `read_calldata_zk` then
  `verify_zk_raw` with the p00l's height pin.

Build Rust with `--features params-p2` for P2 (it turns on `p00r-stark/ext5`); without it you get
the degree-4 configuration, whose calldata `PoolStarkVerifierP2` refuses.

## Suggested property tests

Forge (profile `p2`, big machine), on the committed bases
`test/fixtures/stark/differential-p2/base-{0..13}.{bin,pv,p1,p2}` (0–5 honest proofs, 6–13 made by
a prover that commits `v + p` words in its own trees; each with its public values and its two
split parts); helpers to read them are in `PoolStarkVerifierP2.t.sol` (`_load`, `_pv`):

1. **Single-byte and single-bit flips** at every offset of a base proof: every flip must revert,
   except flips that keep the statement and are in a hashed-only word (row and salt words changed
   by a multiple of p: accepted by design, check Rust agrees). `test_flippedBitsAreRefused` samples
   this; a full sweep is 143 KB × 8 bits per base.
2. **Public-value binding**: each of the 58 values changed to any other canonical value, to `p`,
   to `2^256 − 1`; the array one shorter or longer. Must revert.
3. **Length games**: truncate, extend by 1–64 bytes, insert or delete bytes before the query
   section; ABI-level: dynamic offsets pointing past calldata, overlapping `proof` and
   `publicValues`, dirty high bits in the length word (`test_malformedAbiIsRefused` covers some).
4. **Split splicing**: part 1 of proof A with part 2 of proof B; a state from A with B's part 2; a
   state with one word changed and its hash recomputed (must fail through the p00l, may pass the
   bare `verifyPart2`, see above); a cut one index off the median; parts swapped.
5. **p00l state machine** (`P2SplitStateMachine.t.sol` style, invariant testing with a handler):
   sequences of `transactPart1` / `transactPart2` / `clearExpired` / `transact` from several senders
   across block numbers; invariants: a nullifier is spent at most once; a nullifier locked by an
   entry cannot be spent by another; `pending[key]` never returns to 0 after a lock;
   `totals[asset]` never underflows; part 2 never succeeds after `until`.
6. **Field library**: `BabyBear5.t.sol` style fuzzing of `add`, `sub`, `mul`, `inv`, `frobenius`,
   `pow2k` against Rust known answers (`poolgen ext5-vectors`, built with `params-p2`) and the
   algebraic laws; packed inputs with a coefficient `>= p` must be rejected or never reach them.
7. **Lazy sums**: `_dotRow` / `_lazySum` at the maximum counts the verifier uses (393 + 4 salts,
   85, 115 columns) with every coefficient at `p − 1` (overflow of the 85-bit lanes).

Rust:

8. **Encoder/reader round trip**: `read_calldata_zk(to_calldata_zk(proof)) == proof` and
   `to_calldata_zk(read_calldata_zk(bytes)) == bytes` for every accepted `bytes` (one encoding per
   proof).
9. **Split round trip**: `split_calldata_zk` then re-joining gives the original; the split of a
   refused calldata is refused.
10. **Prover soundness smoke**: witnesses that break each AIR constraint group (balance, Merkle
    path, nullifier derivation, range checks on the 24-bit limbs) and `prove_proof` with debug
    assertions off: the verifier must refuse (`tests.rs` has examples: `broken`, `refused`).

## Differential fuzz targets

- **Solidity vs Rust verdict** on arbitrary `(proof, publicValues)`: the committed harness is
  `cases.bin` (format in `verdiff.rs`'s header: base, edits, Rust verdict, keccak of the exact
  inputs) replayed by `PoolVerifierDifferentialP2.t.sol`. Extend it by adding mutation classes to
  `verdiff.rs` (`gen`), or by a forge `ffi` harness calling a small Rust binary that prints the
  Rust verdict for given bytes (enable `ffi = true` locally; the committed config does not).
  Compare verdicts only (the first failing check may differ by design: Rust and Solidity order
  their checks differently).
- **Split vs one transaction**: `split-cases.bin` replayed by `P2SplitDifferential.t.sol`.
- **Generated program vs AIR**: evaluate `_evalConstraints` and the Rust AIR's folded constraints at
  the same random ζ, α and openings (the drift test only compares source text; a semantic check
  through the EVM is a useful addition).
- **Transcript**: the challenges Solidity draws (α, ζ, batching α, betas, indices) against
  `p00r_stark::calldata::challenges_of` for the same bytes.

## Commands

```sh
# Rust (any machine)
cd crates/p00r-pool-stark && cargo test --locked -j2 --features params-p2
cd crates/p00r-stark && cargo test --locked -j2 --features ext5
# Solidity, small machine
cd contracts && FOUNDRY_PROFILE=light forge test
# Solidity, >= 12 GB, one at a time
cd contracts && FOUNDRY_PROFILE=p2 forge test -vv
cd contracts && FOUNDRY_PROFILE=p2split forge build && FOUNDRY_PROFILE=p2split forge test -vv
# Full corpora
VERDIFF_STRIDE=1 FOUNDRY_PROFILE=p2 forge test --match-test test_differentialCorpus --gas-limit 9223372036854775807
SPLIT_STRIDE=1 FOUNDRY_PROFILE=p2split forge test --match-test test_splitDifferential --gas-limit 9223372036854775807
# Soundness arithmetic (Python 3, no dependencies)
python3 -I scripts/pq9/params.py --p2
```

[README.md](README.md) has the dependency setup (pinned forge-std, OpenZeppelin and crate versions).
