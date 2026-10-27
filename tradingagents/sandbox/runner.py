"""Run untrusted, model-generated Python in an isolated subprocess.

Safety boundary (v1, best-effort, portable to macOS which has no seccomp):
  * fresh child process invoked with a minimal environment, so API keys and
    other secrets in the parent env never reach executed code;
  * an import guard that blocks network and market-data modules, so code
    cannot fetch data — in particular it cannot reach *future* data past the
    analysis date, which would break point-in-time correctness;
  * a wall-clock timeout that kills runaway code;
  * a best-effort address-space cap via ``resource`` (guarded: some platforms,
    notably macOS, do not enforce ``RLIMIT_AS`` reliably).

This does NOT fully contain hostile code (a subprocess can still shell out).
It is sized for a research project; the hardened upgrade is to run the same
harness inside a locked-down Docker container (no network namespace), selected
via ``config["code_execution_backend"] == "docker"``. Only the subprocess
backend is implemented here.
"""

import json
import pickle
import subprocess
import sys
import tempfile
from pathlib import Path

# Modules the sandbox refuses to import. The point is to stop executed code
# from fetching ANY data: without a network client it cannot reach data dated
# after the analysis date, so point-in-time correctness is preserved.
#
# ``socket`` and ``ssl`` are the real chokepoint — every network client, stdlib
# or third-party (urllib.request, http.client, ftplib, requests, httpx, ...),
# ultimately imports socket, so blocking it neutralises them all even when the
# wrapper module itself imports fine. The named third-party clients are listed
# too so a blocked fetch gives a clear "blocked" message instead of an obscure
# socket failure deep in a library.
#
# Deliberately NOT blocked, because the scientific stack needs them at import:
# ``os`` and ``subprocess`` (numpy/pandas), and ``urllib``/``http`` (pandas
# imports ``urllib.parse`` — a pure parser with no socket use). Shelling out via
# os/subprocess therefore stays possible — the acknowledged residual risk of the
# subprocess backend, closed by running under Docker in production.
BLOCKED_IMPORTS = (
    "socket", "ssl", "requests", "httpx", "aiohttp", "websocket",
    "websockets", "ftplib", "telnetlib", "smtplib", "yfinance",
    "pandas_datareader", "alpha_vantage", "fredapi",
)

# Sentinel that frames the JSON result on the child's stdout, so we can
# separate it from anything the user code printed.
_MARKER = "<<<SANDBOX_JSON>>>"

# The child-side harness. Installs the import guard FIRST, then loads the
# injected variables (e.g. a point-in-time ``df``) and executes user code,
# capturing stdout and a conventional ``result`` variable.
_HARNESS = r'''
import builtins, json, pickle, sys, io, contextlib

_blocked = set(json.loads(sys.argv[1]))
_real_import = builtins.__import__


def _guarded_import(name, *args, **kwargs):
    root = name.split(".")[0]
    if root in _blocked:
        raise ImportError("import of %r is blocked in the sandbox" % name)
    return _real_import(name, *args, **kwargs)


builtins.__import__ = _guarded_import

with open(sys.argv[2], "rb") as fh:
    _injected = pickle.load(fh)

_ns = {"__name__": "__sandbox__"}
_ns.update(_injected)

_code = open(sys.argv[3], encoding="utf-8").read()
_buf = io.StringIO()
_error = None
try:
    with contextlib.redirect_stdout(_buf):
        exec(_code, _ns)
except Exception as exc:  # surface the user-code error, don't crash the harness
    _error = "%s: %s" % (type(exc).__name__, exc)

_result = _ns.get("result", None)
try:
    _result_repr = repr(_result)
except Exception:
    _result_repr = "<unreprable result>"

print(_MARKER + json.dumps({
    "stdout": _buf.getvalue(),
    "result": None if _result is None else _result_repr,
    "error": _error,
}))
'''.replace("_MARKER", repr(_MARKER))


def _limit_setter(max_memory_mb):
    """Return a ``preexec_fn`` that caps the child's address space.

    Best-effort: wrapped in try/except because macOS does not reliably honour
    ``RLIMIT_AS`` and setting it too low can abort interpreter startup. A
    failure here must not prevent the run — the timeout is the hard guard.
    """
    def _apply():  # runs in the child after fork, before exec
        try:
            import resource
            soft = int(max_memory_mb) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (soft, soft))
        except Exception:
            pass

    return _apply


def run_in_sandbox(
    code: str,
    injected_vars: dict | None = None,
    timeout_s: int = 15,
    max_memory_mb: int = 2048,
) -> dict:
    """Execute ``code`` in an isolated subprocess.

    ``injected_vars`` are pickled and made available as globals in the child
    (e.g. ``{"df": <DataFrame>}``). Returns a dict:
      * ``{"ok": True, "stdout": str, "result": str | None, "error": str | None}``
        where ``error`` is a user-code exception message (the harness ran) and
        ``result`` is ``repr()`` of a ``result`` variable if the code set one;
      * ``{"ok": False, "error": str}`` when the harness itself failed
        (timeout, non-zero exit, no framed output).
    """
    injected_vars = injected_vars or {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "code.py").write_text(code, encoding="utf-8")
        (tmp / "harness.py").write_text(_HARNESS, encoding="utf-8")
        try:
            (tmp / "vars.pkl").write_bytes(pickle.dumps(injected_vars))
        except Exception as exc:
            return {"ok": False, "error": f"could not serialize injected vars: {exc}"}

        # Minimal env: no secrets, but keep PATH/HOME so the interpreter and
        # its site-packages (pandas/numpy) resolve. No PYTHON* vars are passed,
        # which also neutralises PYTHONPATH injection.
        env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(tmp)}

        try:
            proc = subprocess.run(
                [sys.executable, str(tmp / "harness.py"),
                 json.dumps(list(BLOCKED_IMPORTS)),
                 str(tmp / "vars.pkl"), str(tmp / "code.py")],
                capture_output=True, text=True, timeout=timeout_s,
                cwd=str(tmp), env=env,
                preexec_fn=_limit_setter(max_memory_mb),
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": f"execution timed out after {timeout_s}s"}
        except Exception as exc:
            return {"ok": False, "error": f"sandbox failed to start: {exc}"}

        if _MARKER in proc.stdout:
            payload = proc.stdout.split(_MARKER, 1)[1].strip()
            try:
                data = json.loads(payload)
                return {"ok": True, **data}
            except json.JSONDecodeError:
                pass
        stderr = (proc.stderr or "").strip()
        return {"ok": False, "error": stderr[:2000] or "sandbox produced no output"}
