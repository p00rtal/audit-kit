# A letter to a cryptographer

**Public text, 2026-12-07.** This is the letter I am sending to cryptographers about p00rtal's
post-quantum choices, published with the audit kit so that anyone can read the questions we asked
and check our reasoning. Most questions concern the STARK verifier this kit covers (questions 2–4,
N2–N4 and Q-P2.1 to Q-P2.7); the others are here so the letter is complete. It cites documents of
the p00rtal repository; the ones in scope are in this kit's `docs/`, the others (`RESEARCH-…`,
`ROADMAP-…`) are not part of the kit. Stage: the proof of concept runs on test networks only and
holds nothing of value. Nothing in it is audited.

How to answer or report: to be filled by the founder.

---

Hello,

I'm 0xoucan. I'm building p00rtal, a peer-to-peer bridge to shielded ZEC: Zcash (Ironwood, NU7)
on one side, Ethereum L1, Base and Arbitrum on the other. It runs only on test networks today. Before
anything of value touches it, I want an expert to look at a few cryptographic choices I made
myself. I'd rather hear "this is wrong" now than later.

There are six questions. Each points to a short record with the details and the numbers.

**1. Our burn address under ZIP 2005 (quantum recoverability).**
Burned notes go to an address whose keys `ak`, `nk` and `rivk` are all Pallas hash-to-curve
outputs, so no one knows `ask` today. That is only discrete-log hard, so a quantum attacker could spend
every burned note at once. My reading of ZIP 2005: once Zcash accepts only Recovery Protocol spends,
spending needs a hash derivation of the keys, and ours have no preimage, so the burned notes become
unspendable by anyone. Is that reading right? Should we instead re-key the burn through the `qsk`
branch, with `qk = Hash("p00rtal-burn-v2")`? And what do you see as the risk in the window before
Zcash makes that switch?
(Details: `an internal record` §6.)

**2. STARK parameters: conjectured or provable security.**
Our dispute verifier and our private pool use a STARK over BabyBear with its degree-4 extension,
Keccak-256 Merkle trees and transcript, FRI arity 2, blowup 16, 21 queries and 16 grinding bits.
That is about 100 bits under the usual conjecture, but only 53 provable bits (Johnson bound) and 35
under unique decoding. Getting 100 provable bits needs the degree-5 extension and about 88 queries,
roughly 4.2× the proof size: about $0.50–1.35 per dispute on Base instead of $0.12–0.32. Is
conjectured security a defensible choice for a beta that holds small amounts? Which target would you
set before real value, and would you trust the newer list-decoding results to get there more cheaply?
(Details: `docs/records/RECORD-pq9-stark-verifier-2026-12-04.md` §2 and §5.)

**3. Two changes to the transcript of the prover library we start from.**
We use Plonky3 0.4.3's FRI with our own transcript, which has two changes. First, the claimed
out-of-domain evaluations are observed before the batching challenge is drawn; without this, we
believe a prover can forge openings. Second, a header with the AIR's id, the parameters and the public
values is observed first. Are these changes correct and sufficient? Is anything else in the
Fiat–Shamir transcript missing?
(Details: the PQ9 record, §3.)

**4. Zero knowledge of the pool's proofs.**
A pool proof must not reveal which notes are spent, the asset or the amounts. We pad the trace with
64 uniformly random rows and gate every constraint on the scheduled rows. With that, an observer of
the trace openings no longer recovers the spent commitments or the asset; without it, they did. The
quotient chunks were opened unmasked at first. We then added masking: the quotient is split into 16
chunks, each committed as q_i + V_i·r_i with Σ r_i/c_i = 0, plus a 4-column randomizer opened only at
the out-of-domain point, following Haböck and Al Kindi (ePrint 2024/1037, §4.2). The trace and quotient
Merkle leaves are salted, following Ben-Sasson, Chiesa and Spooner (TCC 2016-B, §6); FRI's trees are
not. Our attacks found nothing either before or after the change (0 of 16 commitments recovered,
linking tests near chance), so what this adds is a simulator argument rather than the fix for a leak
we could show. The parameters are unchanged, and we estimate the soundness cost at under 0.1 bit.
We'd value your view on:
(a) whether the simulator holds and carries over through Fiat–Shamir;
(b) whether 64 random blinding rows can stand in for Z_H·r, including at the row boundaries;
(c) whether a masked chunk reveals only one relation per point, even at a query inside its own coset;
(d) whether FRI's trees can stay unsalted;
(e) whether one randomizer is enough, or several random codewords are needed;
(f) whether salts from a Keccak PRF (about 124 bits) are enough;
(g) whether the soundness cost is really under 0.1 bit, with no extra freedom for a cheating prover.
(Details: `docs/records/RECORD-pq13-stark-pool-contracts-2026-12-04.md`, privacy section, and
`docs/records/RECORD-pq13-zk-masking-2026-12-04.md` §9.)

