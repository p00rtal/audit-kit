# Audit scope: the p00l's post-quantum STARK verifier (configuration P2)

**Status.** Unaudited. No external audit, no formal verification. What exists is our own testing
(a Solidity/Rust differential, tampered-proof and mutation tests, an internal soundness review) and
earlier AI-assisted pre-audit passes. **Test networks only**: a local anvil, Base Sepolia (chain
84532) and, since 2026-12-08, Arbitrum Sepolia (421614). Nothing in this kit holds value, and it must not be deployed to a mainnet in this state.

How to report: to be filled by the founder.

## 1. In scope

| Area | Files |
|---|---|
| On-chain verifier, P2 | `contracts/src/stark/StarkVerifier5.sol` (protocol, transcript, calldata parsing, FRI, Merkle multi-proofs, split), `contracts/src/stark/BabyBear5.sol` (BabyBear and its degree-5 extension x^5 − 2), `contracts/src/stark/PoolStarkVerifierP2.sol` (generated: the p00l's AIR as a straight-line constraint program stored as contract data, the parameters, `verifyTransact`) |
| The p00l's calls into it | `contracts/src/private/v2/PrivatePoolV2Split.sol`: `IPoolStarkVerifierSplit`, `transactPart1`, `transactPart2`, `clearExpired`, `part1State`, `checkPart2`, `extHashHead`; and in `PrivatePoolV2.sol` the `IPoolStarkVerifier` interface, `publicValues`, `extHash`, `_canonical`, `_outflows` that build what the verifier is asked |
| Deploy scripts | `contracts/script/DeployPoolStarkVerifierP2.s.sol`; `DeployStarkVerifier.s.sol` (the degree-4 base) |
| Prover, circuit, Rust verifier | `crates/p00r-pool-stark` (the transact AIR `src/air.rs`, notes and Poseidon2 `src/note.rs`, `src/poseidon2.rs`, prover `src/prover.rs`, configuration `src/config.rs`, Solidity generator `src/evalgen.rs`, `src/solidity.rs`, the differential `src/bin/verdiff.rs`); `crates/p00r-stark` (the Keccak transcript `src/challenger.rs`, hashing `src/hash.rs`, the zero-knowledge prover and verifier `src/zk.rs`, salted trees `src/salted.rs`, multi-proofs `src/multiproof.rs`, the calldata format and the split `src/calldata.rs`) |
| Parameters and the soundness claim | `scripts/pq9/params.py` (`--p2`), `scripts/p2review/soundcalc/`, `docs/REVIEW-p2-soundness-and-split-v0.1.md` §1–§3 |
| Tests and fixtures | `contracts/test/stark/*`, `contracts/test/p2split/*`, `contracts/test/fixtures/stark/*`, the crates' tests |

## 2. Out of scope

- The degree-4 verifiers (`StarkVerifier.sol`, `BabyBear4.sol`, `FibStarkVerifier.sol`,
  `PoolStarkVerifier.sol`): included because the deploy script and the crate's default-feature
  drift test need them, and because `StarkVerifier5` was derived from `StarkVerifier` with the same
  checks in the same order. Findings there are welcome but not the target.
- The rest of `PrivatePoolV2` (deposits carry no proof; the tree, the root ring, token accounting),
  except where it shapes what the verifier is asked (public values, canonical checks).
- `Poseidon2BB24Hasher.sol` (generated Yul; the AIR's hash is in scope on the Rust side).
- The bridge, the Zcash side, note encryption, wallets, relayers' off-chain logic, the web app.
- Plonky3 itself (`p3-*` 0.4.3-succinct), except where our transcript or our verifier depart from
  it, and the soundness theorems behind the claimed bits (that is the cryptographer's question,
  [docs/LETTER-cryptographer.md](docs/LETTER-cryptographer.md)).
- Gas optimisation, except where it changes what is checked.

## 3. Threat model

The attacker controls every byte of the proof, of `part1`/`part2` and of the split `state`; chooses
the public inputs it is allowed to choose (amounts, recipients, external data, which notes it names);
can be the relayer (`ExtData.executor`) or front-run it; can order transactions within the chain's
rules; can watch every transaction and proof ever sent; has large classical compute (2^60–2^80 hash
evaluations is in reach for grinding attacks against weak parts). Keccak-256 and Poseidon2 are
modelled as random oracles / collision-resistant hashes. The EVM and solc are trusted.

What must not happen:

| Threat | Means |
|---|---|
| **Forged spend** | A proof the verifier accepts for a false statement: notes not in the tree, an unbalanced transfer, outputs not well formed, a withdrawal larger than the inputs. Via a soundness gap in the AIR, the transcript, FRI, the Merkle checks, field arithmetic, the calldata parser, or a disagreement between the generated constraint program and the AIR. |
| **Double spend** | One note spent twice: two encodings of one nullifier (non-canonical field words), a nullifier not bound to the proof, part 2 completing with nullifiers other than part 1's, the one-transaction `transact` path reachable on the split p00l, a lock that can be bypassed or reused. |
| **Note theft** | Changing the recipient, amounts, fee or `extHash` of someone else's proof (front-running), splicing parts or states of different proofs, finishing another relayer's part 1, replaying a proof under other public values or on another p00l or chain. |
| **Privacy leak through the proof** | The proof (trace openings at ζ and ζg, quotient chunks, Merkle leaves and paths, FRI values) revealing which notes are spent, the asset or the amounts beyond the public values. Masking: 192 random rows of the 256-row trace, 16 masked quotient chunks and a randomizer, salted trace and quotient leaves; FRI trees are not salted. |
| **Denial of service** | A forged part 1 locking someone's nullifiers (bounded: 30 blocks, one lock per proof), a valid proof refused (liveness), a reject costing more gas than an accept. |

## 4. Invariants to break

Each line is a property we believe holds; a counterexample is a finding.

**Verifier agreement**
1. **Solidity accepts iff Rust accepts.** For every byte string `proof` and every `publicValues`:
   `PoolStarkVerifierP2.verifyTransact(proof, pv)` returns true iff `p00r_stark::calldata::read_calldata_zk`
   then `p00r_stark::zk::verify_zk_raw` with the p00l's AIR (built with `params-p2`) accept the same
   bytes with the height pin (`verdiff.rs`, `judge`). The committed corpus: 4,442 cases, 0
   disagreements.
2. **Split = one transaction.** For every proof that the strict encoder can cut,
   `verifyPart1(p1, pv)` succeeds and `verifyPart2(keccak(state), state, p2, pv)` succeeds iff
   `verifyTransact(proof, pv)` succeeds; every input the encoder refuses is refused by
   `verifyTransact`. Committed corpus: 2,053 cases with both verdicts, 0 disagreements, plus 1,008
   split-only mutations all refused.
3. **The generated contract is the AIR.** `PoolStarkVerifierP2._evalConstraints` (the constraint
   program in `DATA0`) evaluates exactly the 669 constraints of `PoolAir` (`air.rs`) under
   `params-p2`, and `PoolStarkVerifierP2.sol` is byte for byte `evalgen::verifier_contract_p2()`
   (drift test).

**Binding**
4. **Part 2 is bound to part 1's state.** `verifyPart2` accepts only a state whose keccak is the
   stored `stateHash`, whose length is `32·(10 + 2n)` with `n` the pinned height (8), whose public
   values hash equals `keccak(publicValues)` of part 2's call; the indices part 2 opens are the upper
   half of the ones drawn from the stored seed, and every distinct index is opened in exactly one part.
5. **The p00l binds both parts.** `pending[keccak(seed, msg.sender)] = keccak(stateHash, nf0, nf1, until)`;
   part 2 must come from the same sender, with the same state and nullifiers, by `until`; `executor`
   must be the sender of both parts; `transact` reverts (`SplitOnly`); a key locks at most once
   (`KeyUsed`, `USED` after `clearExpired`); a locked nullifier refuses every other part 1.
6. **Fiat–Shamir binds all public inputs.** The transcript starts at `keccak256("p00r-stark/v1")`
   and observes, in this order: the AIR id, log blowup, number of queries, grinding bits, the
   height n, the number of public values and every public value (each `< p`); the trace root, then
   draws α (constraint folding); the quotient root, then draws ζ; every claimed opening at ζ and ζg
   (each canonical), then draws the batching challenge; each FRI root, then its β; the final value
   and the grinding nonce, then checks the grinding bits and draws the indices
   (`StarkVerifier5._init`, `_commitPhase`, `_friChallenges`; `crates/p00r-stark/src/challenger.rs`).
   Changing any public value, root or claimed opening changes every later challenge; every proof
   value a challenge depends on is observed before that challenge is drawn (the query openings are
   bound by the Merkle roots instead).
7. **The p00l's public values are what it enforces.** The 58 values the p00l passes are built from
   the call's own arguments (root in the ring, nullifiers, commitments, assets, outflows, `extHash`);
   `extHash` is `keccak256(abi.encode(chainid, p00l address, recipient, executor, withdraw0,
   withdraw1, fee, feeSlot, gasDrop, validAfter, deadline, ciphertext hashes))` cut into 8 lanes of
   32 bits, each reduced mod p, so a proof is bound to one chain, one p00l and one set of external
   data; `extHashHead` in part 1 equals `extHash` in part 2 for the same data.

**Protocol checks**
8. **FRI query indices.** Drawn from the transcript after the 20-bit grinding check, `NUM_QUERIES = 46`
   draws of `log2|D| = 12` bits each, uniform; duplicates are opened once; sorted ascending for the
   multi-proofs; the split cuts the sorted distinct list at `u/2`. No index outside the domain; the
   indices are never read from the proof.
9. **Merkle paths.** Every opened leaf (trace row + 4 salt words, quotient row + salts, each FRI
   pair) is hashed and folded through the multi-proof to the committed root; node counts are exact
   (no missing, extra or reordered nodes; a sibling given only when the pair's other position is
   not queried). Leaves and inner nodes are **not** domain-separated: a leaf is
   `keccak256` of its words (4 bytes each), a node `keccak256(left ‖ right)` (64 bytes); they are
   told apart only because no leaf is 64 bytes long (397, 89 and 10 words). Check that this holds
   for every tree and that no leaf/node confusion is reachable.
10. **Field arithmetic.** Every word read as a field element is `< p = 2^31 − 2^27 + 1` (canonical)
    or the proof is refused (`NonCanonical`); row and salt words are only hashed and reduced
    (a prover may commit `v + p` in its own trees: accepted by both sides, class 42); every
    reduction in `BabyBear5` and in the lazy 85-bit lane sums (`_dotRow`, `_lazySum`) is exact for
    the largest accumulations the verifier performs; `inv(0)` reverts; `x^5 − 2` is the modulus
    everywhere (W = 2).
11. **Calldata parsing bounds.** The proof's length equals the length the header and the drawn
    indices imply (`_proofLength`), the first byte is the pinned height (8), every offset read lies
    inside `proof`, the number of public values is exactly 58, and the ABI around the proof
    (offsets, padding) cannot make the verifier read outside its arguments.
12. **Parameters are immutables.** Blowup 16, 46 queries, 20 grinding bits, height 2^8, the AIR id
    `"ptx1"` and the widths come from the constructor, never from the proof.
13. **Out-of-domain identity.** The constraints folded with α at ζ equal the quotient recombined
    at ζ from the 16 masked chunks times the vanishing polynomial `Z_H(ζ)` (`_oodCheck`,
    `_quotientAtZeta`), with the randomizer accounted for. ζ landing in the trace domain is not
    checked explicitly (probability about 2^8/|F| ≈ 2^−147); say so if that matters.
14. **Zero knowledge.** Openings reveal no more than the public values, given the masking described
    in §3 (a simulator argument is the cryptographer's question; tests show no recovery).
15. **Gas.** No input makes a reject cost more than an accept by an unbounded amount; no input
    makes the verifier loop on attacker-controlled counts.

## 5. Soundness claim

Exactly: **62 bits proven under unique decoding and an estimated 101.5 under the Johnson-bound
analysis, conditional on a cryptographer's check.**

Classical soundness only. P2: BabyBear^5 challenges, blowup 16, 46 queries, 20 grinding bits, a
256-row trace, 593 batched columns combined with powers of one α. The Johnson figure is bound by the
batching term (2^−104.3) and rests on applying the Johnson-regime correlated-agreement bound to our
batched DEEP-FRI with two opening points, a masked quotient and a randomizer: that applicability is
open (letter, Q-P2.1). soundcalc (pinned commit, an estimate) gives 61 and 99. We make **no quantum
soundness statement** and no conjectured-security claim. Derivation: `docs/REVIEW-p2-soundness-and-split-v0.1.md`
§1, `python3 -I scripts/pq9/params.py --p2` (the review's longer script, `scripts/p2review/soundness.py`,
is in the p00rtal repository, not in this kit), `docs/records/RECORD-soundcalc-p2-2026-12-08.md`.

## 6. Known issues and limitations

- **Johnson applicability open.** Until a cryptographer answers, only the 62-bit figure is proven.
  No value should rely on the 101.5 figure.
- **Part 1 alone is weaker than half the queries (review finding F1).** The built cut opens the
  *lowest* half of the sorted indices, so a cheating prover can concentrate its agreement there:
  about 50 Johnson bits (heuristic) for part 1 alone against 60.9 for a uniform half. It bounds only
  a lock (a 30-block grief on nullifiers already public), never a spend. A draw-order cut (+10.2 kB)
  is proposed, not built.
- **The lock ignores the spend's deadline (review finding F2).** `until = block.number + 30`, not
  capped by `ExtData.deadline`. Proposed fix: a time-based lock capped by the deadline; not built.
- **Proof size.** A P2 proof is 139–150 KB, over the 131,072-byte transaction-pool limit of geth-based
  chains: the reason for the split. Arbitrum's sequencer limit (95,000 B) leaves little room for
  part 1.
- **Generated code.** `PoolStarkVerifierP2.sol` carries its constraint program as a 21,121-byte data
  blob interpreted at run time; its correctness rests on the generator and the differential.
- **Non-unique row encoding.** Row and salt words are hashed, not checked canonical (by design,
  matching Plonky3); a prover may commit `v + p`. Both verifiers accept it and the statement is the
  same; anything keying on proof bytes must not assume uniqueness.
- **FRI trees are unsalted**; one randomizer; Keccak-PRF salts (about 124 bits): open zero-knowledge
  questions (letter, question 4).
- **Differential limits.** Structured mutations from fixed seeds, 6 honest and 8 prover-built bases;
  not exhaustive. Random bit flips mostly land in query data.
- **No external audit, no formal verification**, AI-assisted pre-audit passes only.
- **Test networks only.** Deployed on Base Sepolia beside an earlier p00l, and since 2026-12-08 on
  Arbitrum Sepolia for the p00ls between chains (README, "State at 2026-12-08"); never on a mainnet.

## 7. How to report

How to report: to be filled by the founder.
