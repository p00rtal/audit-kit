#!/usr/bin/env python3
"""P2 transaction size (an internal record, 2026-12-06, local testing): proof and transact
bytes, security bits, verify gas and price of the candidate ways to fit a P2-class pool transact
(>= 100 provable bits under the Johnson reading, classical) under Base's 131,072-byte transaction
limit, with a 120,000-byte target.

Run: python3 -I scripts/pq13/p2_tx_size.py [--json] [--trials N]

Inputs, all stated:
- proof bytes: the exact layout of crates/p00r-stark/src/calldata.rs (format v2: one Merkle
  multi-proof per tree, `layout()`), as a function of the transcript's query indices, Monte Carlo
  over uniform indices (fixed seed). For the built format (FRI arity 2, constant final value,
  32-byte digests, no cap) it is the encoder's length rule, not an approximation; for the variants
  that are not built (arity 4, final polynomial, Merkle caps, shorter digests, phase selectors)
  it is the same rule with that one change, marked [model];
- bits: scripts/pq9/params.py `bits` (ethSTARK conjecture; BCIKS20 Johnson and unique-decoding
  readings as summarised by Haboeck, ePrint 2022/1216), for the pool's FRI batch (593 columns
  under the degree-5 extension: 393 at zeta, 115 at zeta * g, 85 in the quotient round);
- execution gas: scripts/pq13/gas_study.py `model` (measured unit costs), as a ratio to its own P2
  + S3 figure, times the measured P2 transact (12,257,000 gas mean, RECORD-p2-local-rehearsal
  §1); calldata gas at the measured 15.87 gas a byte;
- prices: the 2026-12-03 snapshot of the gas study (ETH $1,615.48; Base 0.00648 gwei a gas plus
  0.642 gwei a calldata byte), not re-fetched; every economic number is in ETH and USD only.

Whether the Johnson reading holds for batched FRI with DEEP is open (a question for the
cryptographer). Nothing here is a measurement; the measured anchors are quoted where used.
"""
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pq9"))
sys.path.insert(0, HERE)
import params as pq9  # noqa: E402
import gas_study as gs  # noqa: E402

# ---- the pool's P2 shape (crates/p00r-pool-stark under `params-p2`)
W = 393          # trace columns
WNEXT = 115      # columns opened at zeta * g (PQ13 saving F)
PHASE = 64       # one-hot phase columns (saving G would compute them instead of committing them)
SALT = 4         # salt words per input-tree leaf
N = 8            # 256 rows (64 scheduled, 192 blinding)
EXT = 5
QC = EXT * 16 + EXT  # 16 masked quotient chunks + the randomizer = 85 base columns

# ---- limits and the measured anchors
TX_LIMIT = 131_072        # geth / reth default transaction-pool size limit; Base Sepolia refused 150,116 B
TX_TARGET = 120_000       # this study's target (8.4 % under the limit)
ENVELOPE = 116            # measured: 150,000 B of calldata was a 150,116-byte transaction
NON_PROOF = 3_259         # measured: transact calldata minus proof (2 ciphertexts of 1,185 B, args, ABI)
ABI_PAD = 31              # the proof is padded to 32 bytes in the ABI encoding: at most 31 more
MEMO_EXTRA = 2 * (1_728 - 1_216)  # both ciphertexts at CT_LEN_MEMO (1,697 B, padded 1,728) instead of 1,185
P2_MEASURED = {"proof_mean": 142_160, "proof_min": 138_897, "proof_max": 146_245, "proofs": 6,
               "transact_mean": 147_483, "transact_min": 143_780, "transact_max": 150_052, "transacts": 11,
               "transact_gas_mean": 12_257_000, "verify_tx_gas_mean": 11_567_607,
               # the 6 above, the 11 tab transacts of the rehearsal (proof = transact - 3,259) and
               # the 6 P2 proofs of this study's prover runs (gasstudy prove 4 46 20 / 4 46 0)
               "all_proofs": 23, "all_proofs_mean": 143_662}


