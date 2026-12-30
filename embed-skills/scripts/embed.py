#!/usr/bin/env python3
# Copyright (C) 2026 7sumcreations LLC
# SPDX-License-Identifier: GPL-3.0-only
"""Make, refresh and check copies of skills inside other skills. Python 3.8+, no packages, no git needed.

  python3 embed.py check [--root DIR]            # say which copies are fresh, stale, edited, in conflict or missing; and whether the list EMBEDS.md is up to date; exit 1 if not
  python3 embed.py sync  [--root DIR] [--pull]   # refresh stale and missing copies, deepest child first
                                                 # and rewrite the list. --pull: first carry an edit made in a copy back into the child's own folder
  python3 embed.py map   [--root DIR]            # only write the list EMBEDS.md: child -> parents, parent -> children, all other skills

DIR holds one folder per skill (default: the folder above this skill). A parent lists its children in MANIFEST.json:
  "embeds": [{"name": "child"}]      (a plain "child" works too)
The copy goes to <parent>/embedded/<child>/. SKILL.md becomes CHILD.md, so the parent folder keeps exactly one SKILL.md.
GENERATED.md in the copy records the child's version and a checksum; the checksum is how an edited copy is noticed.
No copy is overwritten when one is in conflict, or edited without --pull, or when skills embed each other in a circle.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

LEAVE_OUT = {"MANIFEST.json", "CHANGELOG.md", "lessons", "evals", "UPSTREAM.md", "SAFETY.json", "GENERATED.md"}
JUNK = {"__pycache__", ".DS_Store", ".git"}
NAME = re.compile(r"[a-z0-9][a-z0-9-]*\Z")


def die(msg):
    sys.exit(f"STOP, nothing written: {msg}")


def load(root):
    """{skill: (manifest, [child names])} for every folder with a SKILL.md."""
    out = {}
    for d in sorted(root.iterdir()):
        if not (d / "SKILL.md").is_file():
            continue
        f, man = d / "MANIFEST.json", {}
        if f.is_file():
            try:
                man = json.loads(f.read_text(encoding="utf-8"))
            except ValueError as e:
                die(f"{f} is not valid JSON ({e})")
        kids = [e if isinstance(e, str) else e.get("name", "") for e in man.get("embeds") or []]
        for k in kids:
            if not NAME.match(k):      # also keeps "../" out of the path that is rewritten
                die(f"{d.name}: bad child name {k!r}")
        out[d.name] = (man, kids)
    for p, (_, kids) in out.items():
        for k in kids:
            if k not in out:
                die(f"{p} embeds {k}, but {root / k} is not a skill. Give every embedded skill its own folder")
    return out


def order(skills):
    """Children before parents. A circle stops here."""
    done, path = [], []

    def visit(n):
        if n in path:
            die("skills embed each other in a circle: " + " -> ".join(path[path.index(n):] + [n]))
        if n in done:
            return
        path.append(n)
        for k in skills[n][1]:
            visit(k)
        path.pop()
        done.append(n)
    for n in skills:
        visit(n)
    return done


def tree(base, child):
    """{relative path: bytes}. child=True: a skill's own folder, as its copy should look. False: a copy on disk."""
    out = {}
    if not base.is_dir():
        return out
    for f in sorted(base.rglob("*")):
        rel = f.relative_to(base)
        if f.is_symlink():
            die(f"{f} is a link; put the real file in the skill")
        if not f.is_file() or JUNK & set(rel.parts) or rel.parts[0] in LEAVE_OUT:
            continue
        name = rel.as_posix()
        out["CHILD.md" if child and name == "SKILL.md" else name] = f.read_bytes()
    return out


def digest(t):
    h = hashlib.sha256()
    for k in sorted(t):
        h.update(k.encode() + b"\0" + hashlib.sha256(t[k]).digest())
    return h.hexdigest()


def state(root, parent, child):
    dst = root / parent / "embedded" / child
    want, have = tree(root / child, True), tree(dst, False)
    if not have:
        return "missing", want, have
    if want == have:
        return "fresh", want, have
    was = recorded(root, parent, child)
    if not was:                        # copied by hand: nobody knows which side is newer
        return "conflict", want, have
    if digest(have) == was:
        return "stale", want, have
    return ("edited" if digest(want) == was else "conflict"), want, have


def recorded(root, parent, child):
    note = root / parent / "embedded" / child / "GENERATED.md"
    m = re.search(r"checksum: ([0-9a-f]{64})", note.read_text(encoding="utf-8")) if note.is_file() else None
    return m.group(1) if m else None


def write_copy(root, parent, child, want, version):
    dst = root / parent / "embedded" / child
    if dst.exists():
        shutil.rmtree(dst)
    for rel, data in want.items():
        f = dst / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        src = root / child / ("SKILL.md" if rel == "CHILD.md" else rel)
        shutil.copymode(src, f)
    (dst / "GENERATED.md").write_text(
        f"Generated copy of the skill `{child}`{' v' + version if version else ''}. Change `{child}/` itself, then sync.\n\n"
        f"checksum: {digest(want)}\n", encoding="utf-8")


