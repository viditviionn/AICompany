"""Developer Agent — backwards-compatible alias.

The Developer is the Backend engineer. Specialized engineers live in
engineers.py; this module preserves the original import path."""

from __future__ import annotations

from .engineers import BackendEngineer


class DeveloperAgent(BackendEngineer):
    name = "dev"
    domain = "Backend"
    role = "backend"
