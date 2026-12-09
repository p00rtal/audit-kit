# Review: P2 soundness and the two-transaction split (v0.1, 2026-12-07)

> **Audit-kit copy.** The text of this document in the p00rtal repository, with one kind of edit
> only: pricing phrases reworded so that every cost reads in ETH and USD (none where none was needed).
> Links to documents that are not in this kit do not resolve here; code paths are the repository's,
> which the kit keeps.

**Status:** an internal review, written for an external reviewer's request ("a P2 STARK security
review"). It is not an audit and not a proof: everything here is either arithmetic on stated bounds,
a reading of the code at `255aa7c9`, or a measurement on this PC. **Stage:** private testnet (the P2
split p00l is deployed on Base Sepolia beside the first p00l; local testing for everything measured
here). No contract, circuit, prover or parameter of live code was changed by this review; every
change below is a **proposal** for the founder. Every economic number is **in ETH and USD only**, priced at
the gas study's 2026-12-03 snapshot (ETH $1,615.48; Base 0.00648 gwei a gas plus 0.642 gwei a byte of
L1 data fee; Arbitrum One 0.0201 gwei plus 2.82 gwei a byte; Ethereum at the models' launch level,
1.188 gwei).

**Tags.** **[math]** a published theorem, applied with its stated assumptions; **[conjecture]** a
published conjecture; **[model]** arithmetic of this review's script on those; **[heuristic]** a
rough argument of ours, no theorem behind it; **[measured]** on this PC today; **[sourced]** a
measurement or source read recorded earlier in this repository (named); **[code]** read in the
code at the cited place; **[knowledge]** from memory of a paper or client, not re-read today (the
Tor reads of ePrint and of node sources were refused by the hosts, §5.1).

**Reproduce.**
- `python3 -I scripts/p2review/soundness.py [--json]` (stdlib, seeded, about 40 s; two runs give
  byte-identical JSON, SHA-256 `10b4e31e…cb8f0`), saved as
  [`data/p2-review-2026-12-07.json`](data/p2-review-2026-12-07.json). It imports
  `scripts/pq9/params.py` and `scripts/pq13/p2_tx_size.py` unchanged and checks that it reproduces
  154.5 / 101.5 / 62.0.
- `cargo run --release --offline -j2 --features params-p2 --example p2bench -- 4 46 20 100` in
  `crates/p00r-pool-stark` (new example file; no library change), under `/usr/bin/time -v`. Raw runs
  in [`data/p2-review-bench-2026-12-07/`](data/p2-review-bench-2026-12-07/).
- `FOUNDRY_PROFILE=p2split forge test --match-contract P2SplitStateMachineTest` (new test file
  `contracts/test/p2split/P2SplitStateMachine.t.sol`), through `ops/forge-slot.sh`.

## 0. Summary

| Question | Answer |
|---|---|
| What P2's bits are | **Three different statements.** 62.0 bits classical soundness is what the unique-decoding theorems give for our parameters [math]. **101.5** is what the Johnson-regime bound gives **if** that bound applies to our batched DEEP-FRI as built [math, applicability open]. **154.5** is not a soundness figure of its own: it is the conjecture's 204 capped by the size of the challenge field; with the conjecture's own field terms it is **133.3** [conjecture, model] |
| Where 46 · 4 + 20 = 204 goes | Conjectured: 204, capped at log2 \|F\| = 5 · 30.91 = **154.5**; the batching and folding terms (≈ \|D\|(L−1+n)/\|F\|) cap it lower, **133.3**. Johnson: each query is worth **1.778** bits, not 4 (the proximity parameter is 1 − √ρ(1 + 1/2m), not 1 − ρ): 46 · 1.778 + 20 = **101.8**, and the batching term's cap of **104.3** pulls the sum to **101.5**. Unique decoding: **0.913** bits a query: 46 · 0.913 + 20 = **62.0** (§1.2) |
| The binding term | Under Johnson, the batching of 593 columns with **powers of one α** (the (L−1)·(m+½)^7·\|D\|²/(3ρ^{3/2}\|F\|) term, 2^−104.3). Degree 5 cannot reach 128 Johnson bits at any blowup or query count (cap ≤ 114.8 with powers, ≤ 124.0 with independent coefficients); a degree-6 extension can (§2) |
| Field and sampler [code + measured] | x^5 − 2 is irreducible over BabyBear (Rabin's test here; the code's W = 2 in `BabyBear5.sol` and Plonky3); challenges are within 2^−225 of uniform; query indices exactly uniform; grinding is exactly 2^−20 per attempt (§1.4) |
| Split binding [code + tests] | Both parts are bound to one proof, one statement and one transcript: part 1 stores `keccak(keccak(state), nf0, nf1, until)` under `keccak(seed, sender)`, where `seed` is the transcript after grinding and `state` carries the public values' hash, both roots, ζ, the α's, the FRI roots, betas and final value; part 2 redraws the indices from `seed`. Nullifiers are not consumed and outputs not inserted before part 2 (§3) |
| Finding F1 (new) | **Part 1's standalone soundness is weaker than "half the queries"** because the built cut takes the *lowest* half of the sorted indices: a prover can concentrate its agreement where those fall. Rough figures [heuristic]: 50.0 bits (Johnson) against 60.9 for a uniform half; 71.1 (conjectured) against 112. It only bounds a lock (a liveness grief), never a spend, and only nullifiers already made public can be targeted (§3.4) |
| Finding F2 (new) | The lock outlives the spend's own deadline: `until = block.number + 30` ignores `ExtData.deadline`, after which part 2 must fail anyway. Proposal: `until = min(now + T_chain, deadline)` by timestamp (§4) |
| Finding F3 (wording) | "Roughly half against a quantum search" is not a supported statement; the QROM results bound a t-query quantum attacker by O(t²·ε + t³/2^λ) and give no single "quantum bits" number for our parameters without a cryptographer (§2.3). Removed from the matrix (§7) |
| Scenario tests | every reviewer scenario mapped to a test; 5 new tests, 1 fuzz test and 1 invariant run added (8 of 8 pass, the existing 14 of 14 too); §3.5 |
| Size limit | 131,072 B is **not** consensus: consensus allows about 418,905 B of non-zero calldata per transaction (2^24 gas cap, EIP-7623 floor) [code, local crates]. It is txpool policy (geth's `txMaxSize`, the error the Base Sepolia probe got) and on Arbitrum sequencer policy (95,000 B) [sourced] (§5) |
| Benchmarks [measured] | P2, native, single thread: prove median **589 ms**, p95 2,262 ms, max 3,391 ms (100 runs; grinding dominates the tail); peak RSS 16.8 MB; proof 139,337–148,321 B. P1′ (86 q, 22 grinding): median 1,747 ms, p95 5,437, max 10,962 ms; 240,294 B mean, three parts (§6) |
| Recommendation | **Keep P2 and improve it** (§9): the defensible public claim is 62.0 proven bits and 101.5 conditional on the cryptographer's answer; harden the lock (F2), consider the draw-order cut (F1, +10.2 kB); plan a degree-6 P3 for a 128-bit Johnson target. Do not move value until the Johnson question is answered |

## 1. Soundness derivation

### 1.1 The parameters, from the code [code]

| knob | value | where |
|---|---|---|
| base field | BabyBear, p = 2^31 − 2^27 + 1 (log2 p = 30.907) | `crates/p00r-stark/src/lib.rs` (`Val`), `StarkVerifier5.sol` `P` |
| challenge field | F_p[x]/(x^5 − 2), \|F\| = p^5 ≈ 2^154.53 | `lib.rs` `Challenge` (`ext5`), `BabyBear5.sol` `W = 2` |
| blowup | 16 (ρ = 1/16, log_blowup 4) | `PARAMS_P2`; verifier immutable `LOG_BLOWUP` |
| queries | 46, drawn independently with replacement (45.75 distinct on average) | `PARAMS_P2`; `p3-fri` `verify_shape_and_sample_challenges`; `_drawIndices` |
| grinding | 20 bits, after the final value, before the indices | `p3-fri` verifier; `_friChallenges` |
| trace | 256 rows (64 scheduled, 192 blinding), 393 columns | `config.rs` `HEIGHT_FACTOR = 4` |
| LDE domain | \|D\| = 2^(8+4) = 4,096 | |
| constraint degree / quotient | 8; 16 masked quotient chunks + a randomizer, 5 base columns each = 85 | `config.rs`; `zk.rs` |
| FRI batch | L = 393 (at ζ) + 115 (at ζg) + 85 (quotient round) = **593** functions, combined with **powers of one α** | `p3-fri` `two_adic_pcs.rs` (`alpha_pow`) |
| FRI | arity 2, n = 8 folding rounds to a constant | `p3-fri` 0.4.3 |
| transcript | Keccak-256 duplex, domain `p00r-stark/v1`; header: AIR id, log blowup, queries, grinding bits, log height, the public values; claimed openings observed before the PCS's α | `challenger.rs`, `pcs.rs` (`ObservingPcs`), `lib.rs` `observe_header`, `StarkVerifier5._init` |
| commitments | Keccak-256 Merkle trees; input leaves salted with 4 words | `hash.rs`, `salted.rs` |

### 1.2 The three readings, term by term [model, `soundness.py` §2]

Each term is log2 of an error probability; a reading's bits are −log2 of the sum of its terms (so the
largest term dominates). m is the Johnson analysis parameter (m ≥ 3; m = 3 here).

