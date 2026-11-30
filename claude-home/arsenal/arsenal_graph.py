#!/usr/bin/env python3
"""Knowledge graph over the arsenal, so skills load on demand instead of eagerly.

Every skill / agent / command / doc becomes a node (name, description, path,
keywords). Nodes are linked when they share rare keywords (weighted by IDF) or
when one file links to another. A query scores nodes by keyword match, then
spreads that score one hop along the edges (personalized PageRank, 1 step), so
a task pulls in a small relevant subgraph, never the whole arsenal.

  python arsenal_graph.py build                 # default roots: ~/.claude plugins cache, skills, agents, commands
  python arsenal_graph.py build ROOT [ROOT ...] [--out graph.json]
  python arsenal_graph.py query "scrape a site behind cloudflare" [-k 5]
  python arsenal_graph.py stats

Standard library only. Default graph path: ~/.claude/arsenal/graph.json
"""
import argparse, collections, glob, json, math, os, re, sys

DEFAULT = os.path.expanduser("~/.claude/arsenal/graph.json")
STOP = set("""a an and are as at be by can for from has have how i if in into is it its
of on or so that the this to use used uses using via when where which while with you your
not no do does any all more most other only one two also then than them they these those
skill skills agent agents command commands claude file files user users task tasks run
trigger triggers e g eg etc should must will may would like just get make need""".split())


def stem(w):
    for suf in ("ations", "ation", "ings", "ing", "ies", "ers", "er", "es", "ed", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def words(text):
    return [stem(w) for w in re.findall(r"[a-z][a-z0-9+#-]{1,}", text.lower()) if w not in STOP]


def parse(path):
    text = open(path, encoding="utf-8", errors="ignore").read()
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)", text, re.S)
    head, body = (m.group(1), m.group(2)) if m else ("", text)
    name = re.search(r"^name:\s*(.*)$", head, re.M)
    desc = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|\Z)", head, re.M | re.S)
    name = name.group(1).strip() if name else os.path.splitext(os.path.basename(path))[0]
    if name == "SKILL":
        name = os.path.basename(os.path.dirname(path))
    desc = re.sub(r"\s+", " ", desc.group(1)).strip().strip(">|").strip() if desc else body.strip()[:300]
    heads = " ".join(re.findall(r"^#+\s*(.*)$", body, re.M))[:600]
    links = re.findall(r"\(([^)\s]+\.md)\)", body)
    return name, desc, heads, links


def kind_of(path):
    p = path.replace("\\", "/")
    if p.endswith("/SKILL.md"):
        return "skill"
    parent = p.split("/")[-2] if "/" in p else ""
    if parent in ("agents", "commands"):
        return parent[:-1]
    return "doc"


def owning_skill(path):
    d = os.path.dirname(path)
    for _ in range(4):
        if os.path.isfile(os.path.join(d, "SKILL.md")) and os.path.join(d, "SKILL.md") != path:
            return d
        d = os.path.dirname(d)
    return None


