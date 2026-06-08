"""
Sample module the test-gen agent will enumerate categories for.

A simplified bulk-insert helper inspired by my actual production code.
Deliberately contains a few realistic edge cases the agent should catch
when enumerating test categories.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator


@dataclass
class BulkInsertResult:
    inserted: int
    duplicates_ignored: int
    chunks: int


def quote_ident(name: str) -> str:
    """Quote a SQL identifier safely. Strips embedded quotes by doubling them."""
    return '"' + name.replace('"', '""') + '"'


def chunked(rows: Iterable[dict], size: int) -> Iterator[list[dict]]:
    """Yield successive lists of up to `size` rows from `rows`."""
    if size <= 0:
        raise ValueError("chunk size must be positive")
    batch: list[dict] = []
    for row in rows:
        batch.append(row)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


def bulk_insert(
    *,
    conn,  # noqa: ANN001 — DB connection, opaque
    table: str,
    rows: Iterable[dict],
    chunk_size: int = 5000,
    ignore_duplicates: bool = False,
    unique_columns: tuple[str, ...] = (),
) -> BulkInsertResult:
    """
    Insert many rows into `table` using batched COPY with optional dedup.

    Args:
        conn: An open Postgres connection (Npgsql/psycopg style).
        table: Destination table name. Quoted via `quote_ident`.
        rows: Iterable of dicts. All dicts MUST have the same keys.
        chunk_size: Max rows per COPY batch. Default 5,000.
        ignore_duplicates: When True, conflicts on `unique_columns` are skipped.
        unique_columns: Required when `ignore_duplicates=True`. Columns that
            define a row's identity for dedup.

    Returns:
        BulkInsertResult with total inserted, duplicates skipped, chunk count.

    Raises:
        ValueError: if `ignore_duplicates=True` and `unique_columns` is empty.
        ValueError: if `chunk_size <= 0`.
    """
    if ignore_duplicates and not unique_columns:
        raise ValueError("ignore_duplicates requires unique_columns")

    inserted = 0
    duplicates = 0
    chunks = 0

    quoted_table = quote_ident(table)

    for batch in chunked(rows, chunk_size):
        chunks += 1
        if not batch:
            continue
        columns = list(batch[0].keys())
        column_list = ", ".join(quote_ident(c) for c in columns)

        if ignore_duplicates:
            # Use a staging table + INSERT ... ON CONFLICT to dedup.
            stage = f"__stage_{chunks}"
            with conn.cursor() as cur:
                cur.execute(f"CREATE TEMP TABLE {quote_ident(stage)} (LIKE {quoted_table} INCLUDING ALL)")
                _copy_batch(cur, stage, columns, batch)
                conflict = ", ".join(quote_ident(c) for c in unique_columns)
                cur.execute(
                    f"INSERT INTO {quoted_table} ({column_list}) "
                    f"SELECT {column_list} FROM {quote_ident(stage)} "
                    f"ON CONFLICT ({conflict}) DO NOTHING "
                    f"RETURNING 1"
                )
                inserted_here = cur.rowcount
                inserted += inserted_here
                duplicates += len(batch) - inserted_here
                cur.execute(f"DROP TABLE {quote_ident(stage)}")
        else:
            with conn.cursor() as cur:
                _copy_batch(cur, table, columns, batch)
                inserted += len(batch)

    conn.commit()
    return BulkInsertResult(inserted=inserted, duplicates_ignored=duplicates, chunks=chunks)


def _copy_batch(cur, table: str, columns: list[str], batch: list[dict]) -> None:  # noqa: ANN001
    """Run the actual COPY for one batch. Implementation depends on DB driver."""
    # Detail intentionally omitted — depends on driver. Doc note for agent:
    # this function executes a Postgres binary COPY for the given rows.
    raise NotImplementedError("driver-specific implementation")
