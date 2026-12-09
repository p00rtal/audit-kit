# R-3: the P2 STARK verifier (AI pre-audit hygiene)

An independent AI review of the configuration-P2 on-chain verifier. This is pre-audit hygiene, not a
professional audit. It does not show that the verifier is secure.

## Scope

- Commit: `71d1d373` (local only).
- `contracts/src/stark/BabyBear5.sol`: the degree-5 extension `x^5 - 2`, with mul, sub, add,
  inverse through the Frobenius constants, and reduction.
- `contracts/src/stark/StarkVerifier5.sol`: FRI with DEEP, the Merkle multi-proofs, the Fiat–Shamir
  transcript, grinding, the lazy-sum lane bounds, query sampling, and domain and coset handling.
- `contracts/src/stark/PoolStarkVerifierP2.sol` (generated): the constraint program's data contract,
  how it is deployed and read, and `verifyTransact`.
- The Rust reference, for comparison: `crates/p00r-stark` (feature `ext5`: `challenger.rs`, `lib.rs`,
  `pcs.rs`, `hash.rs`, `zk.rs`, `calldata.rs`, `multiproof.rs`) and `crates/p00r-pool-stark` (feature
  `params-p2`: `config.rs`, `air.rs` height pinning, `prover.rs` verify, `bin/verdiff.rs`).
- Context: `contracts/test/stark/*`, `an internal record` §4, `contracts/README.md`.
- Not read: `an internal record`, other `an internal record`, earlier audits.

## Method

1. I read every in-scope Solidity line and the Rust verifier path (transcript, PCS wrapper, zk
   verifier, calldata reader, multi-proof). I compared them step by step: the absorb and squeeze
   order, the alpha-power order of the reduced opening, the fold formula, the leaf layout, and the
   shape and length checks.
2. I fetched the ethskills audit skill (`ethskills.com/audit/SKILL.md`) and followed its method. Its
   checklists are pinned at other URLs. The brief allowed no other network, so I did not fetch them.
   I applied their headings from the skill index: general, precision-math, assembly, DoS/gas.
3. I checked the field constants independently in Python: `Z = 2^((p-1)/5)` and its powers equal
   `Z1..Z4`, `Z^5 = 1`, 2 is not a 5th power (so `x^5 - 2` is irreducible), `G27` has order exactly
   2^27, and 31 is a generator.
4. I decoded the 21,121-byte constraint-program blob of `PoolStarkVerifierP2` in Python. It has
   2,991 records (1,924 fused) and ends exactly at byte 18,803. Every operand reads a slot that was
   written before it. Every `fmulb` second operand is a base slot (a public value or a constant).
   The 669 output selectors are all < 3,805. All 245 constants are < p. No bytes trail.
5. I wrote the PoC forge tests in a scratch copy, with a `poc` profile that compiles only
   `test/poc` and what it imports. They ran through `ops/forge-slot.sh forge test --match-path
   'test/poc/*' -j2`. The compile took 19 s and free memory stayed above 11.9 GB. I ran no cargo:
   another cargo was running, and the honest-proof differential already covers Rust-versus-Solidity
   agreement.

Scratch copy: `ops/audit-p2.5Lmz` (`contracts/test/poc/`,
`py/field.py`, `py/blob.py`, `run1.log`, `run2.log`).

## Findings

No critical, high or medium finding. I found no transcript value left unabsorbed, no missing range
check on a field word, and no out-of-bounds read, Merkle or FRI-fold mistake, DEEP or
quotient-recombination mismatch, or divergence from the Rust verifier.

