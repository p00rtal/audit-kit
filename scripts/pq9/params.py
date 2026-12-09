#!/usr/bin/env python3
"""PQ9: proof size, calldata gas and security bits of the STARK configurations we compared.

Run: python3 -I scripts/pq9/params.py [--json]
     python3 -I scripts/pq9/params.py --p2 [--json]   (configuration P2, ROADMAP-post-quantum-v0.3 §4)

Everything here is arithmetic on stated formulas (no network, no measurement): the calldata
length is the exact layout of crates/p00r-stark/src/calldata.rs (checked against real proofs in
scripts/pq9/measure.py); the security bits are the two usual readings of FRI:

- conjectured (the ethSTARK conjecture, ethSTARK documentation v1.2, ePrint 2021/582, §5.10.1):
  bits = queries * log2(blowup) + grinding bits, capped by the field;
- provable, Johnson-bound regime (Ben-Sasson, Carmon, Ishai, Kopparty, Saraf, "Proximity Gaps for
  Reed-Solomon Codes", FOCS 2020, as summarised for batched FRI by Haboeck, "A summary on the FRI
  low degree test", ePrint 2022/1216): with m >= 3 and rate rho,
    eps_commit = (L - 1) (m + 1/2)^7 |D|^2 / (3 rho^(3/2) |F|) + (2m + 1)(|D| + 1) n / (sqrt(rho) |F|)
    eps_query  = (sqrt(rho) (1 + 1/(2m)))^Q * 2^-grinding
  where |D| is the LDE size, n the folding rounds (arity 2), L the functions batched;
- provable, unique-decoding regime (BCIKS20 Theorem 1.2: proximity gaps up to (1 - rho)/2):
    eps_commit = (L - 1 + n) |D| / |F|,   eps_query = ((1 + rho) / 2)^Q * 2^-grinding.
The DEEP and ALI terms (degree times domain over |F|) are smaller and left out. Estimates to be
re-checked by a cryptographer before real value, not proofs.
"""
import json
import math
import sys

P = 2**31 - 2**27 + 1


def calldata_len(width, qd, n, log_blowup, queries):
    d = n + log_blowup
    header = 1 + 32 + 32 + 16 * (2 * width + 4 * qd) + 32 * n + 16 + 4
    fri = sum(16 + 32 * (d - 1 - i) for i in range(n))
    per_query = 4 * width + 32 * d + 16 * qd + 32 * d + fri
    return header + queries * per_query


def pruned_len(width, qd, n, log_blowup, queries, trials=200, seed=1):
    """Mean calldata if Merkle siblings shared between queries (or computable from them) were sent
    once (batched multi-openings) and FRI sibling values of colliding pairs once: not built, the
    saving a v2 format would buy. Monte Carlo over uniform query indices."""
    import random
    rng = random.Random(seed)
    d = n + log_blowup
    header = 1 + 32 + 32 + 16 * (2 * width + 4 * qd) + 32 * n + 16 + 4
    total = 0
    for _ in range(trials):
        idx = [rng.randrange(2**d) for _ in range(queries)]
        size = header + len(set(idx)) * (4 * width + 16 * qd)

        def siblings(leaves, depth):
            known, need = set(leaves), 0
            for _ in range(depth):
                parents = set()
                for i in known:
                    if i ^ 1 not in known:
                        need += 1
                    parents.add(i >> 1)
                known = parents
            return need

        size += 32 * 2 * siblings(idx, d)
        cur = idx
        for i in range(n):
            pairs = {j >> 1 for j in cur}
            # a pair needs its sibling value only if one of its two slots is not a query's own value
            size += 16 * sum(1 for p in pairs if not (2 * p in cur and 2 * p + 1 in cur))
            size += 32 * siblings(pairs, d - 1 - i)
            cur = set(pairs)
        total += size
    return round(total / trials)


def calldata_gas(nbytes, zero_frac=0.004):
    """Gas for the calldata alone: today's 16/4 rule, EIP-7623's floor (10 per token, a nonzero
    byte is 4 tokens) and EIP-7976's proposed floor (16 per token). The measured proofs have 0.4%
    zero bytes."""
    zero = round(nbytes * zero_frac)
    nonzero = nbytes - zero
    tokens = zero + 4 * nonzero
    return {"standard": 16 * nonzero + 4 * zero, "eip7623_floor": 10 * tokens, "eip7976_floor": 16 * tokens}


def bits(log_blowup, queries, pow_bits, n, ext_degree=4, width=2, qd=1, m=3):
    rho = 2.0 ** -log_blowup
    field_bits = ext_degree * math.log2(P)
    lde = 2 ** (n + log_blowup)
    batched = 2 * width + 4 * qd
    conj = min(queries * log_blowup + pow_bits, field_bits)
    log_f = field_bits
    t1 = math.log2(batched - 1) + 7 * math.log2(m + 0.5) + 2 * math.log2(lde) - math.log2(3) + 1.5 * log_blowup - log_f
    t2 = math.log2(2 * m + 1) + math.log2(lde + 1) + math.log2(n) + 0.5 * log_blowup - log_f
    per_query = -math.log2(math.sqrt(rho) * (1 + 1 / (2 * m)))
    tq = -(queries * per_query + pow_bits)
    eps = 2.0**t1 + 2.0**t2 + 2.0**tq
    u_commit = math.log2(batched - 1 + n) + math.log2(lde) - log_f
    u_query = -math.log2((1 + rho) / 2)
    u_eps = 2.0**u_commit + 2.0 ** -(queries * u_query + pow_bits)
    return {"conjectured": round(conj, 1), "provable": round(-math.log2(eps), 1),
            "unique_decoding": round(-math.log2(u_eps), 1), "unique_commit_cap": round(-u_commit, 1),
            "unique_per_query": round(u_query, 3),
            "provable_commit_cap": round(-math.log2(2.0**t1 + 2.0**t2), 1), "provable_per_query": round(per_query, 3)}