**5. Hybrid post-quantum encryption of notes and sealed boxes.**
Note encryption and our sealed boxes combine X25519 with ML-KEM-768. Would you review the combiner, the
domain separation, and how the recipient tests trial decryptions during the wallet's scan?
(Details: `an internal record`, PQ1 and PQ11.)

**6. Three smaller readings we'd like checked.**
(a) *Lane P under a discrete-log break.* Our payment proof (Lane P) shows that a Zcash note paid a
fill's receiver. Our reading: someone who can take discrete logs on Pallas need not forge the proof;
they can open their own real note commitment to the receiver and value through the `rcm` trapdoor and
prove that opening honestly, with Halo2 or a STARK alike. So a STARK over the same statement would buy
no quantum soundness while Zcash's notes are on Pallas. Is that right?
(b) *Salt reuse.* To give each fill's receiver a one-time hash-based key (WOTS+, Keccak) without
changing our circuits, we commit the key inside the receiver leaf's existing salt:
`salt = H(wots_pk ‖ r)`, with r 32 random bytes. Does that weaken the leaf's hiding?
(c) *The burn key's preimage.* If we re-key the burn through ZIP 2005's `qsk` branch, we plan to take
`qk` from a separate, domain-separated hash, never from ZIP 2005's own `qk` derivation applied to a
public string (which would make that string the spending preimage). Is "no known preimage under ZIP
2005's derivation" the right condition, and is it enough?
(Details: `an internal record` §2, §6 and §8.)

We would like the generated on-chain verifier audited too, but that is a separate engagement. If you
know someone for it, I'd be glad of a name.

**Added 2026-12-07, after a post-quantum review of our own code** (the first is already fixed and deployed on our private testnet, and I would value a check of the fix):

- **N1. The note-encryption key derivation (P0-1).** Is the attack right? Is `x_sk = H("X25519k", ivk)`
  with the ML-KEM seed `H("MLKEMkg", ivk)` enough, or should both come from a seed `ivk` is not
  derived from?
