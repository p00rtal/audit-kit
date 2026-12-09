#!/usr/bin/env python3
"""PQ13 gas study (2026-12-05, local testing): calldata bytes, modelled gas and security bits of
the pool's STARK verification under each candidate saving.

Run: python3 -I scripts/pq13/gas_study.py [--json]

Inputs, all stated below:
- the proof layout of crates/p00r-stark/src/calldata.rs (`expected_len_zk`), checked here against
  the measured 103,433-byte transfer proof;
- the measured per-unit execution gas of `PoolStarkVerifier` (forge, test-only instrumented copy
  `contracts/test/gasstudy/StarkVerifierProf.sol`, see the record §2), in UNIT below;
- the security formulas of scripts/pq9/params.py (ethSTARK conjecture; BCIKS20 Johnson-bound and
  unique-decoding readings as summarised by Haboeck, ePrint 2022/1216), applied to the pool's shape
  (2^7 or 2^8 rows, 393 + 68 columns batched) instead of the Fibonacci fixture's;
- the 2026-12-03 prices of an internal record (not re-fetched).

Merkle multi-proofs are a Monte Carlo over uniform query indices (fixed seed). Nothing here is a
measurement except where UNIT says so; every economic number is in ETH and USD only.
"""
import json
import math
import random
import sys

P = 2**31 - 2**27 + 1
LOG_P = math.log2(P)

# ---- prices, 2026-12-03 snapshot (an internal record), assumption: not fetched today
ETH_USD = 1615.48
BASE_L2_GWEI = 0.00648
BASE_L1_GWEI_PER_BYTE = 0.642
ARB_L2_GWEI = 0.0201
ARB_L1_GWEI_PER_BYTE = 2.82

# ---- the pool's shape today
W = 393          # trace columns
PHASE = 64       # one-hot phase columns among them
N_BITS = 7       # 128 rows
QD_LOG = 3       # quotient degree 8
SALT = 4         # salt words per input-tree leaf (zk)
NON_PROOF = 106_692 - 103_433  # transact calldata around the proof (selector, args, 2 ciphertexts)

# ---- measured (forge, contracts/test/gasstudy/PoolGasStudy.t.sol, 2026-12-05). Execution gas.
PROFILE = {
    "init": 33_480,
    "commit_phase": 185_085,
    "ood_selectors": 15_169,
    "eval": 3_340_638,
    "recombination": 98_288,
    "reduce_prep": 1_152_350,
    "fri_challenges_incl_reduce_prep": 1_168_860,
    "q_trace_row_dot": 1_621_662,
    "q_trace_leaf": 13_440,
    "q_trace_path": 40_245,
    "q_quot_row_dot": 288_057,
    "q_quot_leaf": 6_762,
    "q_quot_path": 40_245,
    "q_deep": 310_581,
    "fri_leaf": 49_626,
    "fri_path": 217_740,
    "fri_fold": 228_645,
    "queries_total": 2_865_631,
    "tick_overhead": 23,  # gas per checkpoint (1,000 empty ticks: 23,000)
}
MEASURED = {
    "transact_exec_in_trace": 8_209_917,       # forge -vvvv, PrivatePoolV2.t.sol
    "verify_in_pool": 7_732_067,               # its verifyTransact call
    "tree_hashes": 3 * 95_028,                 # three Poseidon2BB24Hasher calls (5 leaves)
    "dry_run_receipt": 9_939_570,              # RECORD-pq13-zk-masking §6, 84532 anvil
    "calldata_gas_16_4": 1_693_008,            # 106,692 B, 105,520 nonzero
    "eval_16B_slots": 3_232_632, "eval_v0_same_run": 3_324_318, "eval_dispatch_only": 1_639_539,
    "dot21_production": 1_646_598, "dot21_packed": 678_078,
    "reduce_prep_isolated": 1_093_292, "reduce_prep_lazy": 845_901,
}
PROOF = 103_433
CALLDATA = 106_692
CD_GAS_PER_BYTE = MEASURED["calldata_gas_16_4"] / CALLDATA  # 15.87 (0.4 % zero bytes... of the call)

