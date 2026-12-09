# p00rtal: audit kit for the p00l's STARK verifier

p00rtal is a bridge to shielded ZEC: Zcash on one side, EVM chains (Ethereum L1, Base, Arbitrum) on
the other. Its p00ls are shielded pools on the EVM side, where a spend is a zero-knowledge proof.

This kit holds the post-quantum part of a p00l: a hash-based STARK (BabyBear field, its degree-5
extension, Keccak-256 Merkle trees and Fiat–Shamir transcript, FRI with DEEP) that proves a
2-in/2-out spend, the Solidity verifier that checks it on chain (configuration **P2**), and the
two-transaction path a p00l uses to send one proof in two halves. Nothing in it uses a pairing or an
elliptic curve.

**Status: unaudited. Test networks only** (local anvil, Base Sepolia 84532 and, since 2026-12-08, Arbitrum Sepolia 421614). Nothing in
this kit holds or has ever held value. Do not deploy it to a mainnet. See
[AUDIT-SCOPE.md](AUDIT-SCOPE.md) for the scope, the threat model, the invariants to break, the
soundness claim and the known issues, and [AI-HARNESS.md](AI-HARNESS.md) for automated reviewers.

How to report: privately; contact 0xoucan. See "Building confidence" below for the open challenge.

## State at 2026-12-08

Stage: **private testnet**. Test assets with no value; unaudited (every review so far is an AI
pre-audit, which is not an audit). This section is dated and will not be kept current; the rest of the
kit describes the verifier, whose code is unchanged since the `308f9baa` build.

**What is deployed, and where.** Test networks only; addresses as in the repository's records and
configs.

| Chain | Contract | Address | Notes |
|---|---|---|---|
| Base Sepolia (84532) | `PoolStarkVerifierP2` | `0x6a591040dfaa2b8367e0aac3d4265be79129c87c` | the `308f9baa` build; the live code check of 2026-12-08 found an exact match |
| Base Sepolia (84532) | `PrivatePoolV2Split`, the p00l the app uses | `0x801df9e68aba0eae1c4d1ce432961aa209d73096` | four test assets (test zZEC, pUSD, pBTC, pETH); deployed in block 68,520,384 |
| Base Sepolia (84532) | `PrivatePoolV2`, the earlier p00l (degree-4 verifier, context only) | `0xdef6418b3cd63b1cd529c55c6e0ce3890b8d5bef` | kept so its notes can still be withdrawn |
| Arbitrum Sepolia (421614) | `PoolStarkVerifierP2` | `0x7f200d2daf537b1a94568f5939e99638476fc55f` | created 2026-12-08 for the p00ls between chains; its code with the immutables masked equals the Base Sepolia one |
| Base Sepolia, Arbitrum Sepolia, Sepolia | the visitor p00ls between chains (`PrivatePoolV2X`, `P00lOutbox`, `P00lInbox`; Sepolia runs only `P00lHubL1`) | not listed: not yet in a committed record | deployed 2026-12-08; they call the two verifiers above through `verifyPart1` / `verifyPart2` |

An earlier multichain pilot (2026-12-08) runs with a stand-in verifier that takes part 1 only from an
operator key. It measures messaging, not soundness, and is out of scope.

**What changed since the kit was first prepared (2026-12-07).** None of these touch
`StarkVerifier5`, `BabyBear5` or `PoolStarkVerifierP2`. Files outside the kit are named by their
repository path and are not in this export.

1. **The P2 verifier pin (VP-02).** The multichain deploy script's verifier check exercised only the
   one-transaction `verifyTransact`, so a verifier whose split entry points accepted anything would
   have passed it. Now `checkP2Verifier` runs the fixture through `verifyPart1` and `verifyPart2`
   (the entry points the p00l calls) and requires a changed public value to be refused at part 2. On
   a public chain it also requires the code to be the `308f9baa` build: the runtime code with its 49
   immutable words zeroed hashes to the build's, the 48 constant immutables match, and the
   data-contract immutable is the verifier's own nonce-1 create. The post-deploy check requires the
   same. Both live verifiers pass it. (`contracts/script/DeployMultichainPilot.s.sol`,
   `contracts/test/poc-mc-visitor/VisitorDeployCheck.t.sol`.)
2. **More gas for a multichain forward (VP-01).** The first root of a route that carries all three
   assets needs about 653,000 L2 gas in the destination inbox; the CLI, the house relay and the web
   card bought 500,000, so that delivery would fail on the L2 until forwarded again. All three now buy
   800,000. Liveness only; nothing was at risk.