- **N2. Quantum soundness of our Fiat–Shamir STARK.** What does the quantum random-oracle model give
  for blowup 16, 21 (or P2's 46) queries and 16 (20) grinding bits? Is "about half the classical bits"
  the right reading, and what target would you set before real value?
- **N3. Knowledge soundness of the spend.** Is a FRI-based STARK proving knowledge of `sk` with
  `pk = Poseidon2(sk)` a sound post-quantum spend authorization (extraction in the quantum random-oracle
  model), and is the degree-4 extension's challenge space (about 124 bits) enough against a quantum search?
- **N4. Poseidon2 width 24 over BabyBear** as a commitment and nullifier hash with 8-element digests:
  any concern at these parameters, classical or quantum?
- **N5. A hash-based signature for releases** (d3): SLH-DSA-128s or LMS for an offline key that signs
  rarely?
- **N6. The Lane P ceiling.** Beyond letter question 6(a): does any receiver-side check (D2's signed
  confirmations) give a sound fallback once Pallas falls, or is "as sound as Zcash" the end?
- **N7. One seed, two key trees.** The same 24 words derive a secp256k1 key (BIP-44, last two levels
  non-hardened) and the p00l's keys (ZIP 32 registered, BLAKE2b). Given one recovered secp256k1 private
  key, is there any path to the seed or to the p00l branch?

One more, on the soundness parameters: we built a degree-5 build at 46 queries and 20 grinding bits that reads 101.5 bits under the Johnson reading for our 256-row pool trace (classical). If question 2's answer is that the Johnson reading does not hold for batched FRI with DEEP, we fall back to 88 queries under unique decoding (100.3 bits, two transactions).

**Added 2026-12-07, after a review of P2 and of how we send its proof in two transactions** (details:
`docs/REVIEW-p2-soundness-and-split-v0.1.md`; our script reproduces every number below):

- **Q-P2.1. Does the Johnson-regime bound apply to our batched FRI as built?** We batch 593 columns
  (393 opened at ζ, 115 at ζg, 85 quotient-round columns: 16 masked chunks q_i + V_i·r_i and a
  randomizer opened only at ζ) into one DEEP quotient with **powers of one α** over F_p[x]/(x^5 − 2),
  then FRI with arity 2, blowup 16, 46 queries, 20 grinding bits, \|D\| = 4,096. We take BCIKS20's
  Johnson-regime correlated agreement for curves of degree L − 1 and Haböck's batched-FRI summary
  (ePrint 2022/1216): (L−1)(m+½)^7\|D\|²/(3ρ^{3/2}\|F\|) for batching, (2m+1)(\|D\|+1)n/(√ρ\|F\|) for
  folding, (√ρ(1+1/2m))^q·2^−g for queries, m = 3: 101.5 bits, the batching term (2^−104.3) binding.
  Is that the right composition for two opening points, the masked quotient and the randomizer? Is
  anything missing (the DEEP and ALI terms with list size 14, which we estimate at 2^−135 or below)?
- **Q-P2.2. The 2026 capacity results.** Jeronimo (arXiv 2609.05870) and Brakensiek–Chen–Putterman–
  Zhang–Zheng (arXiv 2609.08005) reach list decoding and correlated agreement near capacity over
  **prime** fields; Kambiré (arXiv 2604.09724) shows proximity gaps **fail** O(1/log n) below capacity
  for some RS codes over prime fields. Our code is over BabyBear but the batching and folding
  challenges live in a degree-5 extension. Do any of these give concrete, better bounds for us, and
  does the failure result touch blowup 16 at \|D\| = 4,096?
- **Q-P2.3. Choosing m.** m = 3 and m = 4 give the same 101.5 at 46 queries; m = 4 reaches 100.0 at 44.
  Is choosing m after the fact legitimate, or must it be fixed with the parameters?
- **Q-P2.4. Part 1 alone.** We send the proof in two transactions: part 1 checks the out-of-domain
  identity, grinding and the **lowest half of the sorted distinct query indices**; part 2, later, the
  upper half against a hash of part 1's verifier state (including the transcript state after
  grinding, from which part 2 redraws the indices). Part 1 alone only locks the spent nullifiers for
  30 blocks. Our rough argument says the sorted cut lets a cheating prover concentrate its agreement
  at low indices: about 50 Johnson bits for part 1 alone against 60.9 for a uniform half. Is the
  argument right, and is the union of the two parts exactly the one-transaction soundness (we believe
  so: one transcript, one draw, every index opened once)?
- **Q-P2.5. Affine combiners.** Would batching with f + (α + βx)g (Chiesa–Weissenberg–Yogev–Zheng,
  arXiv 2611.15128) or with independent coefficients per column (our model: the batching cap rises
  from 104.3 to 113.5 bits) be worth its verifier cost, against moving to a degree-6 extension
  (x^6 − 22; our model: 128.6 Johnson bits at blowup 32, 46 queries, 24 grinding bits)?
- **Q-P2.6. Quantum soundness, without halving.** We no longer publish "about half the classical
  bits". Given Chiesa–Manohar–Spooner's QROM bound for BCS arguments (error about O(t²·ε + t³/2^λ)
  for t quantum queries), what statement, if any, should we make for P2 (or P3), and what target would
  you set before real value?
- **Q-P2.7. Our public sentence.** We plan to say: "62 bits of classical soundness proven under unique
  decoding, and an estimated 101.5 bits under the Johnson-bound analysis, conditional on validating its
  applicability to our construction." Is that accurate, and would you phrase it differently?

Thank you for reading. I can send the records, run any measurement you want on our side, or set up a
call.

0xoucan
