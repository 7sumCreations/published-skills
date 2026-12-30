---
name: embed-skills
description: "Put skills inside other skills (embedded skills) and keep every copy up to date. Explains why to do it, when not to, how a parent calls a child, and how one source with generated copies works, with a small tool that makes, refreshes and checks the copies. Use for 'embed this skill', 'make this skill self-contained', 'split this skill into steps', 'one skill that runs other skills', 'are my embedded copies up to date', 'sync my embedded skills', 'where is this skill embedded', or when a skill tells the agent to use another skill by name."
license: GPL-3.0-only
metadata:
  version: 1.1.0
  author: 7sumcreations LLC
---

# Embed skills in skills

An **embedded skill** is a full copy of one skill (the child) inside the folder of another (the parent). The parent decides
**when** to use it; the child knows **how**. The child also lives on its own, and that one folder is the only place where it is
changed.

```
skills/
├── edit-video/                     the parent
│   ├── SKILL.md                    the only SKILL.md in this folder
│   ├── MANIFEST.json               "embeds": [{"name": "add-captions", …}]
│   └── embedded/add-captions/      a generated copy
│       ├── CHILD.md                was SKILL.md
│       ├── scripts/ …
│       └── GENERATED.md            version and checksum
└── add-captions/                   the child: the one source, also used alone
    └── SKILL.md
```

## Why
1. **The parent always works.** A skill that says "use the captions skill" breaks on every machine where that skill is missing,
   older or has another name. A copy inside travels along: one folder, nothing missing.
2. **Only the step in use is read.** The parent stays short and opens a child when it gets there. Everything in one file fills
   the agent's memory with steps it does not need yet.
3. **Each part is used and improved alone.** You can ask for one step only, and a better step reaches every parent.
4. **One truth.** The same text pasted into three skills becomes three different texts. A generated copy cannot drift unseen.

## When not to
- The parent only **mentions** the other skill: write its name, no copy.
- The text makes sense only inside this parent: a file in `references/` is enough.
- The part is a few lines: write them in the parent.
- The child is large and always installed: name it as a requirement instead.
- The step would never be asked for alone **and** no second skill needs it. Each separate skill adds its name and description to
  every chat of every agent.

## The rules
1. **Every embedded skill also has its own folder.** That folder is the source.
2. **Copies are made by the tool, never by hand.** A hand-made copy has no checksum, so nobody can see later which side is newer.
3. **One `SKILL.md` per skill folder.** In a copy it is called `CHILD.md`. Many agents search folders for `SKILL.md` and would
   load the child a second time.
4. **Private and history files stay out of the copy:** lessons, changelog, tests, manifest.
5. **The parent says when, how and what.** For each child: when to open it, the path, what to hand over, what to bring back.
   Without this the agent does not know that the child is there.
6. **A child does not know its parent.** It must work alone. It may say "used by X", but it needs nothing from X.
7. **No circles.** If A carries B, B cannot carry A, at any depth.
8. **After a change to a child, every parent is refreshed in the same commit.** The child and each parent get a new version: in
   `MANIFEST.json`, and in the `SKILL.md` header if the version is there too.

## Start from nothing
No embedded skills yet, or no skills folder in git? Read `references/set-up.md`: the folder, a first example to copy, the list, the
check before every commit, and the lines that make every agent follow the rules.

## Embed a skill
`scripts/embed.py` is in **this** skill's folder; `--root` is the folder that holds all the skills (default: the one this skill is in).

1. Give the child its own folder with a `SKILL.md` that works alone. Is the child a part of a big skill today? Read
   `references/splitting-a-skill.md` first.
2. Each skill has a `MANIFEST.json` with at least its name and version. In the parent's, list the child; `sync` keeps the
   child's version there up to date:
   ```json
   {"name": "edit-video", "version": "2.0.0", "embeds": [{"name": "add-captions", "version": "1.0.0"}]}
   ```
3. Make the copy: `python3 scripts/embed.py sync --root <skills folder>`
4. In the parent's `SKILL.md`, replace sentences such as "use the add-captions skill" with the path of the copy, and add:
   ```markdown
   ## Embedded skills
   - **<child>** (`embedded/<child>/CHILD.md`): open it when the cut is final. Hand over the video and the
     transcript. Bring back the captioned file and any words you were unsure of.
   ```
   With many children, use a table: step, file to read, what comes back. Say "open it when you reach the step, not before".
5. Check the paths. Every path in the parent that points into a child starts with `embedded/<child>/`.
6. `python3 scripts/embed.py check` must say "all copies are fresh". Then commit the child and all its parents together.

## Keep the copies up to date
Run `check` before every commit and before you share or publish.

| It says | Meaning | Do |
|---|---|---|
| fresh | the copy equals the child | nothing |
| missing | listed, not made yet | `sync` |
| stale | the child changed | `sync` |
| edited | somebody improved the **copy** | `sync --pull`: the edit goes to the child, then to every parent |
| conflict | both changed, or the copy was made by hand | compare; merge into the child; delete every copy of it marked edited or conflict; `sync`. The two sides say different things? **Show the owner both, do not choose** |
| unlisted | a copy that the manifest does not name | list it or remove it |
| list | `EMBEDS.md` does not match the manifests | `sync` |

**Edits in a copy are normal.** An agent that works in the parent improves the file it is reading. So the link goes both ways,
and `sync` never overwrites such an edit; it stops and tells you.

`sync` ends with the parents that need a new version number. Nested children are handled: a change travels up through every
level.

**The list: where is each skill embedded?** `EMBEDS.md` in the skills folder names every skill: for each child its parents, for
each parent its children, then the skills with neither. `sync` rewrites it every time and `check` fails when it is out of date, so
nobody keeps it by hand. Read it before you change a child: it shows what else will change. (`map` writes only the list.)

## Order of work when several change
**Children first, then the parent.** A parent with unfinished edits must not be swept into a child's commit. If the parent is
open already, commit it or set it aside first.

## Skills by other people
- Keep their untouched original apart from the copy you change, with source, version and licence.
- Read it as an opponent before you embed it: scripts, network calls, instructions that ask for secrets. An embedded skill has
  the parent's trust and permissions.
- A new version from them is compared with the **old original**, never copied over your changes.

## Before you publish
`check` is clean · every child you ship may be shared under its licence · no private names, paths or keys in the parent **or in any
copy** · a test on a machine that has none of the children installed.

## Does the skills folder have its own generator?
Then use that one and **not** `scripts/embed.py`. The rules are the same; two generators would not recognise each other's copies.
