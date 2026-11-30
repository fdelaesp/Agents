#!/usr/bin/env python3
"""Estimate how many tokens Claude Code spends at session start on your setup.

Counts what is always in context before you type:
  * the name + description of every skill, agent and command from enabled plugins
  * the same for ~/.claude and <project>/.claude
  * CLAUDE.md / AGENTS.md files (global + project)

Usage:
  python tools/measure_context.py                      # ~/.claude only
  python tools/measure_context.py --project ../my-repo  # plus a project
  python tools/measure_context.py --dir ecc=/path/to/plugin  # any folder

Tokens are estimated as chars / 3.7. Use `/context` inside Claude Code for the
exact number; this script tells you *which file* the tokens come from.
"""
import argparse, glob, json, os, re

TOK = 3.7


def frontmatter(path):
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return os.path.basename(path) + ": " + text[:200]
    body = m.group(1)
    name = re.search(r"^name:\s*(.*)$", body, re.M)
    desc = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|\Z)", body, re.M | re.S)
    n = name.group(1).strip() if name else os.path.basename(os.path.dirname(path))
    d = re.sub(r"\s+", " ", desc.group(1)).strip().strip(">|").strip() if desc else ""
    return f"{n}: {d}"


def listing(root):
    """(count, tokens) per kind for one plugin / .claude folder."""
    out = {}
    pats = {"skills": "skills/*/SKILL.md", "agents": "agents/*.md", "commands": "commands/**/*.md"}
    for kind, pat in pats.items():
        files = glob.glob(os.path.join(root, pat), recursive=True)
        if kind == "skills":  # plugins that keep skills under .claude/skills or a nested dir
            files += glob.glob(os.path.join(root, ".claude", pat))
        lines = [frontmatter(f) for f in files]
        lines = [l for l in lines if l]
        out[kind] = (len(lines), int(sum(len(l) / TOK + 6 for l in lines)))
    return out


def report(label, root):
    r = listing(root)
    tot = sum(t for _, t in r.values())
    print(f"{label:34s} {r['skills'][0]:4d} skills {r['agents'][0]:3d} agents "
          f"{r['commands'][0]:3d} commands  ~{tot:>7,} tok")
    return tot


def file_tokens(label, path):
    if not os.path.isfile(path):
        return 0
    t = int(os.path.getsize(path) / TOK)
    print(f"{label:34s} {'':35s}~{t:>7,} tok")
    return t


def enabled_plugins(home):
    try:
        settings = json.load(open(os.path.join(home, "settings.json")))
        installed = json.load(open(os.path.join(home, "plugins", "installed_plugins.json")))
    except (OSError, ValueError):
        return []
    res = []
    for key, on in settings.get("enabledPlugins", {}).items():
        if on and key in installed.get("plugins", {}):
            res.append((key, installed["plugins"][key][0]["installPath"]))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--home", default=os.path.expanduser("~/.claude"))
    ap.add_argument("--project", action="append", default=[])
    ap.add_argument("--dir", action="append", default=[], help="label=path")
    a = ap.parse_args()
    total = 0
    for key, path in enabled_plugins(a.home):
        total += report("plugin " + key.split("@")[0], path)
    if os.path.isdir(a.home):
        total += report("~/.claude", a.home)
        total += file_tokens("~/.claude/CLAUDE.md", os.path.join(a.home, "CLAUDE.md"))
    for spec in a.dir:
        label, path = spec.split("=", 1)
        total += report(label, path)
    for p in a.project:
        name = os.path.basename(os.path.abspath(p))
        total += report(name + "/.claude", os.path.join(p, ".claude"))
        for f in ("CLAUDE.md", "AGENTS.md", ".claude/CLAUDE.md"):
            total += file_tokens(f"{name}/{f}", os.path.join(p, f))
    print(f"{'TOTAL (estimate)':34s} {'':35s}~{total:>7,} tok")


if __name__ == "__main__":
    main()