| term | formula | P2 value | source and assumptions |
|---|---|---:|---|
| **conjectured: queries** | ρ^q · 2^−g | 2^−204 | ethSTARK documentation v1.2 (ePrint 2021/582), its FRI conjecture: no prover does better than "every query lands in the agreement set" up to the code's capacity δ ≈ 1 − ρ [conjecture] |
| conjectured: field cap | 1/\|F\| | 2^−154.53 | `params.py` caps the conjecture at the field; this is where **154.5** comes from |
| conjectured: field terms a conjecture still needs | the unique-decoding commit terms below | 2^−133.3 | any FRI analysis pays the batching and folding challenges; with them the conjectured reading is **133.3** [model] |
| unique: batching | (L − 1) · \|D\| / \|F\| | 2^−133.32 | BCIKS20 (Ben-Sasson, Carmon, Ishai, Kopparty, Saraf, FOCS 2020; ePrint 2020/654), proximity gaps for curves (powers) in the unique-decoding regime, δ < (1 − ρ)/2 [math] |
| unique: folding | n · \|D\| / \|F\| | 2^−139.53 | the same, one line per round [math] |
| **unique: queries** | ((1 + ρ)/2)^q · 2^−g | **2^−61.98** | δ = (1 − ρ)/2 per query: 0.913 bits [math] |
| **Johnson: batching** | (L − 1)(m + ½)^7 \|D\|² / (3 ρ^{3/2} \|F\|) | **2^−104.26** | BCIKS20 Thm 1.5 (lines, Johnson regime) extended to curves of degree L − 1 (powers of one α); Haböck, "A summary on the FRI low degree test" (ePrint 2022/1216) for batched FRI [math, our construction's fit open] |
| Johnson: folding | (2m + 1)(\|D\| + 1) · n / (√ρ \|F\|) | 2^−134.73 | Haböck 2022/1216 [math] |
| **Johnson: queries** | (√ρ (1 + 1/2m))^q · 2^−g | **2^−101.77** | δ = 1 − √ρ(1 + 1/2m) = 0.708 per query: 1.778 bits [math] |
| ALI (constraint combination, powers) | ℓ · C / \|F\|, ℓ = (m + ½)/√ρ = 14, C ≤ 2^10 | 2^−140.7 (Johnson), 2^−144.5 (unique) | ethSTARK §5 style, with the list size; **not** in `params.py`; conservative form of ours [model] |
| DEEP (the out-of-domain point ζ) | ℓ² · (d·N + 2N) / \|F\|, d = 8, N = 256 | 2^−135.6 (Johnson), 2^−143.2 (unique) | DEEP-FRI (BGKS20, ePrint 2019/336) and ethSTARK §5; **not** in `params.py`; conservative form of ours [model] |

Totals [model]:

| reading | P2 | P1 (88 q, 512 rows) | S3 (deployed first p00l) |
|---|---:|---:|---:|
| conjectured as published (capped by \|F\|) | 154.5 | 154.5 | 100 |
| conjectured with its field terms | 133.3 | 132.3 | 99.9 |
| **Johnson** (with the ALI and DEEP terms: unchanged) | **101.5** (cap 104.3) | 102.3 (cap 102.3) | 53.3 (cap 75.4) |
| **unique decoding** | **62.0** (cap 133.3) | 100.3 | 35.2 |

The script's sum equals `params.py --p2` exactly (154.5 / 101.5 / 62.0) [model]. Adding the ALI and DEEP
terms changes nothing at one decimal: they are 30+ bits below the dominant terms.

**Why not q · log2(blowup) + g = 204.** Three separate losses:
1. **The proximity parameter.** 4 bits a query assumes a cheating prover's word agrees with the code on
   at most a ρ fraction (δ up to capacity, 1 − ρ). The theorems only reach δ = 1 − √ρ(1 + 1/2m)
   (Johnson: 1.778 bits a query) or δ = (1 − ρ)/2 (unique decoding: 0.913 bits). This is the largest
   loss: 204 → 101.8 (Johnson) or 62.0 (unique).
2. **The field.** Every random-challenge step fails with probability about (bad challenges)/\|F\|;
   with \|F\| = 2^154.5 no reading can exceed 154.5, whatever the queries.
3. **Batching and folding.** 593 functions are combined with powers of one α; under Johnson the bad
   set grows with (L − 1), (m + ½)^7, \|D\|² and ρ^−3/2: 2^−104.3. That term, not the queries, caps P2
   at 104.3 Johnson bits, and it is why more queries or a larger blowup stop helping (§2).

**List size.** At m = 3 and ρ = 1/16 the Johnson list size is at most (m + ½)/√ρ = 14 codewords; it
enters the ALI and DEEP terms only (negligible here). **The analysis parameter m** is free (m ≥ 3):
m = 3 and m = 4 both give 101.5 at 46 queries; m = 5, 6, 8 give 99.7, 98.0, 95.3 [model]. Choosing m
after the fact to minimise queries is a letter question (Q-P2.3).

### 1.3 Does the Johnson bound apply to our batched FRI as built? (open)

What the theorems cover, and what our construction adds:

| our construction | covered by | open |
|---|---|---|
| batching with powers of one α over 593 columns | BCIKS20 correlated agreement for curves (degree L − 1) | the curve version's constant in the Johnson regime; Haböck's summary states it for batched FRI |
| two opening points (ζ for 393 + 85 columns, ζg for 115), one DEEP quotient batch | DEEP-ALI with several points (ethSTARK §5; Plonky3's design) | whether the summary's batched bound carries over unchanged to a batch mixing points |
| masked quotient chunks q_i + V_i·r_i and a randomizer opened only at ζ (Haböck–Al Kindi, ePrint 2024/1037 §4.2) | zero-knowledge argument | soundness cost estimated < 0.1 bit (letter Q4(g)); not proven here |
| 64 + 128 random blinding rows instead of Z_H · r | zero knowledge | none for soundness: the rows are part of the trace polynomial |
| claimed values observed before α (`ObservingPcs`) | standard for Fiat–Shamir DEEP | letter Q3 |
| Fiat–Shamir over Keccak-256 | round-by-round soundness of FRI and its SNARKs in the ROM: Block, Garreta, Katz, Thaler, Tiwari, Zając, "Fiat–Shamir security of FRI and related SNARKs" (ASIACRYPT 2023, ePrint 2023/1071) [knowledge]: a T-query attacker succeeds with at most about T · ε_rbr | whether our transcript order meets their round structure (the header, the OOD observation, grinding placement) |

Recent work changes the picture on both sides [sourced: arXiv abstracts read through Tor today]:
- **Against the conjecture:** Kambiré (arXiv 2604.09724, 2026), after a sketch by Krachun and Kazanin:
  for a family of Reed–Solomon codes over **prime** fields, proximity gaps **fail** at radii O(1/log n)
  below capacity. The "4 bits a query" reading assumes them up to capacity; it is now known false in
  some regimes. We do not rely on the conjectured figure for any claim.
- **For larger radii:** Brakensiek, Chen, Putterman, Zhang, Zheng (arXiv 2609.08005) list-decode RS over
  prime fields up to capacity; Jeronimo (arXiv 2609.05870) proves mutual correlated agreement up to
  1 − k/n − γ over prime fields, with list size n^{O_γ(1)}; Harsha, Kumar, Saptharishi (arXiv
  2610.08610) expose both. Their constants are asymptotic (O_γ(1)), stated over **prime fields**
  q ≥ n, while our batching and FRI challenges live in a degree-5 **extension**: whether and with
  which concrete constants they apply to us is a question (Q-P2.2).
- **Smaller batching error:** Chiesa, Weissenberg, Yogev, Zheng (arXiv 2611.15128): affine combiners
  f + (α + βx)g reach mutual correlated agreement near the Johnson threshold with error
  O(1/q + n²/q²), against Ω(n/q) for scalar combiners. Our batching uses scalar powers.

So: **62.0 bits is the figure we can defend today; 101.5 is conditional** on a cryptographer
confirming that the Johnson-regime batched-FRI bound applies to this construction (multi-point DEEP,
masked quotient, powers batching over an extension field) with these constants.

### 1.4 Field, sampler, grinding: checked [measured, `soundness.py` §1]

- **Irreducibility.** Rabin's test (x^(p^5) ≡ x mod f and gcd(x^p − x, f) = 1), implemented in the
  script independently of Plonky3: **x^5 − 2 irreducible**; x^4 − 11 (the first p00l) irreducible; the
  control x^5 − 1 is refused. Second check by the binomial criterion: 5 | p − 1 = 2^27 · 3 · 5 and
  2^((p−1)/5) ≠ 1, so 2 is not a fifth power. The W the script checks is read from
  `BabyBear5.sol` (`W = 2`) and `BabyBear4.sol` (`W = 11`); Plonky3 0.4.3's `BinomiallyExtendable<5>`
  for BabyBear also uses 2. For P3 (§2): the smallest irreducible binomials are **x^6 − 22** and
  **x^8 − 11**; neither degree is in the pinned Plonky3 (it has 4 and 5 only).
- **Challenges.** A base challenge is `keccak_state mod p` over 256 bits: distance from uniform
  2^−227.3; an extension challenge is five independent squeezes: 2^−225.0. Negligible.
- **Query indices.** `sample_bits(12)`: the low 12 bits of a fresh squeeze, exactly uniform; indices
  are drawn with replacement, which the (1 − δ)^q bound already assumes (repeats cost nothing).
- **Grinding.** The check is `low 20 bits == 0` of the squeeze after observing the final value and
  the witness: probability exactly 2^−20 per witness; the witness is a field element, and the chance
  that none of the p candidates works is 2^−2770.

### 1.5 Fiat–Shamir, Merkle, repeated attempts

- **Transcript binding.** The header binds the AIR id, the parameters, the height and every public
  value; the public values bind the root, nullifiers, commitments, outflows and `extHash`, which binds
  `block.chainid`, the p00l's address, recipient, executor, amounts, fee, deadlines and ciphertext
  hashes [code: `PrivatePoolV2.extHash`]. The verifier's immutables, not the proof, fix the
  parameters. So a proof is bound to one statement on one chain and one p00l.
- **Merkle.** Keccak-256: classical collision resistance about 2^128; leaves (1,588 or 356 bytes) and
  nodes (64 bytes) have different preimage lengths, and depth is fixed, so no leaf/node confusion
  (audit R-3 I-3). Salts (4 words, about 124 bits) serve hiding only.
- **Repeated attempts.** "λ bits" means: a prover that evaluates Keccak T times succeeds with
  probability at most about T · 2^−λ (round-by-round soundness in the ROM, Block et al.). Grinding is
  inside λ: each query-phase attempt costs 2^20 hashes, so the query term's 81.8 bits plus 20 grinding
  bits is the 101.8. An attacker re-rolling the whole transcript (new salts, new trace randomness) is
  counted by T; nothing in the split gives a second attempt that the one-transaction verifier does not
  (§3.3).

### 1.6 What is math, what is conjecture, what is evidence

| claim | kind |
|---|---|
| 62.0 bits classical soundness at these parameters | **math** (BCIKS20 unique decoding; FRI soundness; ROM Fiat–Shamir) — given that our verifier implements that protocol |
| 101.5 bits | **math whose applicability to our construction is open** (§1.3) |
| 133.3 / 154.5 bits | **conjecture**, now known false near capacity in some regimes |
| the verifier implements the protocol | **implementation evidence**: 4,442-case P2 differential (Solidity vs Rust, 0 disagreements), 2,053 split cases (0 disagreements), mutation tests, the AI pre-audits R-3; no external audit |
| zero knowledge | argument + attacks that found nothing (letter Q4) |

## 2. Parameter profiles [model, `soundness.py` §3]

Proof bytes: the encoder's exact length rule (Monte Carlo over indices, 2,000 trials); "parts" is the
fewest transactions with every signed part ≤ 120,000 B at the 99.9th percentile with memos; gas: the
gas study's execution model calibrated to the measured P2 transact, plus 0.59 M a part beyond the
first (the measured two-part overhead) [estimate]. Rows: 256 unless zero knowledge needs
2(q + 2·ext) blinding rows above 192, then 512.

| profile | ext | blowup | q | grind | rows | Johnson | unique | conj. (field terms) | proof B (mean) | parts | largest signed part (p99.9) | gas, all parts | Base $ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **P2 (built)** | 5 | 16 | 46 | 20 | 256 | **101.5** | 62.0 | 133.3 | 144,316 [measured: 144,061] | 2 | 84,768 [measured max 82,520] | 12.88 M [measured 12.86 M] | 0.291 |
| P1 (the size study's) | 5 | 16 | 88 | 20 | 512 | 102.3 | **100.3** | 132.3 | 266,369 | 3 | 103,524 | 20.08 M | 0.497 |
| P1′ (fits 256 rows) | 5 | 16 | 86 | 22 | 256 | 104.3 | **100.5** | 133.3 | 240,355 [measured 240,294] | 3 | 93,188 | 19.01 M | 0.458 |
| **P3: 128 Johnson** | **6** | 32 | 46 | 24 | 256 | **128.6** (cap 131.6) | 68.0 | 163.2 | 163,597 | 2 | 96,444 | ≥ 13.32 M | ≥ 0.316 |
| P3 at 20 grinding bits | 6 | 32 | 48 | 20 | 256 | ≥ 128 | | | 169,243 | 2 | | | |
| U100: 100 unique | 5 | 16 | 84 | 24 | 256 | 104.3 | **100.7** | 133.3 | 235,709 | 3 | 93,592 | 18.73 M | 0.450 |
| U128: 128 unique | 5 | 8 | 126 | 24 | 512 | 105.8 | **128.5** | 133.3 | 330,694 | 4 | 98,168 | 25.32 M | 0.621 |

Notes:
- **128 Johnson bits are out of reach in degree 5.** The batching cap with powers is 114.8 / 111.3 /
  107.8 / 104.3 / 100.8 bits at blowup 2 / 4 / 8 / 16 / 32; with independent batching coefficients
  (not built) 124.0 / 120.5 / 117.0 / 113.5 / 110.0. A degree-6 extension adds 30.9 bits of field.
  Its gas is a **lower bound** (the gas model knows degree 5 at most; degree-6 products are 36 against
  25), and it needs a new extension type in the prover (Plonky3 0.4.3 has none), a new `BabyBear6.sol`,
  a regenerated verifier and corpus: several engineer-weeks [estimate].
- **24 grinding bits** cost 2.0–3.4 s more per proof in the browser [sourced: size study §5]; the
  P3 row at 20 grinding bits (48 queries, 169 kB) avoids that for +5.6 kB.
- **Post-quantum soundness.** These are classical bits. The research we know of: Chiesa, Manohar,
  Spooner, "Succinct arguments in the quantum random oracle model" (TCC 2019, ePrint 2019/834)
  [knowledge]: the BCS compiler applied to an IOP with round-by-round soundness error ε is sound
  against t-query quantum attackers with error about O(t² · ε + t³ / 2^λ_hash). This is a proof that
  hash-based IOP arguments stay sound in the QROM, with a quadratic loss in the number of queries; it
  is not a statement that an attack achieving it exists, and it does not turn into "half the bits"
  without the constants, the cost model of a quantum Keccak oracle, and the round structure. **We do
  not publish a halved figure.** The target before real value is for the cryptographer (Q-P2.6).

## 3. The split-proof state machine

### 3.1 Spec [code: `PrivatePoolV2Split.sol`, `StarkVerifier5.verifyPart1/verifyPart2`]

Per spend, keyed by `key = keccak(seed, sender)`; per nullifier, `lockedUntil[nf]`.

| state | meaning | stored |
|---|---|---|
| **Free** | no live lock on nf0, nf1; both unspent | `pending[key] = 0`, `lockedUntil[nf] < block.number` |
| **Pending(until)** | part 1 landed in block b; until = b + 30 | `pending[key] = keccak(keccak(state), nf0, nf1, until)`; `lockedUntil[nf0] = lockedUntil[nf1] = until` |
| **Spent** | part 2 landed | `pending[key] = 0` (deleted), locks deleted, `nullifierSpent[nf] = true`, two leaves, a root |
| **Expired** | block > until, not cleared | as Pending; locks no longer bind (`lockedUntil < block.number`) |
| **Used** | cleared after expiry | `pending[key] = USED` (1); locks deleted unless a later part 1 holds them |

| transition | guard | effect |
|---|---|---|
| Free → Pending | sender = `executor` ≠ 0; window; nullifiers canonical, distinct, unspent, **not locked**; root in the ring; `verifyPart1` passes (header, OOD, grinding, lower half through FRI); `pending[key] = 0` | store entry, lock both, emit `TransactBegun` |
| Pending → Spent | same sender (key); window; `pending[key]` matches `keccak(state)`, nf0, nf1 and `lockedUntil[nf0]`; `block.number ≤ until`; `verifyPart2` passes (state hash, public values' hash, indices redrawn from `seed`, upper half) | delete entry and locks; `transact`'s effects; fee to sender |
| Pending → Expired | `block.number > until` | none (time) |
| Expired → Used | anyone; entry matches; `block.number > until` | entry = USED; free locks equal to `until` |
| Expired/Used → Pending (another proof of the same notes) | as Free → Pending, with a new `seed` | new entry, new locks |
| Pending → Pending (same proof again) | refused (`KeyUsed`) | |

Timers: one, `LOCK_BLOCKS = 30` in `block.number` units. In any block exactly one of
{part 2 lands, `clearExpired` succeeds} is possible for a pending entry (fuzzed, §3.5).

### 3.2 Binding: one proof, one statement, one transcript

- **Same transcript.** `seed` is the Keccak state after the grinding check (it absorbed the header with
  every public value, both roots, ζ's inputs, the claimed openings, the FRI roots, the final value and
  the witness). Part 2 does not read any of that again: it trusts `state`, and `state` is bound by its
  hash, stored by part 1 itself (`verifyPart1` returned it; the pool hashed it). Part 2 redraws all 46
  indices from `seed` and opens only the upper half; the split point is the median of the distinct
  indices, fixed by the transcript, not by the prover.
- **Same statement.** `state` carries `keccak(publicValues)`; part 2 recomputes the public values from
  its own arguments (`extHash` from the full `ExtData`) and refuses a mismatch (`SplitStateMismatch`).
- **Same notes.** The entry carries nf0, nf1; the key carries the sender.
- **Same proof.** Part 2's openings must hash to the roots in `state` (Merkle binding) and fold to the
  betas and final value in `state`.
- **Nothing usable before part 2.** Part 1 writes only the entry and the locks: no nullifier spent,
  no leaf, no root, no total, no transfer, no fee [code; test `test_part1LeavesNothingSpendable`].
  The outputs' commitments are not in the tree, so nothing can spend them before part 2.

### 3.3 Adaptive choice of the second half

After part 1 lands, the prover sees nothing it did not already know: every challenge (ζ, α, betas,
indices) was fixed by the transcript before part 1 was sent, exactly as for a one-transaction prover,
who also knows all indices before writing any opening. Part 2's content is then determined by the
committed trees (any other opening is a Keccak collision or second preimage), so there is no extra
freedom. The test `test_splicingAcrossProofsOfTheSameSpend` presents, after both proofs of the same
spend have begun, every pairing of {state of proof A, state of proof B} with {upper half of A,
upper half of B}: only the live entry's own pair lands.

### 3.4 Finding F1: part 1 alone, and what a forged part 1 buys

Part 1 alone checks the OOD identity, grinding, and the **lowest** ⌊u/2⌋ (about 23) distinct indices.
Its standalone soundness matters only for the lock: a prover that passes part 1 for a false statement
can lock nullifiers without owning them. Two cuts [model + heuristic, `soundness.py` §4]:

| cut | how part 1's indices are chosen | conjectured | Johnson | unique |
|---|---|---:|---:|---:|
| draw order (not built) | the first half drawn: a uniform independent sample of 23 | 112 | 60.9 | 41.0 |
| **sorted (built)** | the 23 smallest of 46 | **71.1** [heuristic] | **50.0** [heuristic] | 39.9 [heuristic] |

Why the sorted cut is weaker: a cheating prover can make its committed words consistent on a region
of the domain where the smallest indices fall (a coset of relative size r, on which the restricted
code has rate ρ/r) and inconsistent elsewhere. Its success is about P[the 23 smallest of 46 fall in the
region] × (per-query pass rate in that region)^23; the worst r is 1/16 (conjectured), 1/4 (Johnson),
1/2 (unique). This is our rough argument, not a theorem (Q-P2.4).

**What a forged part 1 buys:** a 30-block lock on nullifiers named in the forged statement. A note's
nullifier is unknown to anyone but its owner until a part 1 reveals it, so only nullifiers already made
public can be targeted: those of a spend whose part 2 failed or expired. A griefer would then need
about 2^50 Keccak evaluations or more per lock (and to pay part 1's gas) to keep that note locked for
a minute. It never buys a spend: part 2 still needs the full proof.

**Proposals (founder's choice):** (a) keep the sorted cut and state its standalone bound as above; or
(b) cut in draw order: part 1's queries become a uniform sample, the standard analysis applies (60.9
Johnson), at **+10,183 B** per spend in total (more Merkle nodes repeated between the parts): part 1
84,056 B mean / 87,641 p99.9 (proof bytes), part 2 72,451 / 75,436 [model]; both still under 120,000 B
on Base, but part 1's signed size (about 88,300 B) leaves only 6,700 B under Arbitrum's 95,000 B. This
changes the verifier and the encoder (`verifyPart1/2`, `split_calldata_zk`): a contract change, not
done.

### 3.5 Reviewer scenarios → tests

`P` = `contracts/test/p2split/PrivatePoolV2Split.t.sol` (existing), `S` =
`contracts/test/p2split/P2SplitStateMachine.t.sol` (new), `D` = `P2SplitDifferential.t.sol`
(existing, 5,450 entries). Results: this PC, forge 1.4.4, `FOUNDRY_PROFILE=p2split` [measured].

| scenario | test(s) | result |
|---|---|---|
| part 1 valid, part 2 invalid | P `test_part2WithAnotherHalfOrStateIsRefused` (a bit flipped, another proof's half, another statement's half); D classes 100–111 (1,008 split-only mutations) | pass; D: 0 accepted (split record) |
| copied part 1 (front-run lock) | P `test_part1ReplayByAnotherSenderIsRefused` (`NotExecutor`; naming the copier changes `extHash`); S invariant (a copier sends part 1 in a quarter of calls) | pass |
| proof splicing across spends | P (d)–(h) forged state words, another proof's state, swapped nullifiers, changed commitment; S `test_splicingAcrossProofsOfTheSameSpend` (2 × 2 pairings, 1 lands); S invariant (part 2 with another fixture's state in a third of calls) | pass |
| part 2 never sent (DoS) | P `test_part2AfterExpiryAndTheLockBound` (lock ≤ 30 blocks, same proof never locks again, anyone clears, another proof then spends) | pass; bound in §4 |
| double spend on the same notes | P `test_doubleSpendDuringTheLockIsRefused`; S invariant (transfer and transferAgain spend the same notes: at most one lands) | pass |
| reorg between the parts | P `test_reorgOfPart1` | pass |
| expiry vs finalize race | P (last block lands, next refused); S `testFuzz_expiryVersusFinalizeRace` (blocks 0–60 after part 1: exactly one of part 2 and `clearExpired`) | see below |
| malicious relayer (censor / lock) | P `test_part2FromAnotherSenderIsRefused`, `test_part2AfterExpiryAndTheLockBound`; relayer unit tests (`split_mismatch`, `too_large`, …, split record) | pass; censorship is bounded by the lock, not prevented (§4) |
| cross-chain replay (chain id / p00l binding) | S `test_crossChainReplayOfPart1IsRefused` (chain id 8453), `test_chainChangeBetweenThePartsIsRefused` (chain id changed between the parts: `SplitStateMismatch`), `test_otherPoolSameChainIsRefused` (a twin p00l with the same root) | see below |
| nothing consumed or usable before part 2 | S `test_part1LeavesNothingSpendable` | see below |
| invariants over random sequences | S `invariant_splitStateMachine`: no late, foreign or spliced landing; no double spend; leaves only from landed part 2s; token balance = totals; nobody but the executor paid; a spent nullifier holds no lock | see below |

**Results [measured, 2026-12-07]:** `P2SplitStateMachineTest` **8 of 8 pass** (the fuzz 25 runs over
blocks 0–60 after part 1; the invariant 10 runs × 16 calls, 160 calls, every assertion held; the last
run logged 1 part 1 and 1 part 2 landed: the handler's coverage is thin, since each landing is a full
P2 verification, and a longer run belongs on a throwaway machine, `FOUNDRY_PROFILE=vm`).
`PrivatePoolV2SplitTest` re-run beside it: **14 of 14 pass**. Measured with them: part 1
8,671,328 / 8,626,902 transaction gas (transfer / withdrawal fixtures), part 2 4,375,184 / 4,554,691,
`clearExpired` 4,298 execution gas.

Two test-writing lessons, kept in the file's comments: under via-IR, `block.number` read after
`vm.roll` may be stale (`vm.getBlockNumber()` is used), and an external call in a call's arguments
consumes a pending `vm.prank` (the first invariant run landed nothing until that was fixed; the
`afterInvariant` log is there so a vacuous pass shows).

## 4. The 30-block window

**Why 30.** The size study chose K = 30 as "about a minute on Base" (2 s blocks): long enough for the
relayer to see part 1's receipt and land part 2 (two blocks at best) with margin for a retry, short
enough that a stuck lock costs the owner about a minute [sourced: size study §9]. Nothing in the
code ties it to a time; it is a block count.

| chain | `block.number` counts | 30 blocks | part 1 cost | to hold one note an hour today | proposed lock | an hour at the proposal |
|---|---|---:|---:|---:|---:|---:|
| Base / Base Sepolia | L2 blocks, 2 s | 60 s | $0.174 | $10.44 | 60 s | $10.44 |
| Arbitrum One / Sepolia | **L1's** block number (Arbitrum docs; the multichain design §2.5) [sourced]; many L2 blocks share one | ~360 s | $0.647 | $6.47 | 60 s | $38.80 |
| Ethereum / Sepolia | L1 blocks, 12 s | 360 s | $16.68 | $166.78 | 120 s | $500.33 |

[model: part 1 measured 8.69 M gas and ~80 kB (split record) at the snapshot prices; testnet ETH has
no price, so the testnet rows read as the mainnet ones.] A longer lock makes griefing **cheaper** per
hour: on Arbitrum the 30-block window gives a griefer six times the hold for the same part 1.

**Who can grief.** Only the executor the owner's proof names can send part 1 (§3.5). So a griefer is
a relayer the owner chose; each proof the owner hands it buys one lock at most; the owner's remedy is
to re-prove for another relayer after the lock (a tab proof: 0.2–3.4 s, §6). A third party can lock
only with a forged part 1 (§3.4: 2^50 work or more, and only on already-public nullifiers).

**Proposals (contract changes; for the founder):**
1. **Time, not blocks:** `until = block.timestamp + T_chain`, compared with `block.timestamp` in part 2
   and in `clearExpired`. `block.timestamp` is the L2's own time on Base and Arbitrum, so one T means
   the same on all three chains: T = 60 s on Base and Arbitrum, 120 s on Ethereum (part 2 needs its own
   inclusion in a public mempool). The multichain design's `lockBlocks` per chain (30 / 5 / 10) gets
   the same result for Base and Sepolia but leans on Arbitrum's L1 block cadence.
2. **Never past the deadline (F2):** `until = min(now + T_chain, deadline)`. Part 2 already refuses
   after `ExtData.deadline` (`_window`), so a lock beyond it only grieves; the owner, who signs the
   deadline into the proof, then bounds every lock it hands out.
3. **Release on the relayer's own failure:** let the executor clear its own entry before `until`
   (one extra branch in `clearExpired`), so an honest relayer that sees part 2 fail frees the note at
   once instead of waiting.
4. **Keep:** one lock per proof (`KeyUsed`), anyone may clear after expiry.

## 5. Alternatives to splitting

### 5.1 What the 131,072-byte limit is

| layer | limit | basis |
|---|---|---|
| Ethereum consensus | none in bytes; 2^24 = 16,777,216 gas a transaction (EIP-7825) and the EIP-7623 calldata floor (10 gas a token, 4 tokens a non-zero byte) bound it at about **418,905 B** of non-zero calldata | [code: local crates `revm-primitives` 20.2.1 `eip7825.rs:12` `TX_GAS_LIMIT_CAP = 16_777_216`; `alloy-eips` 1.8.3 `eip7623.rs` `TOTAL_COST_FLOOR_PER_TOKEN = 10`] |
| geth, op-geth txpool | `txMaxSize = 4 × txSlotSize = 4 × 32 KiB = 131,072` B, refused with `ErrOversizedData` | [sourced: size study §2, §8 and the multichain design §2.4]; the Base Sepolia probe's error text is that error's format [sourced: rehearsal addendum]. Re-reading the source through Tor today failed (the Go module proxy's storage refused the exit; ePrint behind Cloudflare) |
| reth txpool | `DEFAULT_MAX_TX_INPUT_BYTES`, 4 × 32 KiB | [sourced: multichain design §2.4]; reth is not published on crates.io (a placeholder only), not re-read |
| Arbitrum Nitro sequencer | `--execution.sequencer.max-tx-data-size`, default **95,000** B, checked against the whole signed transaction | [sourced: multichain design §2.4, Nitro `execution/gethexec/sequencer.go`, master and v3.12.0] |
| RPC | none found beyond the txpool's check | [sourced] |

So the limit is **policy**: mempool admission on Ethereum and Base, sequencer policy on Arbitrum. A
builder or sequencer could include a larger transaction sent to it privately, but nothing public
relays one, and Base's sequencer itself was not probed.

### 5.2 Size savings [model, from the size study §4–§6 unless marked]

| lever | saving on P2 | cost / effect on soundness |
|---|---:|---|
| Merkle caps (height 4) | **−4.5 kB worse** (multi-proofs already share the top) | none |
| final polynomial of 8 coefficients | 1.9 kB | none (same bound) |
| FRI arity 4 | 10.4 kB | prover's FRI is ours to write (Plonky3 0.4.3 folds by 2) |
| phase selectors computed by the verifier (AIR change) | 14.3 kB | none |
| 31-bit word packing (serialization) | 2.8 kB | unpacking gas |
| 26-byte digests | 7.2 kB | collision bound 104 classical; **not recommended** for a post-quantum layer |
| blowup 32, 36 queries + selectors + arity 4 (e2) | to 104 kB: **one transaction** | 100.5 Johnson on a 100.8 cap (0.3-bit margin) |
| draw-order cut (§3.4) | **+10.2 kB** | part 1 alone: standard analysis |
| hash-based recursion (a STARK that verifies the P2 proof, Keccak or Poseidon2 inside) | the wrapper proof could be one transaction in the 60–100 kB class [estimate, unmeasured] | prover cost: a recursive proof is far beyond a browser tab today; soundness is the composition's (both layers' bits) |
| aggregation by a relayer (one recursive proof for k spends) | amortises the ~140 kB over k | needs recursion as above; the relayer never needs witnesses |
| BN254 or any discrete-log wrapper | **excluded** | breaks the layer's reason to exist |

The narrower AIR (fewer columns, more rows) remains the largest single lever (rows are 62 % of the
proof), but it is an AIR redesign [sourced: size study §6].

## 6. Benchmarks, P1 vs P2, this PC [measured unless marked]

This PC: 12 threads, 16 GB, shared with other agents (load average about 5 during the runs); the
prover runs on one thread. `p2bench` proves a fresh transfer each run (fresh randomness and
transcript), checks the first with the Rust verifier, and cuts each proof as the relayer does.

| | P2 (16×, 46 q, 20 grinding) | P1′ (16×, 86 q, 22 grinding) |
|---|---:|---:|
| runs | 100 | 60 |
| prove time median / p95 / max (min) | **589 / 2,262 / 3,391 ms** (208) | **1,747 / 5,437 / 10,962 ms** (202) |
| peak RSS of the bench process | 16.8 MB | 17.6 MB |
| proof bytes mean (min / p99 / max) | 144,061 (139,337 / 147,801 / 148,321) | 240,294 (232,593 / 244,237 / 244,629) |
| split part 1 / part 2 bytes, mean (max) | 78,576 (83,761) / 67,406 (71,712) | in two: 126,694 / 115,551, over the limit: **three parts** [model, §2] |
| gas per part (forge, fixtures, transaction gas) | part 1 8,671,328 (transfer) / 8,626,902 (withdrawal); part 2 4,375,184 / 4,554,691 | [model] 19.0 M in three parts |
| gas per part, tab-made proofs | 8.69 M / 4.17 M mean [sourced: split record, 8 spends] | |
| a failed or expired spend | the relayer's part 1: 8.69 M gas, **$0.174** on Base; `clearExpired` 4,298 execution gas (anyone, refunds the locks' storage) | [model] part 1 of three, about $0.15 |
| time to finality, Base, two parts | [model] two L2 blocks at best (**≈ 4 s** to the unsafe head) plus the relayer's receipt wait; L1 finality as any Base transaction. Local page run: 28 s for 15 relayed transactions against 22 s in one transaction [sourced: split record] | three blocks at best (≈ 6 s) |

The tail of the prove time is grinding: the number of witnesses tried is geometric (mean 2^20 for P2,
2^22 for P1′), so p95 and max are 4–6× the median. P1′ is 3.0× P2 at the median.

**Headless Firefox (the app's path).** Not re-run here: it needs the via-IR verifier build and the
P2 WASM build, which this PC's memory budget did not allow beside another agent's build. Today's
earlier run on this PC [sourced: split record]: `POOL_PARAMS=p2 web/app/run-pool.sh` page 51 of 51,
Firefox peak 448 MiB, tab proofs 0.4–2.0 s, part sizes ≤ 82,520 B signed.

**Android: to measure.** Procedure: (1) build the P2 pool module (`POOL_PARAMS=p2
crates/p00r-pool-wasm/build.sh`) and serve `web/app` from this PC on the LAN; (2) on each phone (two
phones and the tablet), Firefox and Chrome, open the app on the local anvil config with
`?bench=1`-style repeated transfers, or run `scripts/pq13/wasm-prove-bench.mjs`'s page in the
browser, 30 proofs each, screen on, charger off and on; (3) record median / p95 / max prove time,
the tab's peak memory (`about:memory` or Chrome's task manager), battery temperature, and failures;
(4) report per device with the build hash. Earlier phone-class runs measured P2 at about 2.6× this PC
[sourced: rehearsal]; that ratio is a planning figure, not a measurement of these phones.

## 7. The matrix: four properties kept apart

`SECURITY-pq-matrix-v0.1.md` now has a §0 that separates (1) proof soundness, (2) note
confidentiality, (3) spending authorization and (4) settlement security, and states P2 as "an
estimated 101.5 bits of classical soundness under the Johnson-bound analysis, conditional on
validating its applicability to our construction" (62.0 proven under unique decoding). The
"roughly half against a quantum search" reading is removed there (§2.3 above).

## 8. Questions for the cryptographer

Added to the letter draft as Q-P2.1 to Q-P2.7 (`DRAFT-letter-cryptographer-v0.1.md`).

## 9. Recommendation

**Keep P2, improve it; plan P3; do not move real value on the 101.5 figure until the cryptographer
answers Q-P2.1.**

- Keep: the construction is standard (DEEP-ALI, batched FRI, Keccak Fiat–Shamir), the split adds no
  soundness loss for the spend (§3.2–3.3, tests §3.5), and the proven 62.0 bits plus a conditional
  101.5 is an honest position for a test network.
- Improve (contract changes, for the founder): the time-based lock capped by the deadline and the
  executor's early release (§4); optionally the draw-order cut (§3.4, +10.2 kB); state part 1's
  standalone bound in the docs either way.
- Plan: if the answer confirms the Johnson reading, P3 (degree-6 extension, 128.6 Johnson bits, two
  parts, about the same gas) is the next target; if it refuses it, U100 or P1′ (three parts, 100.5
  unique-decoding bits, 19 M gas, $0.46) is the fallback that rests on unique decoding alone.
- Investigate, not adopt: affine combiners (arXiv 2611.15128) and the 2026 capacity results could
  raise the proven figure without bigger proofs; their concrete constants for an extension-field
  batch are the question.

## Sources

- Code at `255aa7c9`: `crates/p00r-stark/src/{lib,challenger,pcs,zk,calldata}.rs`;
  `crates/p00r-pool-stark/src/config.rs`; `contracts/src/stark/{StarkVerifier5,BabyBear5,BabyBear4}.sol`;
  `contracts/src/private/v2/{PrivatePoolV2,PrivatePoolV2Split}.sol`; Plonky3 0.4.3-succinct `p3-fri`
  (`verifier.rs`, `two_adic_pcs.rs`) and `p3-baby-bear` (`extension.rs`) from the local cargo registry.
- Records: [P2 split](records/RECORD-p2-split-2026-12-07.md), [P2 verifier](records/RECORD-p2-verifier-2026-12-06.md),
  [size study](MODEL-p2-tx-size-v0.1.md), [multichain design](DESIGN-multichain-p00ls-v0.1.md),
  [audit R3](records/AUDIT-ethskills-r3-2026-12-07.md), [the matrix](SECURITY-pq-matrix-v0.1.md).
- Papers [knowledge unless marked]: Ben-Sasson, Carmon, Ishai, Kopparty, Saraf, "Proximity gaps for
  Reed–Solomon codes" (FOCS 2020; ePrint 2020/654); StarkWare, "ethSTARK documentation" v1.2 (ePrint
  2021/582); Haböck, "A summary on the FRI low degree test" (ePrint 2022/1216); Ben-Sasson, Goldberg,
  Kopparty, Saraf, "DEEP-FRI" (ITCS 2020; ePrint 2019/336); Block, Garreta, Katz, Thaler, Tiwari,
  Zając, "Fiat–Shamir security of FRI and related SNARKs" (ASIACRYPT 2023; ePrint 2023/1071); Chiesa,
  Manohar, Spooner, "Succinct arguments in the quantum random oracle model" (TCC 2019; ePrint 2019/834);
  Haböck, Al Kindi, ePrint 2024/1037. Abstracts read through Tor today [sourced]: Kambiré, arXiv
  2604.09724; Brakensiek, Chen, Putterman, Zhang, Zheng, arXiv 2609.08005; Jeronimo, arXiv 2609.05870;
  Harsha, Kumar, Saptharishi, arXiv 2610.08610; Chiesa, Weissenberg, Yogev, Zheng, arXiv 2611.15128.
