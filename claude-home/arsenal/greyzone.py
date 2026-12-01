#!/usr/bin/env python3
"""Grey-zone decision rule: never settle a near-coin-flip by guessing.

Every choice is meant to come out black or white, but when the evidence sits
near 50/50 it looks grey. A 51/49 split is a real difference only if it
survives the error control; otherwise it is labelled UNDETERMINED (the third
value of Calculemus's grounded labeling) and resolved from precedents, not by
picking one.

  # 1. compare options: "name:successes/trials" (tests passed, reviews ok, ...)
  python greyzone.py decide A:41/50 B:37/50 C:30/50 [--alpha 0.05]

  # 2. a close call: resample similar past cases to see if the gap is real
  python greyzone.py precedent --file .claude/precedents.jsonl --tags auth,api A B

  # 3. record how it turned out, so the next close call has a precedent
  python greyzone.py record --file .claude/precedents.jsonl --tags auth,api --choice A --ok 1

Labels: WHITE = choose it (significantly better than every rival after Holm),
BLACK = rejected (significantly worse than the leader), GREY = undetermined.
Standard library only.
"""
import argparse, json, math, os, random, sys


def norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def two_prop_p(s1, n1, s2, n2):
    """Two-sided p-value for H0: p1 == p2 (pooled z-test)."""
    if n1 == 0 or n2 == 0:
        return 1.0
    p = (s1 + s2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) or 1e-12
    return 2 * norm_sf(abs(s1 / n1 - s2 / n2) / se)


def holm(pvals, alpha):
    """Holm step-down. Returns list of booleans: rejected (= significant)."""
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    rej = [False] * len(pvals)
    m = len(pvals)
    for rank, i in enumerate(order):
        if pvals[i] <= alpha / (m - rank):
            rej[i] = True
        else:
            break  # step-down: once one fails, every larger p fails too
    return rej


def wilson(s, n, z=1.96):
    if n == 0:
        return 0.0, 1.0
    p = s / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def decide(opts, alpha=0.05, quiet=False):
    """opts: {name: (successes, trials)} -> {name: label}, leader."""
    rate = {k: s / n if n else 0 for k, (s, n) in opts.items()}
    leader = max(rate, key=rate.get)
    rivals = [k for k in opts if k != leader]
    ps = [two_prop_p(*opts[leader], *opts[k]) for k in rivals]
    sig = holm(ps, alpha) if ps else []
    labels = {k: ("BLACK" if r else "GREY") for k, r in zip(rivals, sig)}
    labels[leader] = "WHITE" if all(sig) else "GREY"
    if not quiet:
        for k in sorted(opts, key=lambda k: -rate[k]):
            lo, hi = wilson(*opts[k])
            p = "" if k == leader else f"  p={ps[rivals.index(k)]:.4f}"
            print(f"{labels[k]:5s}  {k:12s} {rate[k]:6.1%}  95%CI [{lo:.2f},{hi:.2f}]{p}")
        if labels[leader] == "GREY":
            close = [k for k in rivals if labels[k] == "GREY"]
            print(f"\nUNDETERMINED: {leader} vs {', '.join(close)} is a coin flip at Holm alpha={alpha}.")
            print("Do not guess. Resolve with precedents (greyzone.py precedent), more evidence, or ask.")
    return labels, leader


def load(path):
    if not os.path.isfile(path):
        return []
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def precedent(path, tags, choices, alpha=0.05, sims=4000, seed=7):
    """Weight past cases by similarity, bootstrap the success-rate gap."""
    rows = [r for r in load(path) if r.get("choice") in choices]
    w = [(r, jaccard(tags, r.get("tags", []))) for r in rows]
    w = [(r, s) for r, s in w if s > 0]
    if not w:
        print("No similar precedents. The call stays GREY: gather evidence or ask the person.")
        return None
    rng = random.Random(seed)
    pool = [r for r, _ in w]
    weights = [s for _, s in w]
    wins = {c: 0 for c in choices}
    for _ in range(sims):  # simulate many 'worlds' built from the similar precedents
        sample = rng.choices(pool, weights=weights, k=len(pool))
        rate = {}
        for c in choices:
            got = [r["ok"] for r in sample if r["choice"] == c]
            rate[c] = (sum(got) + 1) / (len(got) + 2)  # Laplace: unseen != 0%
        wins[max(rate, key=rate.get)] += 1
    m = len(choices)
    # P(not best) per choice acts as an error rate; Holm over the m choices
    p_not_best = {c: 1 - wins[c] / sims for c in choices}
    best = min(p_not_best, key=p_not_best.get)
    threshold = alpha / m  # Holm's first, strictest step
    eff_n = sum(weights) ** 2 / sum(x * x for x in weights)
    print(f"{len(pool)} similar precedents (effective n={eff_n:.1f}), {sims} simulations")
    for c in sorted(choices, key=lambda c: p_not_best[c]):
        print(f"  {c:12s} best in {wins[c] / sims:6.1%} of simulations")
    if p_not_best[best] <= threshold:
        print(f"WHITE: {best} (error {p_not_best[best]:.4f} <= {threshold:.4f}).")
        return best
    print(f"Still GREY (best={best}, error {p_not_best[best]:.3f} > {threshold:.4f}). "
          "Precedents lean that way but don't settle it: say so, pick the reversible option, record the outcome.")
    return None


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decide"); d.add_argument("opts", nargs="+"); d.add_argument("--alpha", type=float, default=0.05)
    p = sub.add_parser("precedent"); p.add_argument("choices", nargs="+")
    p.add_argument("--file", default=".claude/precedents.jsonl"); p.add_argument("--tags", default="")
    p.add_argument("--alpha", type=float, default=0.05)
    r = sub.add_parser("record"); r.add_argument("--file", default=".claude/precedents.jsonl")
    r.add_argument("--tags", default=""); r.add_argument("--choice", required=True)
    r.add_argument("--ok", type=int, choices=(0, 1), required=True); r.add_argument("--note", default="")
    a = ap.parse_args()
    if a.cmd == "decide":
        opts = {}
        for o in a.opts:
            name, frac = o.rsplit(":", 1)
            s, n = frac.split("/")
            opts[name] = (int(s), int(n))
        decide(opts, a.alpha)
    elif a.cmd == "precedent":
        precedent(a.file, [t for t in a.tags.split(",") if t], a.choices, a.alpha)
    else:
        os.makedirs(os.path.dirname(os.path.abspath(a.file)), exist_ok=True)
        with open(a.file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"tags": [t for t in a.tags.split(",") if t], "choice": a.choice,
                                "ok": a.ok, "note": a.note}) + "\n")
        print("recorded")


if __name__ == "__main__":
    sys.exit(main())