| id | severity | where | summary |
|---|---|---|---|
| I-1 | Informational (low if a third party integrates `verify`) | `StarkVerifier5.sol:144-153`, `:193-194`; `PoolStarkVerifierP2.sol:47` | `verify` and `verifyAndLog` accept any height 1..8 on the P2 verifier; only `verifyTransact` pins 8 |
| I-2 | Informational | `StarkVerifier5.sol:208`, `:541-697` | a forged proof is refused only after about 99.9 % of an honest verification's gas (a griefing cost for any sponsor or relayer) |
| I-3 | Informational | `StarkVerifier5.sol:582`, `:670-672`, `:764` | Merkle leaves and inner nodes share keccak256 with no domain tag; harmless at fixed depth and today's leaf lengths |
| I-4 | Informational | `BabyBear5.sol:65-81`, `:147-150` | `sub` silently assumes canonical inputs; `frobenius(k)` maps k outside 1..4 to phi^4 |
| I-5 | Informational | `StarkVerifier5.sol:150-153` | the proof bytes are not unique per statement; `ProofVerified.proofHash` is not an identifier |

### I-1: `verify` does not pin the trace height on `PoolStarkVerifierP2`

- **Where:** `StarkVerifier5.verify` / `verifyAndLog` (`StarkVerifier5.sol:144-153`) accept
  `1 <= n <= MAX_DEGREE_BITS` (`:193-194`). `PoolStarkVerifierP2` passes `DEGREE_BITS = 8` as
  `maxDegreeBits` (`PoolStarkVerifierP2.sol:47`), so n = 1..8 pass the shape gate. Only
  `verifyTransact` (`:55-59`) pins n = 8.
- **Attack / impact:** The transact AIR forces at least H + 1 = 65 rows (`air.rs:36`, `:282`), so
  n = 7 (128 rows) is a satisfiable shape. A 128-row proof has 64 blinding rows. P2's
  zero-knowledge count needs 2 × (46 + 2 × 5) = 112 (`zk.rs:246`). Soundness is unchanged: it is the
  same statement with the same queries, blowup and grinding. But a consumer that calls `verify`
  instead of `verifyTransact` accepts proofs whose openings may leak trace information. Only the
  prover can make such a proof, and it hurts only that prover's own privacy. That is why this is
  informational. `PrivatePoolV2` calls `verifyTransact` (`PrivatePoolV2.sol:298`), and the Rust
  verifiers pin the height (`prover.rs:389`, `:411`; `verdiff.rs:344`). The NatSpec documents it
  (R-C-I1).
- **PoC:** `test/poc/P2AuditPoC.t.sol::test_poc_E_verifyDoesNotPinHeight`, **PASS**. With the degree
  byte set to 7, `verify` gets past the shape gate and reverts later with `OodEvaluationMismatch`
  (`0x111e430e`). `verifyTransact` refuses it with `InvalidProofShape`.
- **Fix:** In the generator, override `verify` and `verifyAndLog` in `PoolStarkVerifierP2` (or add a
  `MIN_DEGREE_BITS` immutable to `StarkVerifier5`) so every entry point pins n = `DEGREE_BITS`.

### I-2: late refusal costs almost a full verification

- **Where:** Every Merkle and FRI check runs in `_queries` / `_fold` (`StarkVerifier5.sol:541-697`),
  after the transcript, the OOD check and the exact-length check (`:208`). This is inherent to a
  STARK verifier.
- **Impact:** A proof with one wrong byte in its last FRI round is refused for 9,242,428 gas. An
  honest proof costs 9,251,084. Anyone who pays for someone else's `verifyTransact` (a relayer, a
  sponsor, a paymaster) can be griefed for about 9.2 M gas per bad proof. A user who pays their own
  gas is not affected.
- **PoC:** `P2AuditPoC.t.sol::test_poc_F_lateRejectionGas`, **PASS**. The refusal is
  `FriFoldMismatch` (`0x60b8d8dd`) at 99.9 % of the honest gas.
- **Fix:** No change to the verifier. Any relayer or sponsor design must either have the submitter
  bond the gas or simulate before sponsoring.

### I-3: no domain separation between leaves and inner nodes

- **Where:** Input leaves are `keccak256(row || salt)`: 1,588 B for the trace and 356 B for the
  quotient round (`:582`). FRI leaves are `keccak256(e0 || e1)`, 40 B (`:670-672`). Inner nodes are
  `keccak256(left || right)`, 64 B (`:764`). The Rust hasher is the same (`hash.rs`).