3. **Resuming a paid bridge back after a reload.** A tab that paid an LP and was reloaded now finds
   its own payment: the wallet scan keeps the id of the transaction that spent each note, the tab
   fetches those transactions and decrypts them with the account's outgoing viewing key, held to the
   fill's memo, receiver and amount, then proves the payment and claims as before
   (`crates/p00r-zweb`, `recover_fill_payment`). Not part of the p00l.
4. **A transaction route on the Zcash bridge.** `GET /zc/v1/tx/<txid>` on the project's zcbridge
   (the light server's `GetTransaction`, never cached) serves step 3. The house learns which
   transactions a tab asks for; the same txid already reaches it in the claim kit.
5. **The faucet's gift of p00l notes, through the deposit path.** One faucet claim can now land notes
   inside `PrivatePoolV2Split`: the tab makes the notes itself, seals them to the faucet's seal key and
   binds their SHA-256 into the signed claim; the faucet's hot key approves the p00l once per asset,
   then calls `deposit` once per note. A deposit carries no proof: the contract computes the note's
   commitment itself. Live on the private testnet since 2026-12-08 (box C's faucet; six notes a claim, capped per day).

**What to attack first.**

1. **The split path on the live verifiers.** Get any `verifyPart2` to accept with a state that is not
   the one the matching `verifyPart1` produced, a splice of two spends' parts, or a changed public
   value. The visitor audit's AI pre-audit fuzzed 22 targets with real P2 proofs, 132,000 cases in
   all (1,000 and then 5,000 runs a target), and every mutation was refused; it is not exhaustive.
2. **The pin.** Find a verifier that is not the `308f9baa` build and still passes the check of item 1
   above (49 immutable words masked): for example a different constraint blob or data contract behind
   the same masked runtime.
3. **The Johnson figure** (AUDIT-SCOPE §5, letter question Q-P2.1). Until a cryptographer answers,
   only the 62-bit figure is proven.
4. **The deposit path under the gift.** Can a faucet, a relayer or an observer make a gift land a note
   that someone other than the tab can spend, swap the sealed notes for others, or replay them? Does
   any deposit reveal more than the amount and asset?
5. **Part 1 alone (F1) and the lock (F2)**, AUDIT-SCOPE §6: whether either bounds more than a
   30-block grief on nullifiers that are already public.

## Building confidence

An AI pre-audit is not an audit. Confidence in the p00l's verifier is meant to come from three
independent places, and this is where each one stands.

1. **A cryptographer's reading of the soundness claim.** [docs/LETTER-cryptographer.md](docs/LETTER-cryptographer.md)
   asks the questions we cannot settle ourselves (the Johnson-regime figure for P2, the 2026
   capacity results, the composition of the DEEP and ALI terms). Read it with
   [ai-pre-audit/area-SOUND.md](ai-pre-audit/area-SOUND.md), the blind review's re-derivation of the
   same numbers. No answer has come back yet.
2. **An external audit.** Not yet done. Until one is, every review in this repository is an AI
   pre-audit, and the code stays on test networks.
3. **An open challenge on the private testnet: forge a withdrawal from a p00l.**
   - *What counts:* a withdrawal or spend from a live p00l on the private testnet that the chain
     accepts without a valid note behind it: a proof the verifier accepts for a statement that is
     false, a split whose part 2 completes a part 1 it did not come from, a note spent twice, or
     value taken that no note held.
   - *How to report:* privately; contact 0xoucan. Include the transaction (or a local reproducer
     against the deployed code) and the steps. Please do not publish before a fix is live.
   - *Test coins only.* The p00ls hold test assets with no value; nothing real is at stake.
   - *Reward:* to be announced.

## What the verifier does

A p00l spend (`transactPart1` then `transactPart2` on `PrivatePoolV2Split`) carries a STARK proof
for the p00l's transact statement: two input notes exist under a recent Merkle root, their
nullifiers are derived correctly, two output commitments are well formed, and the amounts balance
per asset. The p00l builds the 58 public values itself (root, nullifiers, commitments, assets,
outflows, a hash of the external data) and calls the verifier:

1. `PoolStarkVerifierP2.verifyPart1(part1, publicValues)` replays the transcript (AIR id,
   parameters, public values, commitments), checks the out-of-domain constraint identity, the
   20-bit proof of work, and opens the lower half of the sorted distinct query indices through
   every FRI round. It returns a state (transcript seed, roots, challenges, FRI roots and betas,
   hash of the public values). The p00l stores its hash and locks the two nullifiers for 30 blocks.
2. `verifyPart2(stateHash, state, part2, publicValues)` checks the state against that hash,
   redraws the indices from the seed and opens the upper half. Only then does the p00l mark the
   nullifiers spent, insert the commitments and pay out.

`verifyTransact(proof, publicValues)` is the same check in one call (used by the tests and the
differential; the split p00l refuses the one-transaction path).

The Rust side (`crates/p00r-stark`, `crates/p00r-pool-stark`) is the prover, a native verifier,
the calldata encoder and splitter, and the generator that writes `PoolStarkVerifierP2.sol` (the
constraint program is generated; `StarkVerifier5.sol` and `BabyBear5.sol` are hand-written).

## Layout

```
contracts/            Foundry project (foundry.toml: profiles default, p2, p2split, light)
  src/stark/          verifiers: StarkVerifier5 + BabyBear5 + PoolStarkVerifierP2 (in scope);
                      StarkVerifier, BabyBear4, FibStarkVerifier, PoolStarkVerifier (degree-4, context)
  src/private/v2/     PrivatePoolV2 (p00l), PrivatePoolV2Split (two-transaction p00l), the hasher
  script/             DeployPoolStarkVerifierP2.s.sol, DeployStarkVerifier.s.sol
  test/stark/         field, verifier, tampered-proof and differential tests
  test/p2split/       split verifier, split p00l, split differential, state machine
  test/fixtures/stark proofs and corpora made by the crates (binary)
crates/p00r-stark     STARK configuration, Keccak transcript, calldata format, ext5 feature
crates/p00r-pool-stark the p00l's AIR, prover, Rust verifier, Solidity generator, verdiff
scripts/              the soundness arithmetic behind the claim (params.py --p2) and the soundcalc drivers
docs/                 the records and the review this kit is based on, and the letter to cryptographers
ai-pre-audit/         the blind AI pre-audit of 2026-12-09 (findings, fixes, reproducers)
MANIFEST              SHA-256 of every file
```

Check the tree against its manifest with `sha256sum -c MANIFEST` (every file but MANIFEST itself).

## What you need

- **Memory.** The via-IR compile of `PoolStarkVerifierP2` (and of the degree-4 `PoolStarkVerifier`)
  holds about **8.5–9.5 GB in one solc process** for 10–25 minutes. Use a machine with **12 GB of
  RAM or more** (16 GB comfortable) for the `p2` and `p2split` profiles, and run one compile at a
  time. The `light` profile and the Rust tests fit in 2–4 GB.
- **Network**, once: Foundry downloads solc 0.8.33; `forge install` fetches the two Solidity
  libraries; `cargo fetch` fetches the Rust crates. After that everything runs offline.
- **Versions used to produce the results in `docs/`:**
  - Foundry `forge 1.4.4-stable` (commit `05794498bf47257b144e2e2789a1d5bf8566be0e`), solc **0.8.33**,
    EVM `cancun`, optimizer 200 runs, via-IR (contracts/foundry.toml).
  - forge-std at commit `15b2df92a05d4d2f76a06653872fefb287e0e01c` (package 1.17.0);
    OpenZeppelin Contracts at commit `c64a1edb67b6e3f4a15cca8909c9482ad33a02b0` (package 5.4.0).
  - Rust 1.97.1 (stable). Every crate is pinned by each crate's `Cargo.lock` (Plonky3
    `p3-*` `=0.4.3-succinct`, `tiny-keccak` 2.0.2, `bincode` 1.3.3, `rand` 0.8.5); use `--locked`.

## Build and test

Fetch the dependencies (network):

```sh
cd contracts
forge install --no-git foundry-rs/forge-std@15b2df92a05d4d2f76a06653872fefb287e0e01c \
  OpenZeppelin/openzeppelin-contracts@c64a1edb67b6e3f4a15cca8909c9482ad33a02b0
cd ../crates/p00r-stark && cargo fetch --locked
cd ../p00r-pool-stark && cargo fetch --locked
```

(In a git checkout of this kit, `forge install` without `--no-git` adds them as submodules.)

Rust (any machine; add `--offline` once fetched):

```sh
cd crates/p00r-stark
cargo test --locked -j2                       # degree-4 configuration
cargo test --locked -j2 --features ext5       # degree-5 (P2) configuration
cd ../p00r-pool-stark
cargo test --locked -j2                       # default build: also checks PoolStarkVerifier.sol and
                                              # the hasher are the generator's output (drift test)
cargo test --locked -j2 --features params-p2  # P2: also checks PoolStarkVerifierP2.sol is the
                                              # generator's output byte for byte
```

Solidity, small machine (never compiles the pool verifiers):

```sh
cd contracts
FOUNDRY_PROFILE=light forge test              # BabyBear5, StarkVerifierPacking, FibStarkVerifier
```

Solidity, **≥ 12 GB machine**, one at a time:

```sh
cd contracts
FOUNDRY_PROFILE=p2 forge test -vv             # test/stark: honest P2 proofs, tampered proofs,
                                              # the P2 differential (sampled), malformed ABI
FOUNDRY_PROFILE=p2 forge script script/DeployPoolStarkVerifierP2.s.sol:DeployPoolStarkVerifierP2 -vv
                                              # in-process deploy + three mutations refused (chain 31337)
FOUNDRY_PROFILE=p2split forge build           # builds the hasher artifact the p00l test deploys
FOUNDRY_PROFILE=p2split forge test -vv        # split verifier, split differential, the split
                                              # p00l and its state machine
```

By default the two differential tests run every 40th (P2) and every 8th (split) case, so they fit
forge's default gas per test. The full corpora (4,442 P2 cases; 5,450 split entries, of which
2,053 carry both verdicts) need a stride of 1 and a raised gas limit:

```sh
VERDIFF_STRIDE=1 FOUNDRY_PROFILE=p2 forge test --match-test test_differentialCorpus \
  --gas-limit 9223372036854775807             # writes out/verdiff-p2-sol.tsv
SPLIT_STRIDE=1 FOUNDRY_PROFILE=p2split forge test --match-test test_splitDifferential \
  --gas-limit 9223372036854775807             # writes out/verdiff-p2-split-sol.tsv
```

## Regenerating the fixtures (optional)

The corpora are reproducible from fixed seeds; each test file's header gives its command. From
`crates/p00r-pool-stark`:

```sh
cargo run --locked -j2 --release --features params-p2 --bin verdiff -- \
  gen ../../contracts/test/fixtures/stark/differential-p2 3 20261206
cargo run --locked -j2 --release --features params-p2 --bin verdiff -- \
  split ../../contracts/test/fixtures/stark/differential-p2 20261207
cargo run --locked -j2 --release --features params-p2 --bin poolgen -- sol ../../contracts
```

`verdiff gen` overwrites the committed corpus with fresh base proofs (the zero-knowledge prover draws
its masking randomness from the OS), so the proofs and the exact cases differ from the committed
ones; what must hold again is the result: every case judged the same by Solidity and Rust, and
every mutation class refused. Run `split` after `gen`.
`poolgen sol` overwrites `PoolStarkVerifierP2.sol` and must reproduce it exactly (the drift test
checks the same thing without writing).

