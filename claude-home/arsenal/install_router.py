#!/usr/bin/env python3
"""Register the context router's hooks in ~/.claude/settings.json (you run this; it never runs itself).

  python install_router.py            # dry run: prints what it would add, writes nothing
  python install_router.py --apply    # back up settings.json, then add the hooks
  python install_router.py --undo     # restore the newest backup made by --apply

Hooks added (each skipped if a router.py hook is already there):
  UserPromptSubmit           router.py hook        short pointer list of significantly relevant skills/memory
  PreCompact                 router.py precompact  markdown snapshot of the session before compaction
  SessionStart "compact"     router.py restore     points the compacted session at its snapshot
  SessionStart "startup"     router.py refresh     rebuilds the graph in the background once a day

Nothing else in settings.json is touched. Standard library only.
"""
import argparse, glob, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROUTER = os.path.join(HERE, "router.py")
SETTINGS = os.path.expanduser("~/.claude/settings.json")
BACKUPS = os.path.expanduser("~/.claude/backups")


def cmd(sub):
    return f'"{sys.executable}" "{ROUTER}" {sub}'


WANT = [("UserPromptSubmit", None, "hook", 15), ("PreCompact", None, "precompact", 30),
        ("SessionStart", "compact", "restore", 10), ("SessionStart", "startup", "refresh", 10)]


def plan(settings):
    hooks = settings.get("hooks", {})
    todo = []
    for event, matcher, sub, timeout in WANT:
        present = any("router.py" in h.get("command", "") and h.get("command", "").rstrip().endswith(" " + sub)
                      for grp in hooks.get(event, []) for h in grp.get("hooks", []))
        if not present:
            grp = {"hooks": [{"type": "command", "command": cmd(sub), "timeout": timeout}]}
            if matcher:
                grp = {"matcher": matcher, **grp}
            todo.append((event, grp))
    return todo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--undo", action="store_true")
    ap.add_argument("--file", default=SETTINGS)
    ap.add_argument("--backup-dir", default=BACKUPS)
    a = ap.parse_args()
    if a.undo:
        bk = sorted(glob.glob(os.path.join(a.backup_dir, "settings.pre-router-*.json")))
        if not bk:
            print("no backup found")
            return 1
        shutil.copyfile(bk[-1], a.file)
        print(f"restored {bk[-1]} -> {a.file}")
        return 0
    with open(a.file, encoding="utf-8") as fh:
        settings = json.load(fh)
    todo = plan(settings)
    if not todo:
        print("nothing to add: the router hooks are already installed")
        return 0
    for event, grp in todo:
        print(f"add {event}{' [' + grp['matcher'] + ']' if 'matcher' in grp else ''}: {grp['hooks'][0]['command']}")
    if not a.apply:
        print("\ndry run: nothing written. Run again with --apply.")
        return 0
    os.makedirs(a.backup_dir, exist_ok=True)
    bk = os.path.join(a.backup_dir, time.strftime("settings.pre-router-%Y%m%d-%H%M%S.json"))
    shutil.copyfile(a.file, bk)
    hooks = settings.setdefault("hooks", {})
    for event, grp in todo:
        hooks.setdefault(event, []).append(grp)
    text = json.dumps(settings, indent=2, ensure_ascii=False)
    json.loads(text)
    tmp = a.file + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    os.replace(tmp, a.file)
    print(f"\nbacked up to {bk}\nhooks added. If the graph isn't built yet: python \"{ROUTER}\" build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
