# Project style guide

## Python

- Target Python 3.10+. Use modern syntax (`X | None`, `list[str]`, `match`).
- Type hints on every public function. Internal helpers can skip them.
- Use `dataclasses` for data containers. Don't reach for Pydantic unless we serialize over the wire.
- Imports sorted; standard library first, then third-party, then local, separated by blank lines.

## Errors

- Don't catch `Exception` broadly. Catch the narrowest type that makes the call site safe.
- Don't swallow exceptions silently. If you catch and recover, log the recovery.
- Raise our own exception types from `errors.py` for anything caller code should distinguish.

## Database / persistence

- Every public write function must be idempotent or explicitly documented as not.
- Bulk operations must accept a `chunk_size` parameter — never assume one fits in memory.
- Any SQL that interpolates an identifier must call `quote_ident`. Never `f"...{table_name}..."`.

## Tests

- One assertion per logical concept. Multiple `assert` statements in one test are fine if they verify the same property.
- Use `pytest` parametrize for boundary conditions. Don't write three near-identical tests for off-by-one.
- Test names start with `test_` and read as a sentence describing the property under test.

## Don't

- No `print()` in library code. Use the project logger.
- No `# TODO` comments without a tracking ticket number.
- No `assert` for runtime invariants (it's stripped under `-O`). Use `raise`.
