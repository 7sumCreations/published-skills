# Ways to save, and how to tell if each is worth it

Facts marked (docs) were read on 2026-12-27 and can change; check the page before relying on one. Pages: `code.claude.com/docs/en/` + `costs`, `prompt-caching`, `sub-agents`, `skills`, `mcp`, `scheduled-tasks`.

1. How the money goes
2. Cold returns
3. Long chats: when to hand over, when to compact
4. Sub-agents
5. What loads into every chat
6. Big outputs
7. Things that quietly rebuild the cache
8. OpenCode

## 1. How the money goes

Every request sends the whole chat again. If the start of it is still in the prompt cache, re-reading is cheap (2.5% to 10% of the input price, by model). If not, all of it is written to the cache again, at 1.25 times the input price (5-minute cache) or 2 times (1-hour cache). So there are three levers: **fewer tokens carried, fewer rebuilds, a cheaper model.**

Cache life (docs): 1 hour for the main chat on a subscription within plan limits, 5 minutes otherwise and for sub-agents. Each use starts the clock again. `measure.py` prints which one these chats really used.

Rough sums for one chat, with T = tokens carried in millions:
- one more request, warm: T × read price
- coming back cold: T × write price
- a keep-warm message: T × read price, plus a few output tokens

On a model whose 1-hour write costs 40 times its read (Opus 5.6: $8 and $0.20), one cold return costs as much as 40 warm messages, about 33 hours at one every 50 minutes. That is why keep-warm can pay, and why it stops paying in a chat nobody returns to. With a 10% read price the figure is 20.

## 2. Cold returns

**Number:** "Came back after the cache expired", the savable part, and "Back within". **Worth fixing** when most returns are within the same day and the keep-warm table shows a saving above about 1% of the total.

- **Keep-warm timer** (`keep-warm.md`). Choose the hours from the script's table: use the "every chat is left open" column and take its best row, because people forget to close chats. The other column is what they gain by closing them. The table skips chats under 100k tokens, as the timer should.
- **Hand over before a long break**, then start fresh. Free, but needs the habit.
- On the **5-minute cache**, a timer needs a message every 4 minutes or so. That is 15 an hour, and usually not worth it. Smaller chats help more.

## 3. Long chats

**Numbers:** "carrying the part above 200k tokens" is the ceiling for what a hand-over rule can save. Expect less, about half as a first guess, because the next chat has to load its own start and the handover file. Also the peak size, and compactions before → after. Try other sizes with `--big`.

- **New task, new chat.** The biggest habit. A chat at 250k pays for 250k on every step of an unrelated job. A handover note costs one short reply plus a new chat's starting size, so it pays when the next task has more than a few steps.
- **Choose a hand-over size** from their numbers: well above the size after compacting, otherwise they hand over constantly. In the source job chats compacted to about 144k, so the rule became: hand over when a task ends above 200k, or above 150k if the next task is unrelated.
- **Compacting** replaces detail with a summary and costs a full read, a summary and a rebuild. Do it at a natural break, tell it what to keep (`/compact keep the decisions and the open list`), and prefer a handover file when the detail matters.
- Claude Code may compact by itself in a long idle chat (about an hour idle, 200k tokens or more, `CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS`; seen in the source job, check the docs). Don't set the size below what chats weigh after compacting, or it compacts over and over.
- **`/clear`** when nothing in the chat is needed again.

## 4. Sub-agents

**Numbers:** the sub-agent total against the main chats, "carrying the part above 200k" for sub-agents, and the lines per agent (model, average size, pauses over 5 minutes). In a project that builds with agents this is often most of the money.

- **Size.** A sub-agent at 200k+ costs as much per step as a long chat. Give each one a smaller piece that ends in something finished (one slice, one file group), name the files to read, and start a new one for the next piece.

- **Model.** With none set, a sub-agent runs on the parent's model (docs). Set a cheaper one per agent (`model:` in its file) for work that follows a fixed plan; keep the strong model for design and for judging quality. `CLAUDE_CODE_SUBAGENT_MODEL` sets a default.
- **Check quality from history before switching.** Use the project's own records, not chat text: plans, status files, gate or review reports, and `fix` commits after each job (`git log --grep`). Count repair rounds and sent-back work per model. No such records? Then try the cheaper model on one ordinary job and count. Count each job once (copies of a repo repeat them), and remember the strong model may have been given the harder jobs, so this shows "no sign it is worse", not proof.
- **Waiting is expensive.** Sub-agents have the 5-minute cache, so a pause of 10 minutes (often a long test run) rebuilds everything it carries. Run only the tests for the change inside the agent, split a suite into parts under 4 minutes each, and let the main chat run the full one.
- **Few and well briefed.** Each one starts from nothing and reads the same files again. Good for reading a lot and returning a little; bad for a few quick lookups.

## 5. What loads into every chat

**Numbers:** the starting size and the "loads into every chat" lines; `/context` has the full split. Every token here is carried by every request of every chat that loads it.

- **Instruction files** (`CLAUDE.md`, `AGENTS.md` and whatever they import): the docs say to aim for under 200 lines. Move old notes to a history file and leave a pointer; move how-tos into skills, which load only when used. **Move text word for word, don't summarise it, and check unfinished jobs aren't lost.** Ask first, since these files steer every agent.
- **MCP servers:** turn off the unused in `/mcp`. Where tool search is on (the default on supported models), only names load, so the gain is small; see `/context`.
- **Plugins:** `/plugin` → Installed shows "Not used recently"; `claude plugin disable <name>`. `/doctor` lists unused extensions by cost (docs).
- **Skills:** the list of names and descriptions loads every time. `skillOverrides` can make one `name-only`, `user-invocable-only` or `off`; plugin skills are managed through `/plugin`.
- Don't remove something used weekly to save 200 tokens.

## 6. Big outputs

Command output stays in the chat and is carried by every later request. Send long output to a file and read the end; filter logs; run one test file while working and the full suite at the end; ask for line ranges of big files. A hook can trim a noisy command, but only if one command clearly dominates.

## 7. Things that quietly rebuild the cache (docs)

Switching model; changing effort on some models; turning on fast mode; adding or removing an MCP server whose tools load up front; compacting; upgrading and restarting. Do these at the start of a chat or right after `/clear`, not in the middle of a big one. Editing `CLAUDE.md`, editing repo files and using skills do **not** rebuild it.

## 8. OpenCode

From its config page (docs, `opencode.ai/docs/config/`; not tested by this skill). Check the version in use:
- `warming`: built in, off by default. `true` warms just before the model's cache expires, for up to 30 minutes. Longer: `"warming": { "duration": "2 hours" }` (page: `opencode.ai/docs/warming`; no maximum is stated). It sends at 90% of the model's `cache.ttl`, and **every 4 minutes for a model with no `cache.ttl`**, so set that first or it can cost more than it saves. It stops for a chat whose cache is cold and skips sub-agents. Not stated: what it does while a question is open or the computer sleeps.
- `compaction`: `auto`, `keep.tokens`, `buffer`.
- A cheaper model per agent: its agents page.

Local models cost no tokens. There, the same habits save waiting time instead.
