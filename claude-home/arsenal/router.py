#!/usr/bin/env python3
"""Context router: for each prompt, point at the few skills, agents and memory notes it needs.

Nothing is loaded eagerly. The router answers one question per prompt: which nodes of the
arsenal are *significantly* relevant, and prints a short pointer list (name + path) so the
model opens only those. Everything else stays on disk, reachable, but out of context.

GRAPH (python router.py build)
  nodes   skills, agents, commands (plugins, ~/.claude, every project's .claude/), auto-memory
          topic files, and pre-compaction snapshots. Project nodes keep their project scope.
  edges   lexical   shared rare keywords, IDF-weighted
          explicit  markdown links and [[wikilinks]]
          usage     skills/agents used in the same session, weighted by positive PMI
  usage   the prompts that preceded each real Skill/Agent call are folded into that node's
          keywords (TF-IDF against all prompts), so a node matches how you actually ask for it.

QUERY (python router.py query "...")
  1. seeds     BM25 x query-coverage^2 over node keywords
  2. topology  personalized PageRank by local push (Andersen-Chung-Lang): relevance flows from
               the seeds along the edges, so a node close to several matches beats an isolated one
  3. prior     small boost for nodes you use often
  4. test      permutation test: each candidate's score against the same node's scores for a
               pool of real past prompts (the null), then Holm step-down over the candidates
  5. labels    WHITE  significant after Holm       -> "open this"
               GREY   significant alone, not after -> "maybe", the model decides (undetermined)
               BLACK  not significant              -> not mentioned

HOOKS
  hook        UserPromptSubmit: prints WHITE + GREY pointers (max 5, deduped per session)
  precompact  PreCompact: writes a markdown snapshot of the session before compaction
  restore     SessionStart (matcher "compact"): points the session at that snapshot

EVAL (python router.py eval)
  Replays your past sessions. For every real Skill/Agent call it asks: given only the prompt
  that preceded it, where does each method rank the skill that was actually used? Sessions are
  split train/test by hash; usage statistics come from train only. Methods are compared with
  exact McNemar tests, Holm-corrected, and labelled WHITE/GREY/BLACK like any other close call.

Standard library only. Files live in ~/.claude/arsenal/.
"""
import argparse, bisect, collections, glob, html, json, math, os, random, re, sys, time, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arsenal_graph import words, parse, kind_of, owning_skill  # noqa: E402

HOME = os.path.expanduser("~/.claude")
ARS = os.path.join(HOME, "arsenal")
GRAPH = os.path.join(ARS, "router.json")
HANDOFFS = os.path.join(ARS, "handoffs")
STATE = os.path.join(ARS, "state")
SKIP_PARTS = ("/node_modules/", "/.git/", "/test", "/i18n/", "/translations/", "/zh-", "/ja-", "/ko-")
WIKI = re.compile(r"\[\[([^\]|#]+)")
BUCKETS = (6, 12, 25)  # distinct-keyword edges: a prompt is compared only with prompts of similar length
MDLINK = re.compile(r"\(([^)\s]+\.md)\)")
MEMFILE = re.compile(r"[\\/]memory[\\/]([^\\/]+)\.md$", re.I)
RELAY = re.compile(r"<(message|note|cited)\b[^>]*>(.*?)</\1>", re.S)


def slug(path):
    """Claude Code names project folders by replacing every non-alphanumeric char with '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", path or "")


# ---------------------------------------------------------------- transcripts

def prompt_text(d):
    """The user's own words in a transcript line, or None (tool results, meta, system tags)."""
    if d.get("type") != "user" or d.get("isMeta") or d.get("isSidechain"):
        return None
    c = (d.get("message") or {}).get("content")
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None
        c = " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(c, str):
        return None
    c = c.strip()
    m = re.match(r"<command-name>/?([^<]+)</command-name>", c)
    if m:
        return "/" + m.group(1).strip()
    if c.startswith("<"):  # relayed messages arrive wrapped (<message>, <note>, <cited>): keep their text
        inner = [t for _, t in RELAY.findall(c)]
        c = re.sub(r"<[^>]+>", " ", " ".join(inner)).strip()
    if not c:
        return None
    return re.sub(r"\s+", " ", html.unescape(c))[:2000]