def pull(root, child, want, have):
    """Carry an edit made in a copy back into the child's own folder."""
    for rel, data in have.items():
        if want.get(rel) != data:
            f = root / child / ("SKILL.md" if rel == "CHILD.md" else rel)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
    for rel in set(want) - set(have):
        print(f"  note: {rel} was deleted in the copy; {child}/ keeps it. Delete it there if you meant it")


def pairs(skills, names):
    return [(p, c) for p in names for c in skills[p][1]]


def check(root, skills):
    bad = 0
    for p, c in pairs(skills, order(skills)):
        s = state(root, p, c)[0]
        bad += s != "fresh"
        print(f"{s:9} {p}/embedded/{c}")
    for p in skills:
        e = root / p / "embedded"
        for d in sorted(e.iterdir()) if e.is_dir() else []:
            if d.is_dir() and d.name not in skills[p][1]:
                bad += 1
                print(f"unlisted  {p}/embedded/{d.name}  (not in {p}/MANIFEST.json)")
        extra = [f for f in (root / p).rglob("SKILL.md") if f != root / p / "SKILL.md"]
        for f in extra:
            bad += 1
            print(f"second SKILL.md  {f.relative_to(root)}  (an agent may load it as a skill of its own)")
    f = root / "EMBEDS.md"
    if (f.read_text(encoding="utf-8") if f.is_file() else None) != map_text(skills) and (f.is_file() or any(k for _, k in skills.values())):
        bad += 1
        print("list      EMBEDS.md is missing or out of date: run sync")
    print("all copies are fresh" if not bad else f"{bad} to look at")
    return 1 if bad else 0


def sync(root, skills, do_pull):
    names = order(skills)
    if do_pull:                        # parents first: an edit deep inside a copy travels down one level at a time
        for p, c in pairs(skills, names[::-1]):
            s, want, have = state(root, p, c)
            if s == "conflict":
                sys.exit(f"STOP: {p}/embedded/{c} and {c}/ were both changed (or two copies were, in different ways). Both are still "
                         f"there. Edits shown above as \"pulled\", if any, are in their child already. "
                         f"Merge by hand into {c}/, delete every copy of {c} that check calls edited or conflict, sync again")
            if s == "edited":
                pull(root, c, want, have)
                print(f"pulled    {p}/embedded/{c} -> {c}/")
    held = [(p, c, s) for p, c in pairs(skills, names) for s in [state(root, p, c)[0]] if s in ("edited", "conflict")]
    # after a pull the other parents' copies are only stale, never edited
    if held:
        todo = {"edited": "Edited: run again with --pull", "conflict": "Conflict: merge by hand into the child"}
        die("; ".join(f"{p}/embedded/{c} is {s}" for p, c, s in held) + ". " + ". ".join(todo[k] for k in sorted({h[2] for h in held})))
    changed = []
    for p, c in pairs(skills, names):
        s, want, _ = state(root, p, c)
        v = str(skills[c][0].get("version") or "")
        man, _k = skills[p]
        rec = [e for e in man["embeds"] if isinstance(e, dict) and e.get("name") == c]
        # equal text with an old checksum: the edit was made in this copy and pulled. Without a new note the
        # next change to the child would look like a conflict
        renew = s != "fresh" or recorded(root, p, c) != digest(want)
        if renew:
            write_copy(root, p, c, want, v)
            print(f"{'made' if s == 'missing' else 'refreshed':9} {p}/embedded/{c}")
        if renew or (rec and v and rec[0].get("version") != v):
            if rec and v:
                rec[0]["version"] = v
                (root / p / "MANIFEST.json").write_text(json.dumps(man, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            if p not in changed:
                changed.append(p)
    print("give these parents a new version: " + ", ".join(changed) if changed else "nothing to do")
    return write_map(root, skills)


def map_text(skills):
    kids = {p: k for p, (_, k) in skills.items() if k}
    up = {}
    for p, ks in kids.items():
        for k in ks:
            up.setdefault(k, []).append(p)
    L = ["# Where each skill is embedded", "", "Generated by `embed.py map`. Never edit by hand.", "",
         "| Skill | Has a copy in |", "|---|---|"]
    L += [f"| `{c}` | {', '.join(f'`{p}`' for p in sorted(ps))} |" for c, ps in sorted(up.items())]
    L += ["", "| Parent | Carries |", "|---|---|"]
    L += [f"| `{p}` | {', '.join(f'`{k}`' for k in ks)} |" for p, ks in sorted(kids.items())]
    alone = [f"`{n}`" for n in sorted(skills) if n not in up and n not in kids]
    L += ["", "Not embedded and carrying nothing: " + (", ".join(alone) or "none")]
    return "\n".join(L) + "\n"


def write_map(root, skills):
    (root / "EMBEDS.md").write_text(map_text(skills), encoding="utf-8")
    print(f"wrote {root / 'EMBEDS.md'}")
    return 0


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("cmd", choices=["check", "sync", "map"])
    a.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    a.add_argument("--pull", action="store_true")
    o = a.parse_args()
    root = o.root.resolve()
    if not root.is_dir():
        die(f"no folder {root}")
    skills = load(root)
    order(skills)
    return {"check": lambda: check(root, skills), "sync": lambda: sync(root, skills, o.pull), "map": lambda: write_map(root, skills)}[o.cmd]()


if __name__ == "__main__":
    sys.exit(main())
