"""Standalone OpenHands runner — executed by a SEPARATE Python interpreter.

openhands-ai requires Python <=3.13, so the app (which may run on a newer
interpreter) shells out to a venv that has it installed and runs this script.
This file is NOT imported by the application; it only depends on the OpenHands
SDK. It drives the agent headless over a local workspace (in-process tool
execution — no Docker), so OpenHands writes code AND runs/debugs it itself.

Usage:  python _openhands_runner.py <workspace_dir> <message_file>
Env:    OPENAI_API_KEY (required), OH_MODEL (default gpt-4o), OH_MAX_ITERS
"""

import os
import sys

os.environ.setdefault("OPENHANDS_SUPPRESS_BANNER", "1")

from pydantic import SecretStr  # noqa: E402
from openhands.sdk import LLM, Conversation  # noqa: E402
from openhands.tools.preset.default import get_default_agent  # noqa: E402


def main() -> int:
    workspace = sys.argv[1]
    message = open(sys.argv[2], encoding="utf-8").read()

    key = os.environ.get("OPENAI_API_KEY", "")
    model = os.environ.get("OH_MODEL") or "gpt-4o"
    max_iters = int(os.environ.get("OH_MAX_ITERS", "60"))

    llm = LLM(model=model, api_key=SecretStr(key), usage_id="aicompany")
    # cli_mode=True drops the browser tool (no Playwright needed); keeps the
    # terminal + file-editor tools so the agent can build and run the project.
    agent = get_default_agent(llm=llm, cli_mode=True)
    convo = Conversation(agent=agent, workspace=workspace,
                         max_iteration_per_run=max_iters)
    convo.send_message(message)
    convo.run()
    print("OPENHANDS_RUN_COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