def mine(projects=os.path.join(HOME, "projects"), max_files=0):
    """One pass over every transcript: prompts, (prompt -> skill/agent) pairs, sessions, cwds."""
    files = glob.glob(os.path.join(projects, "*", "*.jsonl"))
    files.sort(key=lambda f: os.path.getmtime(f), reverse=True)
    if max_files:
        files = files[:max_files]
    prompts, pairs, sessions, slug_cwd = [], [], collections.defaultdict(set), {}
    for f in files:
        folder = os.path.basename(os.path.dirname(f))
        last, cwd = None, None
        try:
            fh = open(f, encoding="utf-8", errors="ignore")
        except OSError:
            continue
        with fh:
            for line in fh:
                is_call = '"tool_use"' in line and ('"Skill"' in line or '"Agent"' in line or '"Task"' in line
                                                    or ('"Read"' in line and "memory" in line))
                if not is_call and '"user"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                sid = d.get("sessionId") or f
                cwd = cwd or d.get("cwd")
                if is_call and d.get("type") == "assistant" and not d.get("isSidechain"):
                    for b in (d.get("message") or {}).get("content") or []:
                        if not isinstance(b, dict) or b.get("type") != "tool_use":
                            continue
                        inp = b.get("input") or {}
                        if b.get("name") == "Read":  # opening a memory note counts as using it
                            m = MEMFILE.search(str(inp.get("file_path") or ""))
                            t = m.group(1) if m and m.group(1).upper() != "MEMORY" else None
                        else:
                            t = inp.get("skill") if b.get("name") == "Skill" else inp.get("subagent_type")
                        if t:
                            t = str(t).split(":")[-1].strip().lstrip("/")
                            sessions[sid].add(t)
                            if last and not last.startswith("/"):
                                pairs.append({"sid": sid, "target": t, "prompt": last, "cwd": cwd or ""})
                    continue
                p = prompt_text(d)
                if p:
                    last = p
                    if p.startswith("/"):
                        sessions[sid].add(p[1:].split()[0].split(":")[-1])
                    else:
                        prompts.append({"sid": sid, "prompt": p, "cwd": cwd or ""})
        if cwd and folder not in slug_cwd:
            slug_cwd[folder] = cwd
    return {"prompts": prompts, "pairs": pairs, "sessions": {k: sorted(v) for k, v in sessions.items()},
            "slug_cwd": slug_cwd, "files": len(files)}


def is_test(sid, pct=30):
    return zlib.crc32(sid.encode()) % 100 < pct


# ---------------------------------------------------------------- graph build

def collect(slug_cwd):
    """(path, kind, scope) for every node file. scope None = global, else a project slug."""
    out = []
    for d in ("plugins/cache", "plugins/synced", "skills", "agents", "commands"):
        root = os.path.join(HOME, d)
        if os.path.isdir(root):
            out += [(f, None) for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True)]
    for cwd in set(slug_cwd.values()):
        for d in ("skills", "agents", "commands"):
            root = os.path.join(cwd, ".claude", d)
            if os.path.isdir(root):
                out += [(f, slug(cwd)) for f in glob.glob(os.path.join(root, "**", "*.md"), recursive=True)]
    for folder in glob.glob(os.path.join(HOME, "projects", "*", "memory")):
        sc = os.path.basename(os.path.dirname(folder))
        out += [(f, sc) for f in glob.glob(os.path.join(folder, "*.md")) if os.path.basename(f) != "MEMORY.md"]
    for folder in glob.glob(os.path.join(HANDOFFS, "*")):
        out += [(f, os.path.basename(folder)) for f in glob.glob(os.path.join(folder, "*.md"))]
    return out


def node_kind(f):
    p = f.replace("\\", "/")
    if "/memory/" in p:
        return "memory"
    if "/arsenal/handoffs/" in p:
        return "snapshot"
    return kind_of(f)


def bucket(q):
    n = len(set(words(q[:2000])))
    return sum(n > e for e in BUCKETS)