# per-unit costs derived from the profile (gas)
U = {
    "fixed": PROFILE["init"] + (PROFILE["fri_challenges_incl_reduce_prep"] - PROFILE["reduce_prep"])
             + PROFILE["ood_selectors"] + PROFILE["recombination"]
             + (MEASURED["verify_in_pool"] - 7_707_151),  # call, shape checks, rounding vs the profile
    "commit_per_ood": PROFILE["commit_phase"] / 854,
    "reduce_per_ood": PROFILE["reduce_prep"] / 854,
    "reduce_per_ood_lazy": PROFILE["reduce_prep"] / 854 * MEASURED["reduce_prep_lazy"] / MEASURED["reduce_prep_isolated"],
    "dot_per_col": PROFILE["q_trace_row_dot"] / (21 * 393),
    "dot_per_col_packed": MEASURED["dot21_packed"] / (21 * 393),
    "leaf_per_query": (PROFILE["q_trace_leaf"] + PROFILE["q_quot_leaf"]) / 21,
    "input_level": PROFILE["q_trace_path"] / (21 * 11),
    "deep_per_query": PROFILE["q_deep"] / 21,
    "fri_layer": (PROFILE["fri_leaf"] + PROFILE["fri_fold"]) / 147,
    "fri_level": PROFILE["fri_path"] / (21 * 49),
    "query_loop": (PROFILE["queries_total"] - sum(PROFILE[k] for k in PROFILE if k.startswith("q_") or k.startswith("fri_") and k != "fri_challenges_incl_reduce_prep")) / 21,
    "bookkeeping": MEASURED["transact_exec_in_trace"] - MEASURED["verify_in_pool"],
}
# estimates (not measured), stated in the record
EST = {
    "multiproof_node": 360,         # gas per hashed node in a sorted-queue multi-proof (1.7x a plain level)
    "deep_batch_inv_saving": 0.5,   # share of the DEEP step saved by one batched inversion per proof
    "eval_fusion_saving": 600_000,  # fused records (mul-add, S-box x^7) halve part of the 1.64 M dispatch
    "ext5_arith": 1.45,             # degree-5 arithmetic over degree-4 (25 vs 16 products, more lanes)
    "lagrange_selectors": 60_000,   # 128 Lagrange values at zeta, zeta g, one batched inversion
}


def layout(w=W, wnext=None, chunks=16, ext=4, n=N_BITS, lb=4, q=21, salt=SALT, cap=0, arity=1,
           final_log=0, pack31=False, rand_cols=None):
    """Proof bytes by part for one parameter set (no multi-proof). ext = extension degree (4 or 5);
    an extension element is 4*ext bytes. wnext: columns opened at zeta*g (default all). arity: log2
    of FRI folding arity. final_log: log2 of the final polynomial's length (0 = a constant). cap:
    Merkle cap height (2^cap nodes sent per tree instead of one root)."""
    wnext = w if wnext is None else wnext
    e = 4 * ext
    rand_cols = ext if rand_cols is None else rand_cols
    qw = ext * chunks + rand_cols
    d = n + lb
    word = 31 / 32 if pack31 else 1.0
    # FRI layers: fold n - final_log rounds in steps of `arity` (last step may be smaller)
    rounds = n - final_log
    steps = []
    left = rounds
    while left > 0:
        s = min(arity, left)
        steps.append(s)
        left -= s
    fri_layers = len(steps)
    parts = {}
    parts["header: degree byte, 2 roots, grinding witness"] = 1 + 64 + 4
    parts["header: Merkle caps (extra nodes)"] = (2 + fri_layers) * 32 * (2**cap - 1)
    parts["header: FRI layer roots"] = 32 * fri_layers
    parts["header: final polynomial"] = e * (2**final_log)
    parts["OOD: trace at zeta"] = e * w * word
    parts["OOD: trace at zeta*g"] = e * wnext * word
    parts["OOD: quotient chunks + randomizer at zeta"] = e * qw * word
    parts["queries: trace rows + salt"] = q * 4 * (w + salt) * word
    parts["queries: trace Merkle paths"] = q * 32 * max(0, d - cap)
    parts["queries: quotient rows + salt"] = q * 4 * (qw + salt) * word
    parts["queries: quotient Merkle paths"] = q * 32 * max(0, d - cap)
    sib = 0
    paths = 0
    depth = d
    for s in steps:
        depth -= s
        sib += (2**s - 1) * e * word
        paths += 32 * max(0, depth - cap)
    parts["queries: FRI sibling values"] = q * sib
    parts["queries: FRI Merkle paths"] = q * paths
    return {k: round(v) for k, v in parts.items()}, steps


def total(parts):
    return sum(parts.values())


