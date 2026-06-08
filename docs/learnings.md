# Two years of running these agents — what I'd do differently

These notes are from operating the internal version inside a 14-person fintech team. Public version is a stripped-down extract, so some of these don't apply directly — but the lessons do.

## What worked

**Eval-first development.** Both agents started as one-shot prompts I tweaked by hand. The shift to "every change runs against a small labelled set first" was the biggest single quality lift. I now refuse to land any prompt change without the eval running green. Total cost: ~50 cents per eval run, total ROI: enormous.

**Prompts as code, not config.** When the prompt is in a YAML file or a hosted prompt-registry, it gets out of sync with the code that uses it. When it's a string constant next to the function, the IDE catches mismatches at import time.

**Tools as the constraint.** The model is well-behaved 99% of the time. The remaining 1% is when the tool boundary saves you. I learned this the hard way when an early version of the code-review agent asked to read `../.env` from outside the repo root. The model wasn't malicious; it was confused. The tool refused, the error propagated back, the model adjusted. Right design.

**Honest scope.** The agents are good at enumeration (test categories, possible bugs). They're average at judgment (is this enum exhaustive? is this bug a real one?). I never claim otherwise. Engineers trust the system because I tell them up-front what it's bad at.

## What didn't work

**Multi-agent orchestration.** I tried, briefly, to chain the code-review agent and the test-gen agent — "if review finds an untested branch, generate a test for it." It seemed obvious. In practice the handoff introduced more failure modes than it eliminated: when review-agent disagreed with test-gen about what "tested" meant, the system shipped tests that didn't actually cover the original concern.

The fix was to keep the agents independent and let humans broker between them. Less impressive in a demo, more useful in practice.

**LLM-as-judge for evals.** I built an LLM-judge that scored agent outputs against expected outputs. It correlated with my judgment ~70% of the time. That's not good enough; the 30% where it disagreed was exactly where I needed an outside opinion most. I went back to small hand-labelled fixtures + integer-keyword matching, which is dumb but correct.

**Trying to remove the human.** Early on I optimized for "how few human reviews per PR" and pushed the agent to be more confident. Result: more false positives, more time arguing with the agent's wrong calls, net negative. Now the agent is tuned to be conservative — it raises concerns but doesn't insist. Humans spend less time disputing it.

## What I'd build differently if I started today

**Tracing from day one.** I added structured logging four months in. Should have been day one. Every agent run should emit a record of (prompt version, tool calls, tokens spent, latency, final output). Without it, when a teammate says "this review missed something obvious," you have no way to investigate.

**Smaller models earlier.** I defaulted to Opus for both agents for the first year. Once I switched code review to Sonnet, I saw a 5x speedup and almost no quality drop. Test-gen needs Opus for enumeration but Sonnet is fine for the generate phase. Right-sizing the model per phase saves real money and latency.

**Token budgeting.** The code-review agent occasionally chases its tail when the diff touches many files. I should have set an explicit token budget per review and let the agent decide what to skip. Instead it sometimes reviewed 80% of the diff and ran out of tokens before getting to the rest.

**A real CLI.** The internal version is a CLI tool with subcommands. The public version uses example scripts. A real CLI (`pod review <diff>`, `pod testgen <module>`) would feel much more like a tool people can adopt. I left it out to keep the surface small for reading. In production: build the CLI.

## What the agents taught me about my team

Some of the biggest wins from running these agents weren't direct productivity. They were second-order.

- **The test-gen agent exposed coverage gaps in our own code that we hadn't noticed.** When the agent enumerated 15 categories and we'd written 5, the missing 10 were a conversation about whether we should write them. Half the time the answer was "yes, the agent was right." The other half it was "no, here's why those categories don't apply to us." Both outcomes useful.

- **The code-review agent surfaced inconsistencies in our style guide.** When the model flagged something as a style violation but cited a rule we'd never quite written down, I added the rule. The team's coding standards got more explicit because of the agent.

- **Resistance was a data point about trust.** Three engineers initially didn't use the agents. Eight weeks later they'd come around — not because I pushed, but because they saw the other engineers shipping faster. Pushing AI tools is bad; modeling them is good.

## The general lesson

These agents are useful exactly to the extent that I treat them as tools my team uses every day, not as a product I'm building. The moment I started thinking about them as a product — adding features, polishing UI, looking for a launch — I made worse design decisions. The moment I went back to "what would make this 10% better for the team next week?", the trajectory corrected.

If you take one thing from this repo, take that. The best agent you'll build is the one you use yourself.