- **Impact:** None today. The depth is fixed by the transcript (`logMax`, `logMax - 1 - i`), so a
  node can never stand in for a leaf. A second opening of one position would need a keccak
  collision on the path. No leaf has the 64-byte length of an inner node. The roadmap's degree-8
  extension option (§4.1) would make a FRI pair exactly 64 bytes, the length of an inner node. That
  would still be harmless at fixed depth, but it removes a margin.
- **PoC:** none. It is a design note with no attack at this commit.
- **Fix (optional, both sides together):** prefix leaves with a tag byte, or keep the fixed-depth
  invariant documented beside `_mroot`.

### I-4: `BabyBear5` library preconditions

- **Where:** `sub` computes `sub(P, b_i)` (`BabyBear5.sol:70-78`). A coefficient `b_i >= p` wraps
  mod 2^256, and 2^256 mod p != 0, so the result is wrong rather than reverting. `add`, `mul` and
  `mulBase` do reduce 32-bit non-canonical coefficients correctly. `frobenius(a, k)` returns phi^4
  for any k outside 1..4 (`:148-150`).
- **Impact:** None at this commit. Every `sub` in `StarkVerifier5` and in the generated `fsub` gets
  canonical operands. The opened values, final value and FRI siblings are checked by `isCanonical`
  (`:270`, `:368`, `:657`). Challenges are reduced mod p. Row sums come out of
  `_dotRow`/`_lazySum` reduced. Public values are checked < p (`:226`). The program constants are
  < p (blob decode). `frobenius` is only called with k in {1, 2}.
- **PoC:** `test/poc/BabyBear5Hygiene.t.sol::test_poc_I4_subNeedsCanonicalInputs` and
  `::test_poc_I4_frobeniusOutOfRangeK`, both **PASS**. They pin the behaviour: `sub(5, p + 3)` is not
  `2`, and `frobenius(a, 0) == frobenius(a, 5) == frobenius(a, 4)`.
- **Fix:** Add `@dev` preconditions ("canonical inputs only", "k in 1..4"). Optionally make
  `frobenius` revert outside 1..4.

### I-5: proof bytes are malleable by the prover; `proofHash` is not an identifier

- **Where:** `verifyAndLog` emits `keccak256(proof)` (`StarkVerifier5.sol:152`).
- **Impact:** The same statement has many valid proofs. Fresh zk randomness gives a new proof each
  time, and the prover may commit row or salt words as `v + p` (by design, R-C-L1). A third party
  cannot change an accepted proof. A different grinding witness changes the query indices. Any
  other byte changes a root, a leaf or the exact length (PoC D below, and the repository's
  differential and flip tests). The pool binds by its nullifiers, not by proof hashes. A consumer
  must not use `proofHash` for replay protection.
- **PoC:** none beyond D. It is a note for integrators.
- **Fix:** One NatSpec line on `ProofVerified`.

## PoC results

Run: `FOUNDRY_PROFILE=poc ops/forge-slot.sh forge test --match-path 'test/poc/*' -j2 -vv` in
`ops/audit-p2.5Lmz/contracts`. **10 passed, 0 failed.**

| test | what it tries | result |
|---|---|---|
| `test_poc_C_nonCanonicalHeaderWordsRefused` | `v + p` in an OOD value at zeta, at zeta·g, in the quotient round, in the final value and in the grinding witness | all refused with `NonCanonical` (no aliasing into the transcript) |
| `test_poc_D_lengthIsExact` | one byte more, one byte less, 20 zero bytes appended, on 3 honest proofs | all refused with `InvalidProofShape` |
| `test_poc_E_verifyDoesNotPinHeight` | degree byte 7 through `verify` and through `verifyTransact` | I-1: `verify` reaches the OOD check; `verifyTransact` refuses the shape |
| `test_poc_F_lateRejectionGas` | last byte flipped | I-2: refused at 9,242,428 gas vs 9,251,084 honest |
| `test_poc_A_dotRowWorstCaseLanes` | `_dotRow` with every row word `0xffffffff` and every power coefficient p − 1, at 393 and 1,024 columns | equals the per-term reduced sum; no lane carry |
| `testFuzz_poc_A_dotRow` (512 runs) | random 32-bit row words (including ≥ p), random powers, 1..256 columns | equals the reference |
| `test_poc_B_lazySumWorstCaseLanes` | `_lazySum` over 600 terms (P2 uses 593) with every y coefficient `0xffffffff`, pw = a = all p − 1 | sum and next power equal the reduced reference |
| `testFuzz_poc_G_inverse` (512 runs) | `a · inv(a) = 1` | holds |
| `test_poc_I4_subNeedsCanonicalInputs`, `test_poc_I4_frobeniusOutOfRangeK` | I-4 preconditions | behaviour pinned as described |

