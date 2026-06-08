# Iterating on the GENERATE prompt — v1 → v2

This folder contains real, unedited output from the test-generation agent
against the same fixture (`fixtures/sample_repo/bulk_insert.py`) with two
different versions of the generation prompt. It's here to make a single
point concretely: **the same model produces dramatically different output
depending on a few sentences in the system prompt**.

## What changed

`v1` (initial) said roughly:

> "Be runnable as-is. Self-contained. Output only the test function."

That was permissive enough that the model interpreted "self-contained" as
"defensive against any possible runtime configuration." Output: 100-250 line
tests, each one re-importing the target module via `exec(compile(source))`,
`importlib.util`, `try/except ImportError` fallbacks, sometimes inlining the
entire module under test. Several tests had broken syntax (`result == '"\""'`[:-1]`).
None were runnable in `pytest` without editing.

`v2` (current) explicitly forbids the defensive patterns and tells the
model where the module is importable from. The user-prompt now passes
`import_path` ("bulk_insert" for this fixture). The system prompt adds
six rules — most importantly:

> 1. Use exactly one import statement: `from {import_path} import ...`.
>    Do NOT use try/except. Do NOT inline the module source via
>    exec/compile/textwrap. Do NOT search sys.modules.
> 2. Aim for 15-30 lines of test code.
> 6. Do NOT generate defensive code.

That's the whole change. Compare the outputs.

## Files

- `gen_v1_output.md` — three representative tests from the v1 run.
  The full v1 run produced 22 tests; we show three that demonstrate the
  pattern. Average length: ~100 lines per test.
- `gen_v2_output.md` — all five tests from the v2 run, capped at 5 for the
  smoke demo. Average length: ~11 lines per test.

## What this shows

Senior engineers reading this repo should take three things from it:

1. **Prompts are not configuration — they are code.** A 4-line change in
   the system prompt produced a 10x reduction in output length and
   eliminated an entire category of failure mode.
2. **The lever is the constraint set, not the model.** Both runs used the
   same Claude model. The difference is entirely the instructions.
3. **A test for the test generator catches this kind of regression.**
   v1's output would have failed an "all tests compile and import cleanly"
   eval. v2 passes. That eval doesn't exist in this repo yet — that's a
   v0.2 todo, and a real-world lesson: if you ship an agent without
   covering the failure modes you care about in evals, the failure modes
   will ship to your users.
