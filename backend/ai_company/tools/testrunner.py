"""Shared test-execution logic.

Runs a workspace's test suite via pytest when available, otherwise a built-in
runner that imports each module and executes its test_* functions (so assertions
are genuinely checked offline). Used by both the QA agent and the `run_tests`
tool, so there's a single source of truth for "what passing means"."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path


async def run_test_suite(workspace: Path) -> tuple[bool, str]:
    # Recurse: multi-file projects (e.g. from the Aider backend) keep code in
    # subdirectories, so a top-level-only glob would miss them.
    if not workspace.exists() or not any(workspace.rglob("*.py")):
        return False, "No artifacts to test."

    if importlib.util.find_spec("pytest") is not None:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "pytest", "-q", str(workspace),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate()
        return proc.returncode == 0, out.decode()[-1000:]

    return await _builtin_runner(workspace)


async def _builtin_runner(workspace: Path) -> tuple[bool, str]:
    for py in sorted(workspace.glob("*.py")):
        try:
            compile(py.read_text(), str(py), "exec")
        except SyntaxError as exc:
            return False, f"{py.name}: syntax error: {exc}"

    runner = workspace / "_runner.py"
    runner.write_text(
        "import importlib, sys\n"
        "m = importlib.import_module(sys.argv[1][:-3])\n"
        "fns = [getattr(m, n) for n in dir(m) if n.startswith('test_')]\n"
        "[f() for f in fns]\n"
        "print(f'{len(fns)} test(s) passed')\n"
    )
    try:
        for test in sorted(workspace.glob("test_*.py")):
            proc = await asyncio.create_subprocess_exec(
                sys.executable, runner.name, test.name, cwd=str(workspace),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            )
            out, _ = await proc.communicate()
            if proc.returncode != 0:
                text = out.decode()
                # Generated tests usually `import pytest`; without it even the
                # fallback can't import them. Report this as an environment gap,
                # not a code defect, so it isn't blamed on the engineers.
                if "No module named 'pytest'" in text:
                    return False, (f"{test.name}: test harness unavailable — pytest "
                                   "is not installed (install the 'qa' extra).")
                return False, f"{test.name} failed:\n{text[-700:]}"
        return True, "All tests passed (built-in runner; pytest not installed)."
    finally:
        runner.unlink(missing_ok=True)