## Documents

- [AUDIT-SCOPE.md](AUDIT-SCOPE.md): scope, threat model, invariants, soundness claim, known issues.
- [AI-HARNESS.md](AI-HARNESS.md): file map, entry points, property and fuzz targets for AI auditors.
- [docs/REVIEW-p2-soundness-and-split-v0.1.md](docs/REVIEW-p2-soundness-and-split-v0.1.md): our
  internal review of P2's soundness and of the split (not an audit).
- [docs/records/](docs/records/): how each piece was built and measured (PQ9 verifier, PQ13 p00l,
  zero-knowledge masking, gas savings and calldata format v2, the Solidity/Rust differential, P2,
  the split, soundcalc).
- [docs/LETTER-cryptographer.md](docs/LETTER-cryptographer.md): our questions for
  cryptographers; no answer has come back yet.
- [ai-pre-audit/](ai-pre-audit/SUMMARY.md): the blind AI pre-audit of 2026-12-09 (one lead, six
  independent reviewers), its findings, fixes and reproducers. An AI pre-audit, not an audit; its
  file paths are the main repository's.

The records were written during development; their file paths are the repository's, which this kit
keeps. Links to documents outside the kit do not resolve.

## License

MIT OR Apache-2.0, at your option ([LICENSE](LICENSE), [LICENSE-MIT](LICENSE-MIT),
[LICENSE-APACHE](LICENSE-APACHE)).
