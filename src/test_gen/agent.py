"""
Test-generation agent.

Two-phase pipeline:
  1. enumerate_categories — list categories of tests that should exist.
  2. generate_test_for_category — produce one runnable test per category.

The split is intentional: enumeration benefits hugely from the model's
ability to exhaustively list failure modes that bored humans skip
(chunk boundaries, ON CONFLICT semantics, sequence rollback, SQL
injection surface, etc.). Generation is mechanical once you know what
you're testing.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from shared.llm import call_with_tools
from .prompts import (
    ENUMERATE_SYSTEM_PROMPT_V1,
    GENERATE_SYSTEM_PROMPT_V2,
    render_enumerate_user_prompt,
    render_generate_user_prompt,
)
from .tools import build_tools


@dataclass
class TestCategory:
    name: str
    intent: str
    priority: str  # 'high' | 'medium' | 'low'


@dataclass
class GeneratedTest:
    category: TestCategory
    source: str


def enumerate_categories(
    *,
    module_path: str,
    repo_root: Path,
    model: str | None = None,
) -> list[TestCategory]:
    """Phase 1: ask the model to list categories of tests that should exist."""
    tools = build_tools(repo_root)
    response_text = call_with_tools(
        system=ENUMERATE_SYSTEM_PROMPT_V1,
        user=render_enumerate_user_prompt(module_path),
        tools=tools,
        model=model or os.environ.get("TEST_GEN_MODEL"),
        max_steps=10,
    )
    return _parse_categories(response_text)


def generate_test_for_category(
    *,
    module_source: str,
    category: TestCategory,
    import_path: str,
    model: str | None = None,
) -> GeneratedTest:
    """Phase 2: write one test function for a category. No tool use needed.

    `import_path` is the Python module path the test should import from
    (e.g. 'bulk_insert' or 'mypkg.bulk_insert'). Without it the model
    gets defensive and produces 100-line tests with try/except imports.
    """
    # We pass the source inline — no tool calls. Faster and deterministic.
    from shared.llm import _make_client  # private import — single-call shortcut

    client = _make_client()
    response = client.messages.create(
        model=(model or os.environ.get("TEST_GEN_MODEL") or "claude-sonnet-4-6"),
        max_tokens=2048,
        system=GENERATE_SYSTEM_PROMPT_V2,
        messages=[{
            "role": "user",
            "content": render_generate_user_prompt(
                module_source, category.name, category.intent, import_path,
            ),
        }],
    )
    text = "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()
    text = _strip_code_fences(text)
    return GeneratedTest(category=category, source=text)


def generate_tests_for_module(
    *,
    module_path: str,
    repo_root: Path,
    priorities: tuple[str, ...] = ("high",),
    model: str | None = None,
) -> list[GeneratedTest]:
    """Full pipeline: enumerate + generate. Returns one test per matching category."""
    module_full = (repo_root / module_path).resolve()
    module_source = module_full.read_text(encoding="utf-8")
    import_path = _module_path_to_import_path(module_path)
    categories = enumerate_categories(module_path=module_path, repo_root=repo_root, model=model)
    selected = [c for c in categories if c.priority in priorities]
    return [
        generate_test_for_category(
            module_source=module_source,
            category=cat,
            import_path=import_path,
            model=model,
        )
        for cat in selected
    ]


def _module_path_to_import_path(module_path: str) -> str:
    """Turn 'fixtures/sample_repo/bulk_insert.py' into 'bulk_insert'.

    Heuristic: strip the .py suffix, take the last component. Works for the
    common case of a single-module test target. For nested packages, the
    caller should pass a real import path through the public API.
    """
    p = Path(module_path)
    return p.stem


def _parse_categories(response_text: str) -> list[TestCategory]:
    payload = _extract_json_array(response_text)
    if payload is None:
        return []
    try:
        raw = json.loads(payload)
    except json.JSONDecodeError:
        return []
    if not isinstance(raw, list):
        return []
    out: list[TestCategory] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            out.append(TestCategory(
                name=str(item.get("name", "")),
                intent=str(item.get("intent", "")),
                priority=str(item.get("priority", "medium")),
            ))
        except Exception:  # noqa: BLE001
            continue
    return out


_FENCE_RE = re.compile(r"```(?:json)?\s*(.+?)```", re.S)


def _extract_json_array(text: str) -> str | None:
    text = text.strip()
    if text.startswith("["):
        return text
    m = _FENCE_RE.search(text)
    if m:
        candidate = m.group(1).strip()
        if candidate.startswith("["):
            return candidate
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]
    return None


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        # remove first line (```python or ```)
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text
