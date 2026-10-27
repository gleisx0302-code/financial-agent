"""Sandboxed code execution for agent-driven quantitative analysis.

Exposes :func:`run_in_sandbox`, which runs model-generated Python in an
isolated child process with a time limit, a best-effort memory cap, and
network/data-fetch imports blocked. See ``runner.py`` for the hardening
boundary (and why Docker is the production upgrade on macOS).
"""

from .runner import run_in_sandbox

__all__ = ["run_in_sandbox"]
