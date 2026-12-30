# Set up embedded skills from nothing

For a skills folder that has no embedded skills yet. About ten minutes. You need Python 3.8 or newer; git is strongly advised.

## 1. One folder that holds every skill
```
my-skills/              a git repository
├── EMBEDS.md           the list; the tool writes it
├── embed-skills/       this skill
├── add-captions/       SKILL.md + MANIFEST.json
└── edit-video/         SKILL.md + MANIFEST.json
```
Your agent's own folder (for Claude Code `.claude/skills/` in the home folder) may be that folder. Is it another folder? Then make
one link per skill from the agent's folder to `my-skills/`, so every agent reads the same files. Keep one real copy only.

In the commands below, `E` is the tool and `R` is the skills folder:
```bash
R=~/my-skills; E="$R/embed-skills/scripts/embed.py"
```

## 2. Give every skill a manifest
`MANIFEST.json` next to `SKILL.md`. For a skill that carries nothing:
```json
{"name": "add-captions", "version": "1.0.0", "embeds": []}
```
A skill without one still works, but then nobody can see which version a copy was made from.

## 3. The first embedding
Choose a parent that already says "use the … skill". In its manifest:
```json
{"name": "edit-video", "version": "1.0.0", "embeds": [{"name": "add-captions", "version": "1.0.0"}]}
```
```bash
python3 "$E" sync --root "$R"      # makes the copy and writes EMBEDS.md
python3 "$E" check --root "$R"     # must say: all copies are fresh
```
Then tell the parent's `SKILL.md` when to open `embedded/add-captions/CHILD.md`, what to hand over and what comes back. Without that
text the copy is never read.

## 4. A check before every commit
Save this as `.git/hooks/pre-commit` in the skills repository and make it executable (`chmod +x`). Is there a pre-commit file
already? Add the last line to it.
```sh
#!/bin/sh
# Stops a commit while a copy or the list is out of date. It changes nothing.
R="$(git rev-parse --show-toplevel)"
python3 "$R/embed-skills/scripts/embed.py" check --root "$R" || exit 1
```
It only checks, and it looks at the files on disk: `git add` everything `sync` changed. A hook that also repaired and added files could put somebody's half-finished edit in your commit. Git does not copy
hooks to other computers: set it up once on each.

## 5. Tell every agent
Agents edit the file they are reading, and that is often a copy. Put this in the instructions file of the skills repository
(`CLAUDE.md`, `AGENTS.md` or what your agent reads):
```markdown
- `EMBEDS.md` says where each skill is embedded. Read it before you change a skill.
- Change a skill in its own folder, not in `embedded/`.
- After a change: raise the version, run `python3 embed-skills/scripts/embed.py sync --root .`, raise the version of the parents it
  names, `sync` again until it names none, and commit the skill, its parents and `EMBEDS.md` together.
- `sync` says edited or conflict? Follow the table in `embed-skills/SKILL.md`. Never delete a copy to make the message go away.
```

## 6. Try it once
Change one word in `add-captions/SKILL.md` and commit: the hook must stop you and say `stale`. Run `sync`, add the files, commit
again: it goes through, and the word is in the copy inside `edit-video/`. Now you know that it works.

## Every day after that
Change the child → raise its version → `sync` → raise the parents it names → `sync` again, until it names no parent → commit them
all together. The second `sync` is for a parent that is itself inside a bigger skill.