def mp_count(leaves, depth, cap=0):
    """Sent siblings of a multi-proof (crate::multiproof::count), stopping `cap` levels below the
    root (the cap's 2^cap nodes are sent in the header instead)."""
    cur = sorted(set(leaves))
    sent = 0
    for _ in range(max(0, depth - cap)):
        nxt = []
        r = 0
        while r < len(cur):
            j = cur[r]
            if j & 1 == 0 and r + 1 < len(cur) and cur[r + 1] == j + 1:
                r += 2
            else:
                sent += 1
                r += 1
            nxt.append(j >> 1)
        cur = nxt
    return sent


def proof_len(idx, lb, q, w=W, wnext=WNEXT, qc=QC, ext=EXT, n=N, salt=SALT, arity=1, final_log=0, cap=0,
              digest=32, split=None):
    """Bytes of one proof for the transcript's query indices `idx` (calldata.rs `layout`), with the
    unbuilt variants: FRI arity 2^arity, a final polynomial of 2^final_log coefficients, Merkle caps
    of height `cap`, digests of `digest` bytes. split=k: the queries are sent in k parts by index
    order (two transactions, §5 of the study), each part with its own multi-proofs; returns the
    list of part lengths, the header counted once (in the first part)."""
    e = 4 * ext
    d = n + lb
    steps = []
    left = n - final_log
    while left > 0:
        steps.append(min(arity, left))
        left -= steps[-1]

    def capped(depth):
        return 2 ** min(cap, depth)

    header = (1 + digest * capped(d) * 2 + e * (w + wnext + qc) + digest * sum(capped(d - sum(steps[:i + 1])) for i in range(len(steps)))
              + e * 2 ** final_log + 4)
    uniq = sorted(set(idx))
    parts = [uniq] if not split else [uniq[i * len(uniq) // split:(i + 1) * len(uniq) // split] for i in range(split)]
    out = []
    for part in parts:
        size = len(part) * 4 * (w + salt + qc + salt)
        size += 2 * digest * mp_count(part, d, cap)
        pos = part
        depth = d
        for s in steps:
            depth -= s
            cosets = sorted({p >> s for p in pos})
            size += e * (len(cosets) * 2 ** s - len(pos))
            size += digest * mp_count(cosets, depth, cap)
            pos = cosets
        out.append(size)
    out[0] += header
    return out if split else out[0]


def sizes(lb, q, trials, seed=20261206, **kw):
    rng = random.Random(seed)
    d = kw.get("n", N) + lb
    vals = sorted(proof_len([rng.randrange(2 ** d) for _ in range(q)], lb, q, **kw) for _ in range(trials))
    pick = lambda f: vals[min(len(vals) - 1, int(f * len(vals)))]
    return {"mean": round(sum(vals) / len(vals)), "p50": pick(0.5), "p99": pick(0.99), "p999": pick(0.999), "max": vals[-1]}


def split_sizes(lb, q, trials, k=2, seed=20261206, **kw):
    rng = random.Random(seed)
    d = kw.get("n", N) + lb
    worst = [0] * k
    tot = [0.0] * k
    per = [[] for _ in range(k)]
    for _ in range(trials):
        parts = proof_len([rng.randrange(2 ** d) for _ in range(q)], lb, q, split=k, **kw)
        for i, p in enumerate(parts):
            tot[i] += p
            per[i].append(p)
            worst[i] = max(worst[i], p)
    p999 = [sorted(v)[min(len(v) - 1, int(0.999 * len(v)))] for v in per]
    return {"mean": [round(t / trials) for t in tot], "p999": p999, "max": worst}


def bits(lb, q, pow_bits, batch=W + WNEXT + QC, m=3, n=N):
    b = pq9.bits(lb, q, pow_bits, n, ext_degree=EXT, width=(batch - 4) / 2, qd=1, m=m)
    return {"conjectured": b["conjectured"], "johnson": b["provable"], "unique": b["unique_decoding"],
            "johnson_cap": b["provable_commit_cap"]}


def min_queries(lb, pow_bits, target=100.0, batch=W + WNEXT + QC, m=3):
    for q in range(1, 300):
        if bits(lb, q, pow_bits, batch, m)["johnson"] >= target:
            return q
    return None


def best_m(lb, pow_bits, target=100.0, batch=W + WNEXT + QC):
    """The Johnson bound holds for every m >= 3 (integer here, to stay inside the summary's
    statement): the fewest queries over m in 3..12."""
    best = None
    for m in range(3, 13):
        q = min_queries(lb, pow_bits, target, batch, m)
        if q is not None and (best is None or q < best[1]):
            best = (m, q)
    return best


GS_P2 = dict(gs.VERIFIER_ONLY, ext=5, n=8, q=46, pow=20, multiproof=True, wnext=115, fusion=True)


def gas(proof_bytes, **gs_kw):
    """Transact gas: the gas study's execution model as a ratio to its P2 + S3, times the measured P2
    transact; calldata at the measured 15.87 gas a byte against the measured P2 mean proof."""
    ref = gs.model(**GS_P2)
    cand = gs.model(**dict(GS_P2, **gs_kw))
    exec_ref = P2_MEASURED["transact_gas_mean"] - gs.CD_GAS_PER_BYTE * (P2_MEASURED["proof_mean"] + NON_PROOF) - 21_000
    exec_c = exec_ref * cand["verify"] / ref["verify"]
    return round(21_000 + gs.CD_GAS_PER_BYTE * (proof_bytes + NON_PROOF) + exec_c)


def verify_exec(**gs_kw):
    """The verifier's execution gas alone: the measured P2 mean (9,269,889, six honest proofs,
    RECORD-p2-verifier §5) times the gas study's ratio."""
    return round(9_269_889 * gs.model(**dict(GS_P2, **gs_kw))["verify"] / gs.model(**GS_P2)["verify"])


def base_usd(gas_units, nbytes):
    return gas_units * gs.BASE_L2_GWEI * 1e-9 * gs.ETH_USD + nbytes * gs.BASE_L1_GWEI_PER_BYTE * 1e-9 * gs.ETH_USD


def tx_bytes(proof, memo=False):
    """The signed transaction: envelope + transact calldata (+ the ABI padding, worst case)."""
    return proof + NON_PROOF + ABI_PAD + ENVELOPE + (MEMO_EXTRA if memo else 0)


# name, lb, q, pow, proof_len kw, gas_study kw, batch columns
CANDIDATES = [
    ("P2 as built: 16x, 46 q, 20 grinding", 4, 46, 20, {}, {}, None),
    ("a1 blowup 32, 36 q, 20 grinding", 5, 36, 20, {}, {"lb": 5, "q": 36}, None),
    ("a2 blowup 32, 37 q, 20 grinding", 5, 37, 20, {}, {"lb": 5, "q": 37}, None),
    ("a3 blowup 32, 34 q, 24 grinding", 5, 34, 24, {}, {"lb": 5, "q": 34, "pow": 24}, None),
    ("a4 blowup 16, 43 q, 24 grinding", 4, 43, 24, {}, {"q": 43, "pow": 24}, None),
    ("a5 blowup 8, 63 q, 20 grinding", 3, 63, 20, {}, {"lb": 3, "q": 63}, None),
    ("b  P2 + S5 (phase selectors G, FRI arity 4 J)", 4, 46, 20, {"w": W - PHASE, "wnext": WNEXT - PHASE, "arity": 2},
     {"lagrange": True, "arity": 2}, W - PHASE + WNEXT - PHASE + QC),
    ("d1 P2 + FRI arity 4 (J) alone", 4, 46, 20, {"arity": 2}, {"arity": 2}, None),
    ("d2 P2 + phase selectors (G) alone", 4, 46, 20, {"w": W - PHASE, "wnext": WNEXT - PHASE}, {"lagrange": True},
     W - PHASE + WNEXT - PHASE + QC),
    ("d3 P2 + final polynomial of 8 (K)", 4, 46, 20, {"final_log": 3}, {"final_log": 3}, None),
    ("d4 P2 + Merkle cap height 4 (I)", 4, 46, 20, {"cap": 4}, {"cap": 4}, None),
    ("d5 P2 + 26-byte digests", 4, 46, 20, {"digest": 26}, {}, None),
    ("e1 blowup 32, 36 q + G", 5, 36, 20, {"w": W - PHASE, "wnext": WNEXT - PHASE}, {"lb": 5, "q": 36, "lagrange": True},
     W - PHASE + WNEXT - PHASE + QC),
    ("e2 blowup 32, 36 q + G + J (P3 + S5)", 5, 36, 20, {"w": W - PHASE, "wnext": WNEXT - PHASE, "arity": 2},
     {"lb": 5, "q": 36, "lagrange": True, "arity": 2}, W - PHASE + WNEXT - PHASE + QC),
    ("e3 blowup 32, 37 q + J", 5, 37, 20, {"arity": 2}, {"lb": 5, "q": 37, "arity": 2}, None),
    ("e4 blowup 32, 36 q + G + J + K", 5, 36, 20, {"w": W - PHASE, "wnext": WNEXT - PHASE, "arity": 2, "final_log": 3},
     {"lb": 5, "q": 36, "lagrange": True, "arity": 2, "final_log": 3}, W - PHASE + WNEXT - PHASE + QC),
    ("e5 P2 + S5, 24 grinding, 43 q", 4, 43, 24, {"w": W - PHASE, "wnext": WNEXT - PHASE, "arity": 2},
     {"q": 43, "pow": 24, "lagrange": True, "arity": 2}, W - PHASE + WNEXT - PHASE + QC),
    ("e6 P2 + S5 + K", 4, 46, 20, {"w": W - PHASE, "wnext": WNEXT - PHASE, "arity": 2, "final_log": 3},
     {"lagrange": True, "arity": 2, "final_log": 3}, W - PHASE + WNEXT - PHASE + QC),
]

# Two-transaction submission (§5 of the study) [estimate]: what part 1 carries besides its proof
# bytes (the statement: root, nullifiers, commitments, outflows, extHash and their ABI) and what
# part 2 re-sends (the verifier's state after part 1: roots, challenges, reduced openings, the
# transcript state, about 26 words) to check against the 32-byte hash part 1 stored.
SPLIT_ARGS = 480
SPLIT_STATE = 26 * 32
SPLIT_FIXED_GAS = {"second transaction": 21_000, "store the state hash (new slot)": 22_100,
                   "read it in part 2 (cold)": 2_100, "re-send and hash the state": SPLIT_STATE * 16 + 1_000,
                   "part 1 arguments (calldata)": SPLIT_ARGS * 16, "second call, ABI decoding, checks": 15_000}


def split_gas(q, k, part_means, n=N):
    """Gas of a k-part submission: the one-transaction gas of the same proof (execution split as
    fixed + per query, from the gas study's model scaled to the measured P2), plus SPLIT_FIXED_GAS
    per extra part, plus the calldata of the bytes the parts repeat (multi-proof nodes near the
    split)."""
    one_q = gs.model(**dict(GS_P2, q=q, n=n))["verify"]
    half_q = gs.model(**dict(GS_P2, q=q // 2, n=n))["verify"]
    per_query = (one_q - half_q) / (q - q // 2)
    one_bytes = sizes(4, q, 400, n=n)["mean"]
    one = gas(one_bytes, q=q, n=n)
    extra = (k - 1) * sum(SPLIT_FIXED_GAS.values()) + gs.CD_GAS_PER_BYTE * (sum(part_means) - one_bytes)
    scale = (P2_MEASURED["transact_gas_mean"] - gs.CD_GAS_PER_BYTE * (P2_MEASURED["proof_mean"] + NON_PROOF) - 21_000) / gs.model(**GS_P2)["verify"]
    fixed = (one_q - q * per_query) * scale
    return {"one_tx": one, "total": round(one + extra), "overhead": round(extra),
            "exec_fixed": round(fixed), "exec_per_query": round(per_query * scale)}


def run(trials):
    rows = []
    for name, lb, q, pw, kw, gkw, batch in CANDIDATES:
        s = sizes(lb, q, trials, **kw)
        b = bits(lb, q, pw, batch) if batch else bits(lb, q, pw)
        g = gas(s["mean"], **gkw)
        rows.append({"name": name, "log_blowup": lb, "queries": q, "pow_bits": pw, "bits": b, "proof": s,
                     "transact_mean": s["mean"] + NON_PROOF,
                     "tx_p999_memo": tx_bytes(s["p999"], memo=True),
                     "fits_target": tx_bytes(s["p999"], memo=True) <= TX_TARGET,
                     "verify_exec": verify_exec(**gkw), "transact_gas": g, "base_usd": round(base_usd(g, s["mean"] + NON_PROOF), 4)})
    q_table = []
    for lb in (3, 4, 5, 6, 7):
        for pw in (16, 20, 22, 24, 26):
            one = bits(lb, 1, pw)
            q_table.append({"log_blowup": lb, "pow_bits": pw, "johnson_cap": one["johnson_cap"],
                            "queries_m3": min_queries(lb, pw), "best_m": best_m(lb, pw)})
    split = {}
    # P1: 88 queries need 2 x (88 + 10) = 196 blinding rows, over the 192 of a 256-row trace: 512 rows.
    for name, lb, q, k, n in (("P2 in two parts", 4, 46, 2, 8), ("P1 (88 q, 16x, 2^9 rows) in two parts", 4, 88, 2, 9),
                              ("P1 (88 q, 16x, 2^9 rows) in three parts", 4, 88, 3, 9)):
        sp = split_sizes(lb, q, trials, k=k, n=n)
        # part 1..k-1: proof part + the statement; the last: proof part + the transact's own
        # arguments (ciphertexts at their memo length) + the state it re-sends.
        txs = [p + SPLIT_ARGS + ABI_PAD + ENVELOPE for p in sp["p999"][:-1]]
        txs.append(tx_bytes(sp["p999"][-1], memo=True) + SPLIT_STATE)
        g = split_gas(q, k, sp["mean"], n=n)
        nbytes = sum(sp["mean"]) + NON_PROOF + (k - 1) * SPLIT_ARGS + SPLIT_STATE
        split[name] = dict(sp, bits=bits(lb, q, 20, n=n), gas=g, tx_p999_memo=txs, calldata_mean=nbytes,
                           base_usd=round(base_usd(g["total"], nbytes), 4))
    return {"candidates": rows, "queries_for_100_johnson": q_table, "split": split,
            "calibration": {"exact_model_P2": rows[0]["proof"], "measured_P2": P2_MEASURED}}


def main():
    trials = 4000
    if "--trials" in sys.argv:
        trials = int(sys.argv[sys.argv.index("--trials") + 1])
    res = run(trials)
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1))
        return
    m = res["calibration"]["measured_P2"]
    c = res["calibration"]["exact_model_P2"]
    print(f"P2 proof bytes: model mean {c['mean']:,} p50 {c['p50']:,} p99.9 {c['p999']:,} max {c['max']:,}; "
          f"measured mean {m['proof_mean']:,} over the verifier record's {m['proofs']} ({m['proof_min']:,}-{m['proof_max']:,}), "
          f"{m['all_proofs_mean']:,} over all {m['all_proofs']} measured P2 proofs")
    print(f"\n{'candidate':48s} {'conj/John/uniq':>18s} {'proof mean':>10s} {'p99.9':>8s} {'tx p99.9+memo':>13s} {'fits':>5s} {'verify':>10s} {'transact gas':>12s} {'Base $':>7s}")
    for r in res["candidates"]:
        b = r["bits"]
        print(f"{r['name'][:48]:48s} {b['conjectured']:>6}/{b['johnson']:>5}/{b['unique']:>5} {r['proof']['mean']:>10,} "
              f"{r['proof']['p999']:>8,} {r['tx_p999_memo']:>13,} {str(r['fits_target']):>5s} {r['verify_exec']:>10,} {r['transact_gas']:>12,} {r['base_usd']:>7.4f}")
    print("\nqueries for 100 Johnson bits (pool batch 593, 2^8 rows, degree 5): (lb, pow) cap, q at m = 3, best (m, q)")
    for t in res["queries_for_100_johnson"]:
        print(f"  blowup {2 ** t['log_blowup']:>3} pow {t['pow_bits']:>2}: cap {t['johnson_cap']:>6}  q {t['queries_m3']}  best {t['best_m']}")
    print("\nsplit over transactions (proof bytes per part, header in part 1):")
    for k, v in res["split"].items():
        print(f"  {k}: proof parts mean {v['mean']} p99.9 {v['p999']}; transactions p99.9 + memo {v['tx_p999_memo']}")
        print(f"      bits {v['bits']}; gas {v['gas']}; calldata {v['calldata_mean']:,} B; Base ${v['base_usd']}")


if __name__ == "__main__":
    main()
