# Example output — GENERATE prompt v1

Run command:

```bash
python examples/generate_tests.py fixtures/sample_repo/bulk_insert.py
```

Full output: 22 high-priority tests generated, each one between ~30 and
~250 lines. None are runnable in `pytest` without editing — each one
either references a non-existent module name, uses a placeholder import
("adjust to actual module name"), or inlines the entire module under
test via `exec(compile(source))`.

Below are three representative samples. See the headers in `prompts.py`
or the Substack post for full context.

---

## Example 1 — `quote-ident-embedded-double-quotes` (v1)

This test verifies an interesting property (doubling embedded quotes), but
the actual assertions contain broken Python syntax that no editor would
accept. The model also includes contradictory assertions about the same
input, where the cleanup line "fixes" the first attempt.

```python
def test_quote_ident_doubles_embedded_double_quotes():
    """
    Verify that quote_ident neutralises SQL injection via crafted identifiers
    containing embedded double-quote characters.
    ...
    """
    from solution import quote_ident  # adjust import to match actual module name

    # Single embedded double-quote
    result = quote_ident('bad"name')
    assert result == '"bad""name"', (
        f"Expected '\"bad\"\"name\"' but got {result!r}"
    )

    # ... [several more cases like the above] ...

    # Only double-quotes
    result = quote_ident('""')
    assert result == '"\"\"\"\""`'[:-1], (  # fallback: check manually
        f"Expected '\"\"\"\"\"\"' but got {result!r}"
    )
    # Clearer assertion for only-quotes case
    assert result == '""""""', (
        f"Two embedded double-quotes should become six chars total but got {result!r}"
    )
```

Failure modes visible here:
- `from solution import quote_ident` — there is no `solution` module. The
  hint to "adjust import" passes the problem to the user.
- The `result == '"\"\"\"\""`'[:-1]` line is **not valid Python syntax** —
  the closing backtick alone breaks the tokenizer.
- Two contradictory assertions on the same value (`'""""""'` claims six
  quotes; the earlier assertion claimed five).

---

## Example 2 — `chunked-size-zero-raises` (v1)

This test re-implements the very function it is meant to test, inline,
rather than importing it. Then it tests the copy. The original function
is never exercised.

```python
def test_chunked_size_zero_raises():
    """
    Verify that chunked() raises ValueError immediately when size=0 is passed.
    ...
    """
    import pytest
    from typing import Iterable
    import importlib, sys, types, textwrap

    # Re-use the already-loaded module if available, otherwise define locally
    try:
        from __main__ import chunked  # fallback
    except ImportError:
        pass

    # Directly import chunked from the module
    import importlib.util, pathlib, os

    # The function is defined at module level; replicate it here for isolation
    def chunked_local(rows: Iterable[dict], size: int):
        if size <= 0:
            raise ValueError("chunk size must be positive")
        batch = []
        for row in rows:
            batch.append(row)
            if len(batch) == size:
                yield batch
                batch = []
        if batch:
            yield batch

    rows = [{"a": 1}, {"b": 2}]

    with pytest.raises(ValueError, match="chunk size must be positive"):
        gen = chunked_local(rows, 0)
        next(gen)

    # Also verify size=-1 raises
    with pytest.raises(ValueError, match="chunk size must be positive"):
        gen = chunked_local(rows, -1)
        next(gen)
```

Failure modes:
- 5 stdlib imports the test does not use.
- `from __main__ import chunked  # fallback` wrapped in try/except.
- An entire reimplementation of `chunked` as `chunked_local` — the
  test never touches the real function.

---

## Example 3 — `bulk-insert-empty-rows-returns-zero-counts` (v1)

This is the most extreme defensive pattern: the test inlines the **entire
source of bulk_insert.py** into a `types.ModuleType` registered into
`sys.modules` under a made-up name, then imports the function from that
made-up module. The actual `bulk_insert.py` in the project is never used.

```python
def test_bulk_insert_empty_rows_returns_zero_counts():
    """
    Verify that calling bulk_insert with an empty rows iterable returns a
    BulkInsertResult of (inserted=0, duplicates_ignored=0, chunks=0) ...
    """
    from unittest.mock import MagicMock, call
    from bulk_insert_module import bulk_insert, BulkInsertResult  # adjust import as needed

    import sys, types, importlib, textwrap, pathlib

    # Since the module is given inline, we build a minimal importable version.
    module_name = "_bulk_insert_test_module"
    if module_name not in sys.modules:
        source = textwrap.dedent("""\
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable, Iterator

@dataclass
class BulkInsertResult:
    inserted: int
    duplicates_ignored: int
    chunks: int

def quote_ident(name):
    return '"' + name.replace('"', '""') + '"'

def chunked(rows, size):
    ...   # ~30 more lines reproducing the module source verbatim
""")
        mod = types.ModuleType(module_name)
        exec(compile(source, "<bulk_insert_inline>", "exec"), mod.__dict__)
        sys.modules[module_name] = mod

    mod = sys.modules[module_name]
    bulk_insert = mod.bulk_insert
    BulkInsertResult = mod.BulkInsertResult

    # ... actual test setup and assertions follow ...
```

Failure modes:
- Two contradictory imports of `bulk_insert` (line 4 imports from
  `bulk_insert_module`; line 25 reassigns from `mod`). The first import
  raises `ModuleNotFoundError` and the test dies before reaching the
  inlined-module path.
- The inlined source is ~50 lines reproducing the module under test
  verbatim — if that module changes, the test silently tests an old
  version.
- The test claims it's testing "the function" but is in fact testing a
  shadow copy bound to a different `sys.modules` entry than the real one.

---

## Verdict

All three of these tests:
- Would fail to import or fail to run before reaching their assertions.
- Could be rewritten in 10-15 lines of clean code that actually does the
  intended thing.
- Are not the model's fault — the prompt told it to "be self-contained"
  and "be runnable as-is in the target framework", and the model
  interpreted that as "defend against every conceivable runtime
  configuration." Which is exactly what a senior engineer would do if
  handed those same instructions without knowing the project layout.

v2 fixes this by stating the import path explicitly and forbidding
the defensive patterns. See `gen_v2_output.md`.