def queries_for(target, log_blowup, pow_bits):
    return math.ceil((target - pow_bits) / log_blowup)


def options():
    rows = []
    for n in (10, 16, 20):
        for lb in (1, 2, 3, 4, 5, 6, 8):
            for pow_bits in (16, 20):
                q = queries_for(100, lb, pow_bits)
                cd = calldata_len(2, 1, n, lb, q)
                rows.append({"n": n, "log_blowup": lb, "pow_bits": pow_bits, "queries": q,
                             "calldata_bytes": cd, "calldata_gas": calldata_gas(cd),
                             "bits": bits(lb, q, pow_bits, n)})
    return rows


def provable_targets():
    """Queries for 100 provable bits where the field allows it (degree-4 vs degree-5 extension)."""
    out = []
    for ext in (4, 5):
        for n in (10, 16, 20):
            for lb in (3, 4, 6):
                for pow_bits in (16, 20):
                    best = None
                    best_u = None
                    for q in range(1, 600):
                        b = bits(lb, q, pow_bits, n, ext_degree=ext)
                        if best is None and b["provable"] >= 100:
                            best = q
                        if best_u is None and b["unique_decoding"] >= 100:
                            best_u = q
                    one = bits(lb, 1, pow_bits, n, ext_degree=ext)
                    out.append({"ext_degree": ext, "n": n, "log_blowup": lb, "pow_bits": pow_bits,
                                "johnson_queries_for_100": best, "johnson_commit_cap": one["provable_commit_cap"],
                                "johnson_calldata_bytes": calldata_len(2, 1, n, lb, best) if best else None,
                                "unique_queries_for_100": best_u, "unique_commit_cap": one["unique_commit_cap"],
                                "unique_calldata_bytes": calldata_len(2, 1, n, lb, best_u) if best_u else None})
    return out


def p2_readings():
    """Configuration P2 (an internal record §4): the degree-5 extension, blowup 16,
    46 queries, 20 grinding bits, the pool's 256-row transact trace (n = 8), against today's S3.
    The FRI batch is the pool's: its 393 trace columns at zeta, the 115 it reads at zeta * g (PQ13
    saving F) and the quotient round (16 masked chunks + the randomizer: 68 base columns over the
    degree-4 extension, 85 over degree 5; measured in crates/p00r-pool-stark under `params-p2`).
    `bits` counts the batch as 2 x width + 4 x qd, so width is set to make it the pool's. Whether
    the Johnson reading holds for batched FRI with DEEP is open (a question for the cryptographer)."""
    out = []
    for label, ext, n, q, pow_bits, batch in (
        ("today S3: degree 4, 16x, 21 queries, 16 grinding, 2^7 rows", 4, 7, 21, 16, 393 + 115 + 68),
        ("P2: degree 5, 16x, 46 queries, 20 grinding, 2^8 rows", 5, 8, 46, 20, 393 + 115 + 85),
        ("P2 if every column were opened at zeta * g", 5, 8, 46, 20, 2 * 393 + 85),
    ):
        b = bits(4, q, pow_bits, n, ext_degree=ext, width=(batch - 4) / 2, qd=1)
        out.append({"config": label, "ext_degree": ext, "n": n, "queries": q, "pow_bits": pow_bits, "batch": batch,
                    "conjectured": b["conjectured"], "johnson": b["provable"], "unique_decoding": b["unique_decoding"],
                    "johnson_commit_cap": b["provable_commit_cap"]})
    return out


def main():
    if "--p2" in sys.argv:
        rows = p2_readings()
        if "--json" in sys.argv:
            print(json.dumps(rows, indent=1))
            return
        print("configuration P2 [model]: bits conjectured / Johnson reading (if it holds for batched FRI with DEEP) / unique decoding")
        for r in rows:
            print(f"  {r['config']} (batch {r['batch']} columns): {r['conjectured']} / {r['johnson']} / {r['unique_decoding']}"
                  f"  (Johnson commit-phase cap {r['johnson_commit_cap']})")
        return
    rows = options()
    targets = provable_targets()
    pruned = [{"n": n, "log_blowup": 4, "queries": 21, "calldata_bytes": calldata_len(2, 1, n, 4, 21),
               "pruned_bytes_mean": pruned_len(2, 1, n, 4, 21)} for n in (10, 16, 20)]
    if "--json" in sys.argv:
        print(json.dumps({"options_100_conjectured": rows, "provable_100": targets, "pruned_paths": pruned}, indent=1))
        return
    print("pruned Merkle paths (not built):", pruned)
    print("100 conjectured bits, width 2 (Fibonacci), one quotient chunk")
    print(f"{'n':>3} {'blowup':>6} {'pow':>4} {'Q':>4} {'calldata B':>11} {'16/4 gas':>10} {'7623 floor':>11} {'Johnson':>8} {'unique':>7}")
    for r in rows:
        print(f"{r['n']:>3} {2**r['log_blowup']:>6} {r['pow_bits']:>4} {r['queries']:>4} {r['calldata_bytes']:>11,} "
              f"{r['calldata_gas']['standard']:>10,} {r['calldata_gas']['eip7623_floor']:>11,} "
              f"{r['bits']['provable']:>8} {r['bits']['unique_decoding']:>7}")
    print("\n100 provable bits: queries needed per regime, or None if the field caps it")
    for t in targets:
        print(t)


if __name__ == "__main__":
    main()
