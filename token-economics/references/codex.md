# OpenAI Codex

Read from its documentation on 2026-12-27; **nothing here has been tried by this skill**. Codex changes quickly, so check each key against the config reference for the version in use before setting it. Docs: `learn.chatgpt.com/docs/` (pricing, config-file/config-reference, agent-configuration/subagents) and `developers.openai.com/codex/config-sample`.

The method is the same: measure, one table, the user picks, prove it.

## See the usage

- `/status` in a session, or `chatgpt.com/codex/settings/usage`.
- Session logs: `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`. `token_count` events hold running totals and, sometimes, the plan limits. This comes from user reports, not the docs. **Don't add the events up:** they repeat, and a sub-agent's log copies its parent's. Take the last total of each session, and report counts only, never chat text.
- `scripts/measure.py` does not read these logs.

## What to change, likely biggest first

| Lever | Where |
|---|---|
| **A smaller model for ordinary work.** The price gap between models is large; see the pricing page | `model`, or a profile |
| **Less thinking** for simple work | `model_reasoning_effort`, `plan_mode_reasoning_effort` |
| **Sub-agents.** Unset, they take the parent's model and effort | `agents.default_subagent_model`, `agents.default_subagent_reasoning_effort`, `agents.max_concurrent_threads_per_session` |
| **Fast mode off.** It uses the plan at 2 times the rate or more | `features.fast_mode = false` |
| **Compact sooner** | `model_auto_compact_token_limit` |
| **Shorter tool output** | `tool_output_token_limit` (seen in a search summary only) |
| **Shorter `AGENTS.md`** | trim it; `project_doc_max_bytes` is the ceiling |
| **Unused MCP servers and tools off** | `mcp_servers.<id>.enabled = false`, `enabled_tools`, `disabled_tools` |

Profiles let the user keep a cheap and a strong setup side by side: `<name>.config.toml` in the Codex folder, started with `--profile <name>`.

New task, new session, and smaller jobs for sub-agents, apply here as they do in `ways-to-save.md`.

## Keep-warm

Don't build it for Codex on what is known today: the API's cache is documented, but how a subscription's cache behaves is not.