def multiproof(n=N_BITS, lb=4, q=21, steps=None, cap=0, trials=400, seed=5):
    """Mean Merkle siblings (32 B each) and distinct leaves when every query's path is sent as one
    multi-proof per tree (a sibling is sent only if no other query's path computes it) and FRI
    sibling values of the same coset are sent once. Returns per-tree means over uniform indices."""
    rng = random.Random(seed)
    d = n + lb
    steps = steps or [1] * n
    acc = {"input_siblings": 0.0, "input_leaves": 0.0, "fri_siblings": 0.0, "fri_cosets": 0.0, "fri_hashes": 0.0,
           "input_hashes": 0.0}

    def siblings(leaves, depth):
        known, need, hashes = set(leaves), 0, 0
        for _ in range(max(0, depth - cap)):
            parents = set()
            for i in known:
                if i ^ 1 not in known:
                    need += 1
                parents.add(i >> 1)
            hashes += len(parents)
            known = parents
        return need, hashes

    for _ in range(trials):
        idx = [rng.randrange(2**d) for _ in range(q)]
        leaves = set(idx)
        s, h = siblings(leaves, d)
        acc["input_siblings"] += 2 * s
        acc["input_hashes"] += 2 * h
        acc["input_leaves"] += len(leaves)
        cur = leaves
        depth = d
        for st in steps:
            depth -= st
            cosets = {j >> st for j in cur}
            # the verifier knows one value of each coset per query landing in it (its own fold)
            known_vals = len(cur)
            acc["fri_cosets"] += len(cosets)
            acc["fri_siblings"] += len(cosets) * (2**st) - known_vals
            s, h = siblings(cosets, depth)
            acc["fri_siblings_paths"] = acc.get("fri_siblings_paths", 0.0) + s
            acc["fri_hashes"] += h
            cur = cosets
    return {k: v / trials for k, v in acc.items()}


def bits(lb, q, pow_bits, n, ext=4, batched=2 * W + 68, m=3):
    """params.py's three readings, for the pool's shape (batched = columns in the FRI batch)."""
    rho = 2.0**-lb
    field_bits = ext * LOG_P
    lde = 2 ** (n + lb)
    conj = min(q * lb + pow_bits, field_bits)
    t1 = math.log2(batched - 1) + 7 * math.log2(m + 0.5) + 2 * math.log2(lde) - math.log2(3) + 1.5 * lb - field_bits
    t2 = math.log2(2 * m + 1) + math.log2(lde + 1) + math.log2(n) + 0.5 * lb - field_bits
    per_q = -math.log2(math.sqrt(rho) * (1 + 1 / (2 * m)))
    eps = 2.0**t1 + 2.0**t2 + 2.0 ** -(q * per_q + pow_bits)
    u_commit = math.log2(batched - 1 + n) + math.log2(lde) - field_bits
    u_q = -math.log2((1 + rho) / 2)
    u_eps = 2.0**u_commit + 2.0 ** -(q * u_q + pow_bits)
    return {"conjectured": round(conj, 1), "johnson": round(-math.log2(eps), 1), "unique": round(-math.log2(u_eps), 1),
            "johnson_cap": round(-math.log2(2.0**t1 + 2.0**t2), 1), "unique_cap": round(-u_commit, 1)}


def queries_for(target, lb, pow_bits, n, ext, reading, batched=2 * W + 68):
    for q in range(1, 400):
        if bits(lb, q, pow_bits, n, ext, batched)[reading] >= target:
            return q
    return None


def zk_rows_needed(q):
    """crates/p00r-stark/src/zk.rs random_rows_needed: 2 (queries + 4 x 2)."""
    return 2 * (q + 8)


def n_for(q, scheduled=64):
    """Trace log-height so that the blinding rows cover the zk openings (64 scheduled rows)."""
    need = scheduled + zk_rows_needed(q)
    return max(7, math.ceil(math.log2(need)))


def usd(gas, calldata):
    base = gas * BASE_L2_GWEI * 1e-9 * ETH_USD + calldata * BASE_L1_GWEI_PER_BYTE * 1e-9 * ETH_USD
    arb = gas * ARB_L2_GWEI * 1e-9 * ETH_USD + calldata * ARB_L1_GWEI_PER_BYTE * 1e-9 * ETH_USD
    return base, arb


def calldata_gas(nbytes, zero_frac=0.004):
    zero = round(nbytes * zero_frac)
    return 16 * (nbytes - zero) + 4 * zero


BASE_CFG = dict(ext=4, n=7, lb=4, q=21, pow=16, w=W, wnext=None, cap=0, arity=1, final_log=0,
                multiproof=False, packed_dot=False, lazy_reduce=False, slots16=False, batch_inv=False,
                fusion=False, lagrange=False)


