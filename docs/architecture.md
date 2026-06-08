# Architecture

Both agents share a tiny core (`src/shared/llm.py`) and follow the same shape: **system prompt + user prompt + tools + bounded loop**. There is no agent framework underneath. The whole tool-use loop is ~80 lines of Python. I want to defend why I chose to build it that way instead of adopting LangChain or LangGraph.

## The shared core

```
   ┌────────────┐
   │ user input │
   └─────┬──────┘
         │
         ▼
   ┌──────────────┐    ┌──────────────┐
   │ system prompt│───▶│  call Claude │
   └──────────────┘    └──────┬───────┘
                              │
              ┌───────────────┴──────────────┐
              ▼                              ▼
       stop_reason="end_turn"         stop_reason="tool_use"
              │                              │
              ▼                       ┌──────┴───────┐
       return text                    │ run tool impl│
                                      └──────┬───────┘
                                             │
                                             ▼
                                      append result,
                                      loop back (max_steps cap)
```

The loop terminates on either `end_turn` (model decided it's done) or `max_steps` (safety cap so a broken prompt can't burn API credits forever). Anthropic's SDK gives us `stop_reason` directly — that's enough.

## Why no framework

LangChain and LangGraph offer abstractions for agents, tool use, memory, and chains. I've used both internally. I chose to leave them out for three reasons.

1. **The loop is one screen of code.** When you can read your entire agent runtime in a single editor view, you don't need an abstraction. Adding LangChain at this scale doesn't reduce complexity — it adds an external surface to learn, version, and pin.

2. **Tool schemas are the contract.** Anthropic's tool-use protocol is a JSON schema + a function. That's a perfectly good interface. Wrapping it in `BaseTool` subclasses, `ToolKit` instances, or `Toolbelt` decorators doesn't make the contract cleaner; it makes it indirect. When I want to know "what can my agent actually do?", I read `tools.py`. No framework lookup required.

3. **Errors stay legible.** When a tool raises, the user sees a Python traceback that points at their code, not seven frames of framework internals. Debugging is much faster.

I would reach for a framework if I started building: multi-agent orchestration with cross-agent state, persistent memory backed by a database, complex routing logic over many model providers. None of those apply here.

## Prompts as versioned code

Both agents put prompts in `prompts.py`, not in YAML or a database. The reasoning:

- **Diffs.** When a prompt changes, the change shows up in `git diff` and gets reviewed in a PR. Anyone can see exactly what changed and when.
- **Tagging.** When behavior changes, I rename `SYSTEM_PROMPT_V1` to `_V2` and keep the old constant around as a deprecated reference. This makes A/B comparisons and rollbacks trivial.
- **Coupling.** Prompts that depend on a particular tool's schema live next to that schema. If I change a tool's name, the prompt that references it breaks in the same module — caught at import time, not at runtime against production traffic.

Treating prompts as external config — a YAML file, a Notion page, a hosted prompt-registry — adds a moving part that often gets out of sync with code. For small teams shipping agents that are part of normal codebases, this is the wrong tradeoff.

## Tool design

Both agents follow a single rule: **tools never trust their input**. The model is well-behaved but tool implementations sit between the model and the operating system, and the right place to enforce safety is at the tool boundary.

Example, from `code_review/tools.py`:

```python
def _safe_path(rel: str) -> Path:
    p = (repo_root / rel).resolve()
    try:
        p.relative_to(repo_root)
    except ValueError as e:
        raise PermissionError(f"Path {rel!r} is outside the repo root.") from e
    return p
```

The model can ask to read any path it likes. Tools confine reads to the repo root. If the agent's prompt becomes confused and asks for `/etc/passwd`, the tool raises `PermissionError` and the error goes back to the model — which can then decide what to do. Defense in depth.

Similar pattern for everything that touches a side effect: bounded reads (truncate after 32KB so model doesn't blow context), bounded searches (stop after 50 matches), bounded loops (max_steps cap).

## Eval-first development

Both `evals/` scripts run the agent against the labelled fixture and check that expected categories are caught. They're not pytest tests — they hit the real Anthropic API and cost money — but the structure is the same.

I changed the code-review prompt last month and the eval flagged a regression: the new prompt was hallucinating style-guide rules. Without the eval I'd have shipped it.

The rule of thumb: a labelled fixture set of even 10–20 cases catches most prompt regressions. You don't need 10,000.

## What's deliberately missing

- **Long-term memory.** Both agents are stateless across runs. If you want them to remember past reviews or test-gen outputs, store that yourself; don't try to fit it inside the agent.
- **Multi-model routing.** Want to use o-series for reasoning and Claude for code? Build that routing in your own code. Don't hide it inside a "smart" model picker.
- **A UI.** This is plumbing. Wire it into your existing PR tooling (GitHub Actions, GitLab CI, etc.). I'd rather give you 200 lines of clean Python than a Streamlit dashboard you have to maintain.

## What I'd build next

If this were product, not portfolio:

1. **Streaming.** The first version of code-review takes 30–60 seconds end-to-end. Streaming the comments as the model produces them would feel much better. The change is small (`anthropic.messages.stream`) but I left it out so the example stays simple.
2. **Caching.** When the same file is read twice in one review, the tool round-trip costs latency and tokens. A small in-memory cache keyed by `(path, mtime)` would help.
3. **Multi-pass review.** First pass: bugs. Second pass: style. Third pass: tests. Each pass with a tailored prompt. Better quality than a single mega-prompt trying to do everything.
4. **Coverage diffs.** Test-gen should know what's currently covered (via `coverage.py`) and prioritize categories that close gaps. The signal is sitting there; we just don't read it.

These are 1-day projects each. The bigger lesson is that the architecture above scales to all of them without rewriting the core.
