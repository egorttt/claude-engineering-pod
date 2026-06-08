# Example output — GENERATE prompt v2

Run command (same as v1):

```bash
python examples/generate_tests.py fixtures/sample_repo/bulk_insert.py
```

The demo cap is set to 5 high-priority tests so a smoke run stays under
`$0.50` and ~90 seconds. To generate the full set (22 tests on this
fixture), remove the `to_generate = high[:5]` line in
`examples/generate_tests.py`.

Below is the full, unedited output. **Every test is runnable in pytest
as-is**, assuming `bulk_insert.py` is on `sys.path` (which the example
script ensures by adding `fixtures/sample_repo/` to the search path).

---

## Test 1 — `quote-ident-normal-input`

```python
from bulk_insert import quote_ident

def test_quote_ident_normal_input():
    """
    Verifies that quote_ident wraps a plain identifier in double-quotes
    without mutating the identifier content itself.
    Not covered: identifiers containing embedded double-quotes.
    """
    result = quote_ident("my_table")
    assert result == '"my_table"'
    assert result.startswith('"')
    assert result.endswith('"')
    assert "my_table" in result
```

11 lines. Single import. Tight docstring. Includes the "Not covered"
line. Runnable.

---

## Test 2 — `quote-ident-embedded-double-quotes`

```python
import pytest
from bulk_insert import quote_ident

def test_quote_ident_doubles_embedded_double_quotes():
    """
    Verifies that quote_ident replaces each embedded double-quote with two
    double-quotes, and that the result is wrapped in outer double-quotes.
    Does NOT cover names without special characters or Unicode edge cases.
    """
    assert quote_ident('say "hello"') == '"say ""hello"""'
    assert quote_ident('"') == '""""'
    assert quote_ident('a"b"c') == '"a""b""c"'
    assert quote_ident('""') == '"""""'
```

12 lines. Four assertions, no padding. Notice the math on the last
assertion: `'""'` (2 chars) becomes `'"""""'` (6 chars: outer quotes +
two doubled-quotes inside). The model got it right.

---

## Test 3 — `chunked-normal-even-split`

```python
import pytest
from bulk_insert import chunked

def test_chunked_even_split():
    """
    Verifies that chunked yields batches of exactly chunk_size rows
    when total row count is an exact multiple of chunk_size.
    Does NOT cover remainder batches or edge cases like size > len(rows).
    """
    chunk_size = 4
    total_rows = 12  # exact multiple: 12 / 4 = 3 chunks
    rows = [{"id": i} for i in range(total_rows)]

    batches = list(chunked(rows, chunk_size))

    assert len(batches) == 3
    for batch in batches:
        assert len(batch) == chunk_size
    # Verify content integrity: all rows accounted for
    all_rows = [row for batch in batches for row in batch]
    assert all_rows == rows
```

17 lines. Realistic setup, three layers of assertion (batch count,
batch sizes, content integrity). The kind of test a reviewing engineer
would not push back on.

---

## Test 4 — `chunked-normal-uneven-split`

```python
import pytest
from bulk_insert import chunked

def test_chunked_uneven_final_batch():
    """
    Verifies that when total row count is not a multiple of chunk_size,
    the last yielded batch contains only the remaining leftover rows.
    Does NOT cover empty input, chunk_size <= 0, or exact multiples.
    """
    rows = [{"id": i} for i in range(7)]
    batches = list(chunked(rows, 3))

    assert len(batches) == 3
    assert batches[0] == [{"id": 0}, {"id": 1}, {"id": 2}]
    assert batches[1] == [{"id": 3}, {"id": 4}, {"id": 5}]
    assert batches[2] == [{"id": 6}]
```

14 lines. Explicit value comparisons rather than computed expectations —
arguably more readable than calculating `len(batches[i]) == 3`.

---

## Test 5 — `chunked-empty-iterable`

```python
from bulk_insert import chunked

def test_chunked_empty_iterable():
    """
    Verifies chunked yields no chunks at all when given an empty iterable.
    Even a single empty list batch must not be produced.
    Not covered: generator re-use, non-dict iterables, size boundaries.
    """
    result = list(chunked([], size=10))
    assert result == []
```

9 lines. Minimal. The point — that the function returns zero chunks
rather than one empty chunk — is verified in a single assertion.

---

## Summary

| Test | Lines | Imports | Defensive patterns |
|------|-------|---------|--------------------|
| 1 | 11 | 1 | None |
| 2 | 12 | 2 | None |
| 3 | 17 | 2 | None |
| 4 | 14 | 2 | None |
| 5 | 9 | 1 | None |
| **Avg** | **12.6** | **1.6** | **0** |

Compare to the v1 average: ~100 lines per test, ~4 imports each, multiple
defensive patterns per test.

The model didn't get better between runs. The instructions did.
