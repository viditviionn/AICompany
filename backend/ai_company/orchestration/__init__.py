"""Orchestration package.

`run_project` is exposed lazily (via __getattr__) so that importing a submodule
like `orchestration.state` doesn't eagerly pull in runner -> graph -> agents and
create an import cycle. Callers may still do `from ai_company.orchestration import
run_project`."""

__all__ = ["run_project"]


def __getattr__(name: str):
    if name == "run_project":
        from .runner import run_project

        return run_project
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
