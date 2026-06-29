"""CLI entry point.

Usage:
    python -m ai_company.cli "Build a function that slugifies a title"
"""

from __future__ import annotations

import asyncio
import sys

from .config import get_settings
from .llm.factory import get_llm
from .memory.db import init_db
from .observability.logging import configure_logging

BANNER = "=" * 70


async def _main(requirement: str) -> int:
    from .orchestration.runner import run_project

    configure_logging()
    await init_db()

    print(BANNER)
    print("AI COMPANY OS")
    print(f"LLM provider : {get_llm().name}")
    print(f"Requirement  : {requirement}")
    print(BANNER + "\n")

    async def emit(agent: str, message: str) -> None:
        print(f"[{agent.upper()}] {message}", flush=True)

    result = await run_project(requirement, emit=emit)

    print("\n" + BANNER)
    print(result.get("final_report") or "(no report)")
    print(f"Cost: {result.get('cost')}")
    print(BANNER)
    return 0 if result.get("qa_passed") else 1


def main() -> int:
    requirement = " ".join(sys.argv[1:]).strip() or \
        "Build a function that converts a title string into a URL slug"
    return asyncio.run(_main(requirement))


if __name__ == "__main__":
    raise SystemExit(main())
