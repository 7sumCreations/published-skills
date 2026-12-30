# embed-skills

A skill for AI coding agents that puts skills inside other skills, and keeps every copy up to date.

A skill that says "now use the captions skill" breaks on every computer where that skill is missing or older. Paste the text in instead, and soon you have three different versions of it. This skill shows a third way: each skill has **one** folder where it is changed, and a small tool puts copies of it inside the skills that need it.

## What you get

1. A guide for your agent: when to embed a skill, when not to, how a parent skill calls the skills inside it, and how to split one big skill into steps.
2. A set-up guide that starts from nothing: the folder, a first example, a check before every commit, and lines for your agent's instructions file.
3. A tool, `scripts/embed.py`, that makes and refreshes the copies and writes `EMBEDS.md`, a list of every skill and where it is embedded.

If somebody edits a copy instead of the original, the tool notices. It can carry the edit back to the original, and it stops when both were changed, so that you decide.

## Install

Copy this folder into your agent's skills folder. For Claude Code that is `.claude/skills/embed-skills` in your home folder. Start a new chat and say one of these:

- "Set up embedded skills in my skills folder"
- "Embed my captions skill in my video skill"
- "Are my embedded copies up to date?"

You need Python 3.8 or newer. No packages are installed.

## The tool by itself

```bash
python3 scripts/embed.py check --root ~/my-skills   # is every copy, and the list, up to date?
python3 scripts/embed.py sync  --root ~/my-skills   # refresh the copies and the list
```

`check` changes nothing. `sync` writes inside the skills folder: the copies in `embedded/`, `EMBEDS.md`, and the version numbers of embedded skills in `MANIFEST.json`. Keep the folder in git, so that you can undo anything. The tool sends nothing anywhere.

## Limits

- Tested on macOS. It is plain Python, but it has not been run on Linux or Windows yet.
- It raises no version numbers of parents for you; it says which ones need it.
- Two different edits to the same skill are never merged for you.

## Tests

```bash
python3 scripts/test_embed.py
```

## Licence

Copyright (C) 2026 7sumcreations LLC. GNU General Public License, version 3 only. See [LICENSE](LICENSE).

Independent work, not made or endorsed by Anthropic.