def build(roots, out):
    nodes, seen = [], set()
    for root in roots:
        for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
            fp = f.replace("\\", "/")
            if any(s in fp for s in ("/node_modules/", "/.git/", "/test", "/i18n/", "/translations/", "/docs/", "/zh-", "/ja-", "/ko-")):
                continue
            if os.path.basename(f).upper() in ("README.MD", "LICENSE.MD", "CHANGELOG.MD"):
                continue
            if not f.endswith("/SKILL.md") and owning_skill(f):
                continue  # supporting file of a skill: reachable from the skill, not a node
            try:
                name, desc, heads, links = parse(f)
            except OSError:
                continue
            if (name, desc[:120]) in seen:  # same skill vendored in several folders
                continue
            seen.add((name, desc[:120]))
            if f.endswith("SKILL.md"):
                extra = [parse(r)[2] for r in glob.glob(os.path.join(os.path.dirname(f), "references", "**", "*.md"), recursive=True)]
                heads += " " + " ".join(extra)[:1500]
            kw = collections.Counter(words(name.replace("-", " ")) * 3 + words(desc) * 2 + words(heads))
            nodes.append({"id": len(nodes), "name": name, "kind": kind_of(f), "path": os.path.abspath(f),
                          "desc": desc[:300], "kw": dict(kw.most_common(40)), "len": sum(kw.values()),
                          "links": [os.path.normpath(os.path.join(os.path.dirname(f), l)) for l in links]})
    df = collections.Counter(w for n in nodes for w in n["kw"])
    N = max(len(nodes), 1)
    idf = {w: math.log(N / c) for w, c in df.items()}
    # edges: shared rare keywords (inverted index keeps this ~linear) + explicit links
    inv = collections.defaultdict(list)
    for n in nodes:
        for w in n["kw"]:
            if df[w] <= max(3, N // 50):
                inv[w].append(n["id"])
    weight = collections.Counter()
    for w, ids in inv.items():
        for i in ids:
            for j in ids:
                if i < j:
                    weight[(i, j)] += idf[w]
    by_path = {n["path"]: n["id"] for n in nodes}
    for n in nodes:
        for l in n["links"]:
            j = by_path.get(os.path.abspath(l))
            if j is not None and j != n["id"]:
                weight[tuple(sorted((n["id"], j)))] += 5.0
    adj = collections.defaultdict(dict)
    for (i, j), w in weight.items():
        adj[i][j] = adj[j][i] = round(w, 3)
    for n in nodes:  # keep the 8 strongest neighbours: sparse graph, cheap queries
        n["nbr"] = dict(sorted(adj[n["id"]].items(), key=lambda x: -x[1])[:8])
        del n["links"]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    avg = sum(n["len"] for n in nodes) / N
    json.dump({"idf": idf, "avglen": avg, "nodes": nodes}, open(out, "w"))
    print(f"graph: {len(nodes)} nodes, {sum(len(n['nbr']) for n in nodes)//2} edges -> {out}")


def query(q, k, path, alpha=0.3):
    g = json.load(open(path))
    idf, nodes, avg = g["idf"], g["nodes"], g.get("avglen", 50)
    qw = set(words(q))
    seed = {}
    k1, b = 1.2, 0.5
    for n in nodes:  # BM25, times query coverage so nodes matching more of the ask win
        s, hit = 0.0, 0
        for w in qw:
            tf = n["kw"].get(w, 0)
            if tf:
                hit += 1
                s += idf.get(w, 0) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * n["len"] / avg))
        if s:
            seed[n["id"]] = s * (hit / len(qw)) ** 2
    score = dict(seed)
    for i, s in seed.items():  # one hop of score diffusion along the edges
        tot = sum(nodes[i]["nbr"].values()) or 1
        for j, w in nodes[i]["nbr"].items():
            score[int(j)] = score.get(int(j), 0) + alpha * s * w / tot
    top = sorted(score.items(), key=lambda x: -x[1])[:k]
    if not top:
        print("no match: answer without loading anything from the arsenal")
        return []
    best = top[0][1]
    if len(top) > 1 and top[1][1] / best > 0.9:
        print("close call: top matches score within 10%. Read both descriptions before choosing; don't guess.")
    for i, s in top:
        n = nodes[i]
        print(f"{s / best:4.2f}  [{n['kind']}] {n['name']} :: {n['path']}\n      {n['desc'][:160]}")
    return top


def main():
    try:  # Windows consoles default to cp1252 and crash on non-Latin descriptions
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("roots", nargs="*"); b.add_argument("--out", default=DEFAULT)
    q = sub.add_parser("query"); q.add_argument("text"); q.add_argument("-k", type=int, default=5)
    q.add_argument("--graph", default=DEFAULT)
    s = sub.add_parser("stats"); s.add_argument("--graph", default=DEFAULT)
    a = ap.parse_args()
    if a.cmd == "build":
        home = os.path.expanduser("~/.claude")
        roots = a.roots or [os.path.join(home, d) for d in ("plugins/cache", "skills", "agents", "commands")
                            if os.path.isdir(os.path.join(home, d))]
        build(roots, a.out)
    elif a.cmd == "query":
        query(a.text, a.k, a.graph)
    else:
        g = json.load(open(a.graph))
        print(collections.Counter(n["kind"] for n in g["nodes"]))


if __name__ == "__main__":
    sys.exit(main())