def build_graph(usage, train_only=False, with_usage=True, null_size=300, seed=7):
    files = collect(usage["slug_cwd"])
    nodes, key = [], {}
    for f, scope in files:
        fp = f.replace("\\", "/")
        k = node_kind(f)
        if k not in ("memory", "snapshot"):
            if any(s in fp for s in SKIP_PARTS) or "/docs/" in fp:
                continue
            if os.path.basename(f).upper() in ("README.MD", "LICENSE.MD", "CHANGELOG.MD"):
                continue
            if not fp.endswith("/SKILL.md") and owning_skill(f):
                continue
        try:
            name, desc, heads, links = parse(f)
            body = open(f, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        sig = (name, desc[:120])
        if sig in key:  # same skill vendored in several folders/worktrees: merge scopes
            n = nodes[key[sig]]
            if n["scopes"] is not None:
                n["scopes"] = None if scope is None else sorted(set(n["scopes"]) | {scope})
            continue
        if k in ("memory", "snapshot"):
            heads += " " + body[:1500]
        kw = collections.Counter(words(name.replace("-", " ")) * 3 + words(desc) * 2 + words(heads))
        key[sig] = len(nodes)
        nodes.append({"id": len(nodes), "name": name, "kind": k, "path": os.path.abspath(f),
                      "desc": desc[:200], "kw": dict(kw.most_common(40)), "scopes": None if scope is None else [scope],
                      "uses": 0, "links": [os.path.normpath(os.path.join(os.path.dirname(f), l)) for l in links],
                      "wiki": [w.strip().lower() for w in WIKI.findall(body)]})
    by_name = collections.defaultdict(list)
    for n in nodes:
        by_name[n["name"].lower()].append(n["id"])
        if n["kind"] == "memory":  # memory reads are logged by file name, which may differ from name:
            stem_ = os.path.splitext(os.path.basename(n["path"]))[0].lower()
            if stem_ != n["name"].lower():
                by_name[stem_].append(n["id"])

    pairs = [p for p in usage["pairs"] if not (train_only and is_test(p["sid"]))]
    sessions = {s: t for s, t in usage["sessions"].items() if not (train_only and is_test(s))}
    if with_usage:
        # usage expansion: words that are distinctive of the prompts that led to this node
        pdf = collections.Counter()
        pool = [p for p in usage["prompts"] if not (train_only and is_test(p["sid"]))]
        for p in pool:
            pdf.update(set(words(p["prompt"])))
        P = max(len(pool), 1)
        per = collections.defaultdict(collections.Counter)
        for p in pairs:
            per[p["target"].lower()].update(set(words(p["prompt"])))
        for t, c in per.items():
            for i in by_name.get(t, []):
                n = nodes[i]
                n["uses"] = sum(1 for p in pairs if p["target"].lower() == t)
                top = sorted(((w, k * math.log(P / (1 + pdf[w]))) for w, k in c.items() if k >= 2),
                             key=lambda x: -x[1])[:20]
                for w, s in top:
                    n["kw"][w] = n["kw"].get(w, 0) + min(3, 1 + int(s // 10))
    for n in nodes:
        n["len"] = sum(n["kw"].values())

    df = collections.Counter(w for n in nodes for w in n["kw"])
    N = max(len(nodes), 1)
    idf = {w: math.log(N / c) for w, c in df.items()}
    inv = collections.defaultdict(list)
    for n in nodes:
        for w in n["kw"]:
            if df[w] <= max(3, N // 50):
                inv[w].append(n["id"])
    lex = collections.Counter()
    for w, ids in inv.items():
        for a in ids:
            for b in ids:
                if a < b:
                    lex[(a, b)] += idf[w]
    adj = collections.defaultdict(dict)
    for (a, b), w in lex.items():
        adj[a][b] = adj[b][a] = w
    for n in nodes:  # sparse: 8 strongest lexical neighbours
        adj[n["id"]] = dict(sorted(adj[n["id"]].items(), key=lambda x: -x[1])[:8])
    by_path = {os.path.normcase(n["path"]): n["id"] for n in nodes}
    strong = collections.Counter()
    for n in nodes:
        for l in n.pop("links"):
            j = by_path.get(os.path.normcase(os.path.abspath(l)))
            if j is not None and j != n["id"]:
                strong[tuple(sorted((n["id"], j)))] += 5.0
        for w in n.pop("wiki"):
            for j in by_name.get(w, []):
                if j != n["id"]:
                    strong[tuple(sorted((n["id"], j)))] += 5.0
    if with_usage:  # co-usage: positive pointwise mutual information over sessions
        S = max(len(sessions), 1)
        single, joint = collections.Counter(), collections.Counter()
        for ts in sessions.values():
            ts = sorted({t.lower() for t in ts if t.lower() in by_name})
            single.update(ts)
            joint.update((a, b) for i, a in enumerate(ts) for b in ts[i + 1:])
        for (a, b), c in joint.items():
            if c < 2:
                continue
            pmi = math.log(c * S / (single[a] * single[b]))
            if pmi > 0:
                for i in by_name[a]:
                    for j in by_name[b]:
                        strong[tuple(sorted((i, j)))] += 2.0 * pmi * math.log(1 + c)
    for (a, b), w in strong.items():
        adj[a][b] = adj[a].get(b, 0) + w
        adj[b][a] = adj[b].get(a, 0) + w
    for n in nodes:
        n["nbr"] = {str(j): round(w, 3) for j, w in adj[n["id"]].items()}
    g = {"idf": idf, "avglen": sum(n["len"] for n in nodes) / N, "nodes": nodes, "null": {}, "max": {}, "R": {},
         "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "with_usage": with_usage}
    # null distribution: how high does each node score for a real prompt of similar length that did
    # NOT lead to using it? (prompts that led to a node are left out of that node's null)
    needed = collections.defaultdict(set)
    for p in pairs:
        needed[p["prompt"]].update(by_name.get(p["target"].lower(), []))
    rng = random.Random(seed)
    pool = [(p["prompt"], p["cwd"]) for p in usage["prompts"] if not (train_only and is_test(p["sid"]))]
    by_b = collections.defaultdict(list)
    for q in pool:
        by_b[bucket(q[0])].append(q)
    vocab = sorted(idf)
    weights = [df[w] for w in vocab]  # common words come up more, like in real prompts
    for b in range(len(BUCKETS) + 1):
        qs = by_b.get(b, [])
        if len(qs) < 50:  # too few real prompts this long: random keyword queries of that length
            lo = (0,) + BUCKETS
            n = min(len(vocab), lo[b] + 3)
            qs = [(" ".join(rng.choices(vocab, weights, k=n)), "") for _ in range(null_size)] if vocab else []
        qs = rng.sample(qs, min(null_size, len(qs)))
        null, top = collections.defaultdict(list), []
        for q, cwd in qs:
            skip = needed.get(q, ())
            sc = score(g, q, slug(cwd) if cwd else None)
            for i, v in sc.items():
                if i not in skip:
                    null[i].append(v)
            if not skip:  # prompts that needed nothing: the strongest score they still produce
                top.append(max(sc.values(), default=0.0))
        cap = max(20, len(qs) // 10)  # only the upper tail matters for a p-value below alpha
        g["null"][str(b)] = {str(i): sorted(v)[-cap:] for i, v in null.items()}
        g["max"][str(b)] = sorted(top)
        g["R"][str(b)] = len(qs)
    return g


# ---------------------------------------------------------------- query

def bm25(g, qw):
    idf, avg, k1, b = g["idf"], g["avglen"] or 1, 1.2, 0.5
    seeds = {}
    for n in g["nodes"]:
        s, hit = 0.0, 0
        for w in qw:
            tf = n["kw"].get(w, 0)
            if tf:
                hit += 1
                s += idf.get(w, 0) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * n["len"] / avg))
        if s:
            seeds[n["id"]] = s * (hit / len(qw)) ** 2
    return seeds


def ppr(g, seeds, alpha=0.3, eps=1e-4):
    """Personalized PageRank by local push: only the seeds' neighbourhood is touched."""
    nodes = g["nodes"]
    p, r = collections.defaultdict(float), collections.defaultdict(float, seeds)
    tot = {i: sum(nodes[i]["nbr"].values()) for i in seeds}
    queue = list(seeds)
    while queue:
        u = queue.pop()
        ru = r[u]
        if ru <= eps:
            continue
        r[u] = 0.0
        p[u] += alpha * ru
        nb = nodes[u]["nbr"]
        t = tot.get(u)
        if t is None:
            t = tot[u] = sum(nb.values())
        if not t:
            p[u] += (1 - alpha) * ru
            continue
        push = (1 - alpha) * ru / t
        for v, w in nb.items():
            v = int(v)
            r[v] += push * w
            if r[v] > eps:
                queue.append(v)
    return p


def score(g, q, scope=None, v1=False):
    qw = set(words(q[:2000]))
    if not qw:
        return {}
    seeds = bm25(g, qw)
    if v1:  # previous arsenal_graph.py behaviour: one hop of diffusion
        out = dict(seeds)
        for i, s in seeds.items():
            nb = g["nodes"][i]["nbr"]
            t = sum(nb.values()) or 1
            for j, w in nb.items():
                out[int(j)] = out.get(int(j), 0) + 0.3 * s * w / t
        if scope is not None:
            out = {i: s for i, s in out.items() if in_scope(g["nodes"][i], scope)}
        return out
    out = ppr(g, seeds)
    res = {}
    for i, s in out.items():
        n = g["nodes"][i]
        if n["kind"] == "doc" or (scope is not None and not in_scope(n, scope)):
            continue  # plugin docs only carry edges; nodes of other projects never apply here
        s *= 1 + 0.3 * math.log1p(n["uses"])  # prior: what you actually use
        if scope is not None and n["scopes"] is not None:
            s *= 1.5  # this project's own agents, skills and memory come first
        res[i] = s
    return res


def in_scope(n, cwd_slug):
    return n["scopes"] is None or any(cwd_slug.startswith(s) or s.startswith(cwd_slug) for s in n["scopes"])


def label(g, scores, b=0, k=5, alpha=0.05):
    """Two permutation tests per candidate, then Holm step-down -> WHITE / GREY / BLACK.

    node test: is this score unusual for THIS node, given prompts that didn't need it?
    maxT test: is it higher than the best score ANY node reaches on prompts that needed nothing?
               (Westfall-Young max statistic: stops rare nodes passing on one stray keyword)
    The p-value is the larger of the two (intersection-union test), so both must hold.
    """
    top = sorted(scores.items(), key=lambda x: -x[1])[:k]
    R = g["R"].get(str(b)) or 1
    nb = g["null"].get(str(b), {})
    mx = g.get("max", {}).get(str(b), [])
    res = []
    for i, s in top:
        null = nb.get(str(i), [])
        ge = len(null) - bisect.bisect_left(null, s)  # null prompts scoring >= s (zeros never do)
        p_node = (1 + ge) / (R + 1)
        p_max = (1 + len(mx) - bisect.bisect_left(mx, s)) / (len(mx) + 1) if mx else p_node
        res.append([i, s, max(p_node, p_max), "BLACK"])
    m = len(res)
    for rank, row in enumerate(sorted(res, key=lambda x: x[2])):
        if row[2] <= alpha / (m - rank):
            row[3] = "WHITE"
        else:
            break
    for row in res:
        if row[3] == "BLACK" and row[2] <= alpha:
            row[3] = "GREY"
    return res


def shown_rows(g, rows):
    """What the hook prints: up to 3 WHITE, plus up to 2 GREY settled by precedent (used before)."""
    white = [r for r in rows if r[3] == "WHITE"][:3]
    grey = [r for r in rows if r[3] == "GREY" and g["nodes"][r[0]]["uses"] > 0][:2]
    return white + grey


def load(path=GRAPH):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def route(g, prompt, cwd=None, k=5):
    sc = score(g, prompt, slug(cwd) if cwd else None)
    return label(g, sc, bucket(prompt), k)


# ---------------------------------------------------------------- hooks

def hook_input():
    try:
        return json.load(sys.stdin)
    except ValueError:
        return {}


def emit(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def cmd_hook():
    d = hook_input()
    prompt, sid = (d.get("prompt") or "").strip(), d.get("session_id") or "x"
    if prompt.startswith("/") or len(words(prompt)) < 3 or not os.path.exists(GRAPH):
        return
    g = load()
    os.makedirs(STATE, exist_ok=True)
    st_path = os.path.join(STATE, re.sub(r"[^\w-]", "", sid) + ".json")
    seen = set(json.load(open(st_path))) if os.path.exists(st_path) else set()
    # a GREY node is undetermined; it is settled by precedent: shown only if you have used it before
    rows = [r for r in shown_rows(g, route(g, prompt, d.get("cwd"))) if r[0] not in seen]
    if not rows:
        return
    lines = ["arsenal router (Holm-tested against your past prompts; open only what the task needs):"]
    for i, s, p, lab in rows:
        n = g["nodes"][i]
        lines.append(f"- {'likely' if lab == 'WHITE' else 'maybe'}: [{n['kind']}] {n['name']} :: {n['path']}")
    emit("UserPromptSubmit", "\n".join(lines))
    json.dump(sorted(seen | {r[0] for r in rows}), open(st_path, "w"))
    for f in glob.glob(os.path.join(STATE, "*.json")):  # forget sessions older than a week
        if time.time() - os.path.getmtime(f) > 7 * 86400:
            try:
                os.remove(f)
            except OSError:
                pass


def snapshot(transcript, cwd, sid, trigger=""):
    prompts, edits, cmds, used, todos, last = [], collections.OrderedDict(), [], [], None, ""
    pending = {}  # tool_use id -> file path, counted once its result comes back without an error
    with open(transcript, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") == "user" and isinstance((d.get("message") or {}).get("content"), list):
                for b in d["message"]["content"]:
                    if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                        f = pending.pop(b["tool_use_id"])
                        if not b.get("is_error"):
                            edits[f] = edits.get(f, 0) + 1
            p = prompt_text(d)
            if p:
                if not p.startswith("This session is being continued from a previous conversation"):
                    prompts.append(p)  # an earlier compaction summary is already in context
                continue
            if d.get("type") != "assistant" or d.get("isSidechain"):
                continue
            for b in (d.get("message") or {}).get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and b.get("text", "").strip():
                    last = b["text"].strip()
                if b.get("type") != "tool_use":
                    continue
                nm, inp = b.get("name"), b.get("input") or {}
                if nm in ("Edit", "Write", "MultiEdit", "NotebookEdit") and inp.get("file_path"):
                    pending[b.get("id")] = inp["file_path"]
                elif nm in ("Bash", "PowerShell") and inp.get("command"):
                    cmds.append(inp["command"].strip().splitlines()[0][:160])
                elif nm in ("Skill", "Agent", "Task"):
                    used.append(str(inp.get("skill") or inp.get("subagent_type") or ""))
                elif nm == "TodoWrite":
                    todos = inp.get("todos")
    ts = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    first = prompts[0] if prompts else ""
    flat = lambda t: re.sub(r"\s+", " ", t)
    out = [f"---\nname: snapshot-{ts}-{sid[:8]}",
           f"description: Pre-compaction snapshot. Original ask: {flat(first)[:150]}",
           f"metadata:\n  session: {sid}\n  cwd: {cwd}\n  trigger: {trigger}\n---\n",
           "# Session snapshot before compaction\n", "## Original ask\n", first[:1500] + "\n"]
    if len(prompts) > 1:
        out.append("## Later requests (newest last)\n")
        out += [f"- {flat(p)[:400]}" for p in prompts[1:][-20:]]
        out.append("")
    if edits:
        out.append("## Files changed\n")
        out += [f"- {f} ({c} edits)" for f, c in edits.items()]
        out.append("")
    if todos:
        out.append("## Task list\n")
        out += [f"- [{t.get('status', '')}] {t.get('content', '')}" for t in todos if isinstance(t, dict)]
        out.append("")
    if used:
        out.append("## Skills and agents used\n")
        out.append(", ".join(sorted(set(u for u in used if u))) + "\n")
    if cmds:
        out.append("## Last commands\n")
        out += [f"- `{c}`" for c in cmds[-10:]]
        out.append("")
    if last:
        out.append("## Last thing Claude said\n")
        out.append(last[:1500] + "\n")
    folder = os.path.join(HANDOFFS, slug(cwd) or "unknown")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{ts}-{sid[:8]}.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path


def cmd_precompact():
    d = hook_input()
    tp = d.get("transcript_path")
    if tp and os.path.exists(tp):
        snapshot(tp, d.get("cwd") or "", d.get("session_id") or "x", d.get("trigger") or "")


def cmd_refresh():
    """SessionStart (startup): rebuild the graph in the background when it is a day old. Never blocks."""
    try:
        if time.time() - os.path.getmtime(GRAPH) < 86400:
            return
    except OSError:
        pass
    import subprocess
    lock = os.path.join(ARS, "build.lock")
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 3600:
        return  # a build is already running
    os.makedirs(ARS, exist_ok=True)
    open(lock, "w").close()
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "build", "--unlock"], creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=os.name != "nt")


def cmd_restore():
    d = hook_input()
    sid, cwd = d.get("session_id") or "", d.get("cwd") or ""
    hits = sorted(glob.glob(os.path.join(HANDOFFS, slug(cwd) or "unknown", f"*-{sid[:8]}.md")))
    if sid and hits:
        emit("SessionStart", f"Before this compaction a snapshot of the session was saved: {hits[-1]} "
                             "(original ask, later requests, files changed, task list). Read it if the summary "
                             "lacks a detail you need.")


# ---------------------------------------------------------------- eval

def mcnemar(b, c):
    """Exact two-sided McNemar p-value from the discordant counts."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def holm(ps, alpha=0.05):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    rej = [False] * len(ps)
    for rank, i in enumerate(order):
        if ps[i] <= alpha / (len(ps) - rank):
            rej[i] = True
        else:
            break
    return rej


def cmd_eval(a):
    t0 = time.time()
    u = mine(max_files=a.max_files)
    print(f"mined {u['files']} transcripts: {len(u['prompts'])} prompts, {len(u['pairs'])} prompt->skill/agent pairs "
          f"({time.time() - t0:.0f}s)")
    lex = build_graph(u, train_only=True, with_usage=False, null_size=a.null)
    full = build_graph(u, train_only=True, with_usage=True, null_size=a.null)
    names = {}
    for n in full["nodes"]:
        names.setdefault(n["name"].lower(), set()).add(n["id"])
    test = [p for p in u["pairs"] if is_test(p["sid"]) and p["target"].lower() in names]
    missing = sum(1 for p in u["pairs"] if is_test(p["sid"]) and p["target"].lower() not in names)
    print(f"test pairs: {len(test)} (another {missing} name a skill/agent that is not on disk any more)")
    methods = {"v1 keyword+1hop": (lex, True), "v2 topology (PPR)": (lex, False), "v2 + usage stats": (full, False)}
    ranks = {m: [] for m in methods}
    white_hit = grey_hit = fired_t = right_t = 0
    for p in test:
        sc_slug = slug(p["cwd"])
        for m, (g, v1) in methods.items():
            sc = score(g, p["prompt"], sc_slug, v1=v1)
            order = [i for i, _ in sorted(sc.items(), key=lambda x: -x[1])]
            tgt = {i for i in names[p["target"].lower()] if i < len(g["nodes"])}
            r = next((k + 1 for k, i in enumerate(order[:50]) if i in tgt), None)
            ranks[m].append(r)
            if m == "v2 + usage stats":
                rows = label(g, sc, bucket(p["prompt"]))
                lab = {i: l for i, _, _, l in rows}
                white_hit += any(lab.get(i) == "WHITE" for i in tgt)
                grey_hit += any(lab.get(i) == "GREY" for i in tgt)
                shown = shown_rows(g, rows)
                fired_t += bool(shown)
                right_t += bool(shown) and any(r[0] in tgt for r in shown)
    n = len(test) or 1
    print(f"\n{'method':22s} {'hit@1':>6s} {'hit@3':>6s} {'MRR':>6s}")
    hit3 = {}
    for m, rs in ranks.items():
        h1 = sum(1 for r in rs if r and r <= 1)
        h3 = [bool(r and r <= 3) for r in rs]
        hit3[m] = h3
        mrr = sum(1 / r for r in rs if r) / n
        print(f"{m:22s} {h1 / n:6.1%} {sum(h3) / n:6.1%} {mrr:6.3f}")
    pairs_cmp = [("v2 + usage stats", "v1 keyword+1hop"), ("v2 topology (PPR)", "v1 keyword+1hop"),
                 ("v2 + usage stats", "v2 topology (PPR)")]
    ps = []
    for x, y in pairs_cmp:
        b = sum(1 for i, j in zip(hit3[x], hit3[y]) if i and not j)
        c = sum(1 for i, j in zip(hit3[x], hit3[y]) if j and not i)
        ps.append((b, c, mcnemar(b, c)))
    rej = holm([p for _, _, p in ps])
    print("\nhit@3 comparisons (exact McNemar, Holm-corrected):")
    for (x, y), (b, c, p), r in zip(pairs_cmp, ps, rej):
        lab = ("WHITE" if b > c else "BLACK") if r else "GREY"
        print(f"  {lab:5s} {x} vs {y}: wins {b}, losses {c}, p={p:.4g}")
    print(f"\ngate on test pairs: the used skill was WHITE {white_hit / n:.1%}, GREY {grey_hit / n:.1%}; "
          f"the hook fired on {fired_t / n:.0%} of them and was right {right_t / max(fired_t, 1):.0%} of those times")
    asked = {p["prompt"] for p in u["pairs"]}
    no_call = [p for p in u["prompts"] if is_test(p["sid"]) and p["prompt"] not in asked][:400]
    fired, chars = 0, 0
    for p in no_call:
        rows = shown_rows(full, label(full, score(full, p["prompt"], slug(p["cwd"])), bucket(p["prompt"])))
        if rows:
            fired += 1
            chars += sum(len(full["nodes"][i]["path"]) + len(full["nodes"][i]["name"]) + 20 for i, *_ in rows[:5])
    m = len(no_call) or 1
    print(f"cost on prompts that used no skill/agent: fires on {fired / m:.0%}, about {chars / m / 3.7:.0f} tokens per prompt")
    print(f"({time.time() - t0:.0f}s)")


# ---------------------------------------------------------------- main

def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--out", default=GRAPH); b.add_argument("--max-files", type=int, default=0)
    b.add_argument("--null", type=int, default=300)
    q = sub.add_parser("query"); q.add_argument("text"); q.add_argument("--cwd"); q.add_argument("-k", type=int, default=5)
    e = sub.add_parser("eval"); e.add_argument("--max-files", type=int, default=0); e.add_argument("--null", type=int, default=300)
    b.add_argument("--unlock", action="store_true", help=argparse.SUPPRESS)
    for h in ("hook", "precompact", "restore", "refresh"):
        sub.add_parser(h)
    a = ap.parse_args()
    if a.cmd in ("hook", "precompact", "restore", "refresh"):
        try:  # a hook must never break the session
            {"hook": cmd_hook, "precompact": cmd_precompact, "restore": cmd_restore, "refresh": cmd_refresh}[a.cmd]()
        except Exception:
            pass
        return 0
    if a.cmd == "build":
        t0 = time.time()
        u = mine(max_files=a.max_files)
        g = build_graph(u, null_size=a.null)
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        tmp = a.out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(g, fh)
        os.replace(tmp, a.out)  # hooks reading the old graph never see a half-written file
        if a.unlock:
            try:
                os.remove(os.path.join(ARS, "build.lock"))
            except OSError:
                pass
        kinds = collections.Counter(n["kind"] for n in g["nodes"])
        edges = sum(len(n["nbr"]) for n in g["nodes"]) // 2
        print(f"router graph: {len(g['nodes'])} nodes {dict(kinds)}, {edges} edges, null per length {g['R']}, "
              f"usage from {len(u['pairs'])} calls in {u['files']} transcripts ({time.time() - t0:.0f}s) -> {a.out}")
    elif a.cmd == "query":
        g = load()
        rows = route(g, a.text, a.cwd, a.k)
        if not any(r[3] != "BLACK" for r in rows):
            print("no significant match: work without loading anything from the arsenal")
        for i, s, p, lab in rows:
            n = g["nodes"][i]
            print(f"{lab:5s} p={p:.3f}  [{n['kind']}] {n['name']} :: {n['path']}")
    elif a.cmd == "eval":
        cmd_eval(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
