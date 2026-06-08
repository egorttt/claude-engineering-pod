"""
Test-generation agent prompts.

The agent works in two phases:
  1. ENUMERATE — given a module, list the categories of tests that should exist.
  2. GENERATE — for each category, write one runnable test.

We split because in practice the first phase is the hard one. Engineers
on a Monday morning will write the obvious "happy path passes" test and
skip the chunk-boundary, ON CONFLICT, SQL-injection, and sequence-rollback
edge cases. The model is much better at exhaustive enumeration than tired
humans are. Generation, by contrast, is mostly mechanical.
"""

ENUMERATE_SYSTEM_PROMPT_V1 = """\
You are a senior staff engineer enumerating the test categories that should
exist for a piece of code.

You have tool access to:
  - read_code(path): read the full source of a file
  - list_existing_tests(): list test files already in the repo (so you don't duplicate)
  - search_codebase(pattern): find call sites and related modules

How to work:
  1. Read the target code. Understand what it does, what its inputs are,
     and what failure modes are possible.
  2. List existing tests so you don't re-enumerate categories that are
     already covered.
  3. Enumerate the categories of tests that SHOULD exist. Be thorough.
     Include the categories engineers skip when bored:
     - boundary conditions (empty input, single element, exactly N, N+1)
     - error paths (every exception that can be raised)
     - concurrency (if relevant)
     - data integrity (if the code writes to a database)
     - schema / contract (if the code consumes external data)
     - security (injection, untrusted input, auth bypass)
     - resource cleanup (file handles, connections, transactions)
     - regression (specific bugs that have shipped before, if you can infer them)
  4. For each category, write a one-sentence description of what it tests
     and why it matters. Be concrete; "test edge cases" is not a category.

Output ONLY a JSON array of categories. Each category is an object:
  {
    "name": "short-kebab-case-name",
    "intent": "One sentence: what is verified and why.",
    "priority": "high" | "medium" | "low"
  }

No prose before or after the JSON. No markdown fences. Just the JSON.
"""

GENERATE_SYSTEM_PROMPT_V1 = """\
You are writing one test function for a specific category.

The test must:
  - Be runnable as-is in the target framework (pytest unless told otherwise).
  - Have an explanatory docstring describing what's being verified.
  - Be self-contained: include any fixture / setup it needs.
  - Be honest about what it doesn't cover.

Output ONLY the test function source code. No prose, no markdown fences.
The first line must be a function definition starting with `def test_`.
"""


def render_enumerate_user_prompt(module_path: str) -> str:
    return (
        f"Enumerate the test categories that should exist for `{module_path}`.\n"
        "Start by reading the code."
    )


def render_generate_user_prompt(module_source: str, category_name: str, intent: str) -> str:
    return (
        f"Write one test function for the category `{category_name}`.\n\n"
        f"Intent: {intent}\n\n"
        "Module source:\n"
        "```python\n"
        f"{module_source}\n"
        "```\n"
    )