## Checked and fine

- **Transcript (vs `challenger.rs`, `calldata.rs::replay`, `zk.rs::verify_zk_mmcs`).** The order
  matches Rust: domain `keccak256("p00r-stark/v1")`; header (AIR id, log blowup, queries, pow bits,
  n, #public values, each public value, as 4-byte words); trace root → alpha (5 squeezes);
  quotient root → zeta; every claimed value in `ObservingPcs` order (read columns at zeta, at
  zeta·g, other columns at zeta, quotient round) → `pcsAlpha`; each FRI root → beta; final value;
  witness; `sample_bits(POW_BITS) == 0`; then 46 × `sample_bits(n + 4)`. Every proof byte that
  shapes a challenge is absorbed before that challenge. The claimed values are absorbed before the
  batching challenge (the `p3-fri` 0.4.3 gap that `pcs.rs` closes). `v mod p` from 256 bits is
  < 2^-224 from uniform. `sample_bits` is the low k bits on both sides with no bias. The transcript
  buffer (`cap`) bounds every pending write, including the 28-byte overshoot of `_tU32`.
- **Range checks.** Public values < p and count = 58 (`:185`, `:226`). Every opened value
  (`isCanonical`, which also rejects anything above bit 159) (`:270`). Final value and witness
  (`:368`). FRI sibling values (`:657`). Row and salt words are only hashed and reduced, by design
  (R-C-L1), the same as `read_calldata_zk`. The degree byte is pinned to 8 in `verifyTransact`.
- **Calldata parsing.** The header length is checked before anything is read (`:202`). The exact
  total length is checked once the indices fix it (`:208`), before any row is read.
  `_proofLength`'s count of `2|S_{L+1}| - |S_L|` per level matches what `_mroot` and `_fold` read,
  and matches `multiproof.rs::count`. Reads past a field (`_opened`'s 32-byte load, `_dotRow`'s
  8-word loads) use only the bytes inside the field. A proof cannot be shortened or extended
  (PoC D).
- **Query handling.** Indices are sorted and deduplicated by insertion (`:382-400`). Duplicates are
  checked once, the same as in Rust (`lay.unique`), and fall inside the conjectured-bits accounting.
  The `mcopy` stays inside the `NUM_QUERIES × 32` buffer.
- **Merkle multi-proofs.** Level-by-level in-place reduction with the direction from `j & 1`. A pair
  is detected only for an even `j` followed by `j + 1`. The depth is fixed by the transcript, and
  the leaf index is bound by the path. It matches `multiproof.rs` (`sent_nodes` order: level 0
  first, ascending).
- **FRI folding.** `x = g_{logMax}^{rev(index)}` via `gens[t+1]` per bit (`_xOf`). The pair points
  are `x0 = xx` (even) or `-xx` (odd); `x1 - x0 = ∓2xx`. The next layer's point is `xx^2`
  (`rev_h(2j) = rev_{h-1}(j)`). The formula `e0 + (beta - x0)(e1 - e0)/(x1 - x0)` equals
  `read_calldata_zk`'s and `p3-fri`'s. There are n rounds, with tree depth `logMax - 1 - i` and the
  root checked each round. Every surviving value is compared with the final constant. The FRI leaf
  is the 40 bytes of `e0 || e1`, as `fri_leaf`. In-place rewriting of `fe`/`mt` never overtakes the
  entry being read.
- **DEEP / reduced opening.** The alpha powers follow `p3-fri`'s per-matrix, per-point, per-column
  order (`[0,R)` at zeta, `[R,2R)` at zeta·g, then `[2R, W+R+qw)`). They match the committed column
  order (`TraceSplit::order`) and the calldata order. `ro = (A+B+Q - c1)/(x - zeta) + (alpha^R A -
  c2)/(x - zeta·g)` with `x = 31 · xf` (the LDE coset), while FRI folds over the subgroup points,
  as `p3-fri` does. The randomizer is in the batch at zeta only.
- **OOD check.** The selectors (`Z_H/(zeta-1)`, `Z_H/(zeta - g^-1)`, `zeta - g^-1`) match
  `selectors_at_point` for a shift-1 trace domain. The check is `folded == Q(zeta) · Z_H(zeta)` with
  `Z_H != 0`, equivalent to Rust's `acc · inv_zeroifier == quotient`. The masked-chunk recombination
  (`_quotientAtZeta`) matches `zk.rs::quotient_at`: shifts `31 · w_Q^j`, `m = 2^(n-1)`,
  `V_j(zeta) = u·w^-j - 1`, and denominator `∏_{k=1}^{C-1}(w^k - 1) = (-1)^(C-1) C`. I checked the
  prefix and suffix products by hand. The chunk value is `Σ_e x^e q_{i,e}`, the same as Rust's
  `monomial(e)`.
- **Field arithmetic.** The `x^5 - 2` product formula; `inv` as `c = φ φ² φ³ φ⁴`,
  `N = (a·c)_0`, `a^-1 = c/N`; `invBase` (exponent `0x77ffffff`, 31 bits); `mulMonomial`;
  `twoAdicGenerator`; Z constants (Python); fuzzed inverse (PoC G). There are no intermediate
  overflows: products < 2^62, sums < 2^66.
- **Lazy sums.** `_lazySum` and `_dotRow` lanes hold below 2^85 at their worst-case inputs (PoCs A
  and B), and the top lane stays below 2^256.
- **Constraint program (`PoolStarkVerifierP2`).** The data contract's init code copies `STOP ||
  blob` (21,122 B < 24,576). The code starts with `0x00`, so it is not callable and has no
  `SELFDESTRUCT`. Its address is an immutable, and `create` failure is checked. The blob decode
  (method 4) shows no forward or out-of-range slot read, canonical constants, and base-only `fmulb`
  operands. Every slot is written before it is read, so dirty memory above the free pointer cannot
  leak in. The free-memory pointer is bumped before the slot region is used. `acc = acc·alpha + c`
  in the AIR's order equals `VerifierConstraintFolder`.
- **Assembly memory safety.** Every `memory-safe` block writes either into memory it allocated
  first (transcript, gens, scratch, `pre`, `betas`, `indices`, `apows`, `mt/mq/fe`, slots) or into
  the 0x00–0x3f scratch space. None writes 0x40 or 0x60 out of turn.
- **Parameters.** The constructor bounds `maxDegreeBits + logBlowup <= 27`, `powBits < 32` and
  `logQuotientDegree <= 3`. The FRI parameters are immutables and never come from the proof. The
  Rust height checks (`check_degree`, `prover.rs:389`/`:411`) agree with `verifyTransact`.

## Not covered

- The cryptographic soundness of the parameters (the Johnson reading for batched FRI with DEEP),
  and the zero-knowledge row count. Both are open questions for the cryptographer (roadmap §4).
- The semantic equivalence of the 2,991-record program to `air.rs`. I checked it structurally only;
  semantics rest on the repository's differential corpus. I did not re-run that corpus or any cargo
  test.
- FRI sibling `v + p`: no PoC, because locating a sibling needs the layout replay. The check is at
  `:657`, and the Rust reader enforces the same.
