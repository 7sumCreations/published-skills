---
name: token-economics
description: Find out where someone's own AI coding sessions (Claude Code first, OpenCode and Codex too) spend their tokens, work out which savings are worth it with their real numbers, then build the fixes that fit their computer, terminal app and plan. Use it whenever the user wants to save tokens, spend less, stop hitting usage or plan limits, or pastes Claude Code's usage advice ("94% of your usage came from long sessions"). Also for questions about prompt cache expiry, keeping an idle chat warm (drip feed, keep-warm), when to compact, when to start a new chat, which model sub-agents should use, or why a new chat starts so big. Works on macOS, Linux and Windows, in any terminal. Not for billing inside an app that calls paid APIs.
license: GPL-3.0-only
metadata:
  version: 1.2.0
  author: 7sumcreations LLC
---

# Token economics

Measure first, then fix only what the numbers support. General advice is often wrong for a given person: in the job this skill came from, the first answer ("don't bother keeping chats warm, compact earlier") was reversed by the user's own numbers.

The result is a small set of working changes on this computer, each with what it saves, how to check it and how to undo it.

## Ground rules

- **The transcripts are private.** `scripts/measure.py` reads counts, times and names only, on this computer. Don't read or quote chat text for this job, and send nothing anywhere.
- **Look, show, then change.** Steps 1 to 3 change nothing. Before editing settings, instruction files or hooks, show the exact change and get a yes. Keep a dated copy of each file you edit.
- **Respect blocks.** If a settings file is off limits to you, write a command the user runs, or give them the text to paste. Don't look for another way in.
- **Say what is measured, what is documented and what is a guess.** Features and prices change, so check the current docs before relying on a number in this skill.
- Ask through the question tool if there is one (`AskUserQuestion` in Claude Code), with the substance inside the options.

## 1. Learn the setup

Find out what you can yourself, then ask only what is left, in one go:

- **Agent and version:** `claude --version`, `opencode --version`. Other agents: use their own docs and logs, and keep the method.
- **How they pay:** subscription, API key, or extra credits after the plan limit. This decides how long the cache lives and whether "dollars" means a bill or only a yardstick.
- **Terminal:** tmux, a terminal app with its own command line (Herdr, cmux, kitty, WezTerm, iTerm2…), an editor, the desktop app, or plain. This decides how a keep-warm timer can reach a chat.
- **How they work:** how many chats at once, how long they leave them, whether they come back the same day, and what they refuse to lose. Some people want every detail kept; for them, compacting early is not a saving.

- **Sub-agents:** do they use them, and for what? Someone who does everything in one chat may have their biggest saving here (`references/ways-to-save.md` §4).
- **What is already there:** a keep-warm timer, hooks (names only, from the settings file if you may read it), the project's rules on handing over and sub-agent models, and since when. Don't build a second one, and remember that older chats in the numbers ran without it.

If they pasted usage advice, note each line and its percentage. The percentages overlap, so they don't add up to 100. "Long sessions" there is Claude Code's own label; the nearest number here is the cost of the part above the hand-over size.

If you can't ask (a scheduled or background run), assume the least risky answer, say what you assumed, and stop after step 3. The same goes for a **report-only** request: give the table and recommendation, and change no files at all.

## 2. Measure

```bash
python3 <this skill's folder>/scripts/measure.py          # run it from the project folder; last 30 days
python3 <this skill's folder>/scripts/measure.py --all    # every project, with a cost for each (about half a minute)
```

After `--all`, run it with `--project DIR` for the one or two biggest: only that shows which instruction files load. Use `--days N` or `--json` as needed, and `--big N` to test another hand-over size. "Peak" and "compacted from" are middle values of different groups, so they needn't agree. On Windows the command may be `py`. Fewer than about 10 chats is thin evidence: widen with `--all` or `--days 90` and say so.

First check `scripts/prices.json`: if its date is over a month old or a model shows as unpriced, look up the current prices at its `source` and update it. Dollars are list prices, useful for comparing. For a subscriber they are not the bill, and how each kind of token counts against plan limits may not be published, so don't promise "X% more usage".

Then get Claude Code's own view. Both commands work from the shell and call no model (0 tokens, seen on version 2.1.358; not in the docs, so ask the user to paste them if they fail):

```bash
claude -p "/usage" --no-session-persistence      # plan limits left, what drives usage in the last day and week
claude -p "/context" --no-session-persistence    # what fills a new chat: tools, instruction files, skills, agents
```

Run them from the project folder. They start and end a small session, so session hooks run: if a keep-warm timer is tied to this terminal, take its tab variable out of the environment first, or the end hook may stop this chat's timer. If the plan is nearly used up, say so before starting anything big. `/context` counts tokens properly; the script's sizes for instruction files are rough.

OpenCode keeps its own records, which this script does not read. Use `opencode stats --cost --models` if this version has it (it only shows figures; `--help` lists the rest), and read the settings that matter from its docs. **Codex:** read `references/codex.md`.

## 3. Decide with their numbers

Read `references/ways-to-save.md` now. It has each saving, the number that decides it, when it is not worth doing, and how to do it.

Then show the user one table: **what costs money, how much, the fix, what it should save, what it costs them** (effort, lost detail, risk). Put the biggest first. Leave out anything that would **save** under about 1% of the total, and say that you did. "Most savable" is a ceiling: say what part of it is realistic, and mark your own guesses as guesses. Let them pick (multi-select), with your recommendation marked.

Challenge your own table before showing it:
- Is a big line big because it did a lot of useful work? Cost alone doesn't make it waste.
- Would the fix move the cost somewhere else, such as a cheaper model needing more repair rounds?
- Does it depend on a habit the user has told you they won't keep?

## 4. Build what they chose

Prefer, in this order: a setting that already exists, a line in an instruction file, a built-in command, a script. Each script is something they must keep working.

- **Keeping idle chats warm:** read `references/keep-warm.md` before building anything. It has the safety rules, the choices per terminal and the traps already hit. `references/example-keepwarm-herdr.py` is a complete working version for one setup; copy its logic, not its terminal commands.
- **Rules for agents** (when to hand over, which model to use): put them where every session of that project reads them, and keep them to a few lines, because they load into every chat.
- **More than one agent or computer:** build for the one they use most, prove it, then copy.

## 5. Prove it

- Run any script's tests, then try it for real in a **throwaway chat** you opened for this, never in one holding the user's work. Close only what you opened.
- For cache changes, the proof is in the transcript: the next reply's `cache_read_input_tokens` should be nearly the whole prompt and `cache_creation_input_tokens` small.
- Say plainly what you could not prove, such as a full real-time wait or a platform you didn't have.

## 6. Leave it so they can live with it

Write one short page where they keep notes (ask where): what was found, what was changed and where, the everyday commands as "I want to… → do this", how to check it, how to undo each change, and the date to measure again (about a month). Give them the same in chat, short.

Then measure again on that date with the same command and compare. If a change didn't save anything, take it out.