def model(**kw):
    """Proof bytes, transact calldata, execution gas and transaction gas of one configuration.
    Execution = measured units x counts (record §2); options marked estimate in EST."""
    c = dict(BASE_CFG, **kw)
    w = c["w"] - (PHASE if c["lagrange"] else 0)
    wnext = (c["wnext"] if c["wnext"] is not None else c["w"]) - (PHASE if c["lagrange"] else 0)
    parts, steps = layout(w=w, wnext=wnext, ext=c["ext"], n=c["n"], lb=c["lb"], q=c["q"], cap=c["cap"],
                          arity=c["arity"], final_log=c["final_log"])
    proof = total(parts)
    e = 4 * c["ext"]
    qw = c["ext"] * 16 + c["ext"]
    q, d = c["q"], c["n"] + c["lb"]
    ar = EST["ext5_arith"] if c["ext"] == 5 else 1.0
    ood = w + wnext + qw
    # hashed Merkle levels
    in_levels = 2 * q * max(0, d - c["cap"])
    depth, fri_levels = d, 0
    for s in steps:
        depth -= s
        fri_levels += q * max(0, depth - c["cap"])
    node_cost_in, node_cost_fri = U["input_level"], U["fri_level"]
    if c["multiproof"]:
        mp = multiproof(n=c["n"], lb=c["lb"], q=q, steps=steps, cap=c["cap"], trials=200)
        saved = (32 * (in_levels - mp["input_siblings"]) + 32 * (fri_levels - mp["fri_siblings_paths"])
                 + e * (q * sum(2**s - 1 for s in steps) - mp["fri_siblings"])
                 + 4 * (w + SALT + qw + SALT) * (q - mp["input_leaves"]))
        proof = round(proof - saved)
        in_levels, fri_levels = mp["input_hashes"], mp["fri_hashes"]
        node_cost_in = node_cost_fri = EST["multiproof_node"]
    if c["cap"]:
        caps_extra = (2 + len(steps)) * (2**c["cap"] - 1) * U["fri_level"]
    else:
        caps_extra = 0
    dot = U["dot_per_col_packed"] if c["packed_dot"] else U["dot_per_col"]
    dot_factor = 1.6 if c["ext"] == 5 else 1.0
    red = U["reduce_per_ood_lazy"] if c["lazy_reduce"] else U["reduce_per_ood"]
    ev = PROFILE["eval"] * ar
    if c["slots16"]:
        ev -= (MEASURED["eval_v0_same_run"] - MEASURED["eval_16B_slots"])
    if c["fusion"]:
        ev -= EST["eval_fusion_saving"]
    deep = U["deep_per_query"] * ar * ((1 - EST["deep_batch_inv_saving"]) if c["batch_inv"] else 1)
    # FRI layer arithmetic: one fold per halving (arity only changes the hashing)
    fri_arith = U["fri_layer"] * ar * (c["n"] - c["final_log"])
    final_eval = (2**c["final_log"] - 1) * 300 * ar if c["final_log"] else 0
    verify = (U["fixed"] + ood * (U["commit_per_ood"] + red * ar) + ev
              + (EST["lagrange_selectors"] if c["lagrange"] else 0)
              + q * ((w + qw) * dot * dot_factor + U["leaf_per_query"] + deep + fri_arith + final_eval + U["query_loop"])
              + in_levels * node_cost_in + fri_levels * node_cost_fri + caps_extra)
    calldata = proof + NON_PROOF
    exec_gas = verify + U["bookkeeping"]
    tx = 21_000 + CD_GAS_PER_BYTE * calldata + exec_gas
    floor = 21_000 + 40 * calldata  # EIP-7623 floor (nonzero bytes)
    tx = max(tx, floor)
    base, arb = usd(tx, calldata)
    b = bits(c["lb"], q, c["pow"], c["n"], c["ext"], batched=w + wnext + qw)
    return {"proof": proof, "calldata": calldata, "verify": round(verify), "tx_gas": round(tx),
            "base_usd": round(base, 4), "arb_usd": round(arb, 4), "bits": b, "steps": steps}


OPTIONS = [
    # name, config, effort, risk, prover note
    ("today (PARAMS 4/21/16, zk)", {}),
    ("A packed powers in the row combination", {"packed_dot": True}),
    ("B lazy reduction in the opening setup", {"lazy_reduce": True}),
    ("C 16-byte slots in the constraint program", {"slots16": True}),
    ("D fused records in the constraint program (est.)", {"fusion": True}),
    ("E one batched inversion per proof in DEEP (est.)", {"batch_inv": True}),
    ("F open at zeta*g only the 115 columns read there", {"wnext": 115}),
    ("G phase selectors computed by the verifier", {"lagrange": True}),
    ("H Merkle multi-proofs, all 9 trees", {"multiproof": True}),
    ("I Merkle cap height 4 (root recomputed)", {"cap": 4}),
    ("J FRI arity 4", {"arity": 2}),
    ("J' FRI arity 8", {"arity": 3}),
    ("K final polynomial of 8 coefficients", {"final_log": 3}),
    ("L blowup 32, 17 queries", {"lb": 5, "q": 17}),
    ("M blowup 64, 14 queries", {"lb": 6, "q": 14}),
    ("N 20 grinding bits, 20 queries", {"q": 20, "pow": 20}),
    ("O 24 grinding bits, 19 queries", {"q": 19, "pow": 24}),
]
VERIFIER_ONLY = {"packed_dot": True, "lazy_reduce": True, "slots16": True, "batch_inv": True}
STACKS = [
    ("S1 verifier code only (A+B+C+E)", dict(VERIFIER_ONLY)),
    ("S2 S1 + multi-proofs (H)", dict(VERIFIER_ONLY, multiproof=True)),
    ("S3 S2 + zeta*g subset (F) + fused program (D)", dict(VERIFIER_ONLY, multiproof=True, wnext=115, fusion=True)),
    ("S4 S3 + blowup 32 / 17 queries (L)", dict(VERIFIER_ONLY, multiproof=True, wnext=115, fusion=True, lb=5, q=17)),
    ("S5 S4 + phase selectors (G) + arity 4 (J)", dict(VERIFIER_ONLY, multiproof=True, wnext=115, fusion=True, lb=5, q=17, lagrange=True, arity=2)),
]
PROVABLE = [
    ("P1 degree-5, unique decoding: 16x, 88 queries, 20 grinding, 2^8 rows", {"ext": 5, "n": 8, "q": 88, "pow": 20}),
    ("P2 degree-5, Johnson reading: 16x, 46 queries, 20 grinding, 2^8 rows", {"ext": 5, "n": 8, "q": 46, "pow": 20}),
    ("P3 degree-5, Johnson reading: 32x, 37 queries, 20 grinding, 2^8 rows", {"ext": 5, "n": 8, "lb": 5, "q": 37, "pow": 20}),
    ("P1 + S3 savings", dict(VERIFIER_ONLY, ext=5, n=8, q=88, pow=20, multiproof=True, wnext=115, fusion=True)),
    ("P2 + S3 savings", dict(VERIFIER_ONLY, ext=5, n=8, q=46, pow=20, multiproof=True, wnext=115, fusion=True)),
    ("P3 + S3 savings", dict(VERIFIER_ONLY, ext=5, n=8, lb=5, q=37, pow=20, multiproof=True, wnext=115, fusion=True)),
    ("P3 + S5 savings", dict(VERIFIER_ONLY, ext=5, n=8, lb=5, q=37, pow=20, multiproof=True, wnext=115, fusion=True, lagrange=True, arity=2)),
]


def table(rows):
    out = []
    for name, cfg in rows:
        m = model(**cfg)
        out.append(dict(name=name, cfg=cfg, **m))
    return out


def main():
    parts, _ = layout()
    res = {"layout_today": parts, "layout_total": total(parts), "units": U, "estimates": EST,
           "options": table(OPTIONS), "stacks": table(STACKS), "provable": table(PROVABLE)}
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1))
        return
    print("proof bytes (layout):", total(parts), "(measured 103,433)")
    for k, v in parts.items():
        print(f"  {k:60s} {v:>8,}")
    print("units:", {k: round(v, 1) for k, v in U.items()})
    for sec in ("options", "stacks", "provable"):
        print(f"\n{sec}")
        print(f"{'':62s} {'proof B':>8} {'call B':>8} {'verify':>10} {'tx gas':>11} {'Base $':>7} {'Arb $':>7}  conj/John/uniq")
        for r in res[sec]:
            b = r["bits"]
            print(f"{r['name'][:62]:62s} {r['proof']:>8,} {r['calldata']:>8,} {r['verify']:>10,} {r['tx_gas']:>11,} "
                  f"{r['base_usd']:>7.4f} {r['arb_usd']:>7.4f}  {b['conjectured']}/{b['johnson']}/{b['unique']}")


if __name__ == "__main__":
    main()
