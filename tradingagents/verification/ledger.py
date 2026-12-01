"""Hard computation ledger: unforgeable provenance for computed numbers.

Why a ledger and not just a citation string the model writes:

    A ``[calc:...]`` tag the model types into its prose is itself an unverified
    claim — the model can append a plausible-looking tag to a number it never
    computed ("citation laundering"), which looks *more* trustworthy while being
    just as fabricated.  So the id must be minted by the system, not the model.

Each :func:`ComputationLedger.register` call (invoked from the ``execute_python``
tool) mints a random id the model cannot guess and stores the code, stdout, and
``result`` that produced it.  The tool returns ``[calc:<id>]`` to the model.
Later, the deterministic verifier can prove a cited number is real: the id must
exist in the ledger and the stated value must match the stored output.

The ledger is run-scoped.  The graph resets it at the start of each run
(:func:`reset_current_ledger`, called from ``begin_run``) and the tool and the
verification node read the active one via :func:`get_current_ledger`.  A single
process-level current ledger mirrors the existing ``current_ticker`` /
``current_trade_date`` convention and is safe because runs are serialized (the
web layer uses a single-worker queue; the CLI runs one analysis at a time).
"""

from __future__ import annotations

import re
import secrets
import threading
from dataclasses import dataclass

# A provenance stamp as it appears in report text, e.g. ``[calc:a1b2c3]``.
# Ids are 6+ lowercase hex chars (``secrets.token_hex(3)``); accept longer in
# case the mint width is ever widened.
STAMP_RE = re.compile(r"\[calc:([0-9a-f]{6,})\]")

# Matches signed integers/decimals with optional thousands separators and
# scientific notation: ``1,234.50``, ``-0.37``, ``1.2e-3``, ``42``.
_NUM_RE = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?(?:[eE][-+]?\d+)?")


def format_stamp(calc_id: str) -> str:
    """Render a ledger id as the stamp the model is asked to cite."""
    return f"[calc:{calc_id}]"


def extract_numbers(text: str) -> list[float]:
    """Pull every parseable number out of free text (thousands-separator aware)."""
    out: list[float] = []
    for m in _NUM_RE.finditer(text or ""):
        token = m.group().replace(",", "")
        try:
            out.append(float(token))
        except ValueError:
            continue
    return out


@dataclass
class LedgerEntry:
    """One registered computation: the code that ran and what it produced."""

    calc_id: str
    code: str
    stdout: str
    result: str | None

    @property
    def numbers(self) -> list[float]:
        """Every number that appears in this computation's stdout and result.

        A stated value is considered faithful to the computation if it matches
        any of these (within the verifier's rounding tolerance).
        """
        return extract_numbers(f"{self.stdout}\n{self.result or ''}")


class ComputationLedger:
    """Run-scoped store of computations keyed by a system-minted id."""

    def __init__(self) -> None:
        self._entries: dict[str, LedgerEntry] = {}
        self._lock = threading.Lock()

    def register(self, code: str, stdout: str | None, result: str | None) -> str:
        """Store one computation and return a fresh, unforgeable id to cite."""
        with self._lock:
            calc_id = secrets.token_hex(3)
            while calc_id in self._entries:  # astronomically unlikely; be safe
                calc_id = secrets.token_hex(3)
            self._entries[calc_id] = LedgerEntry(
                calc_id=calc_id, code=code, stdout=stdout or "", result=result
            )
            return calc_id

    def get(self, calc_id: str) -> LedgerEntry | None:
        return self._entries.get(calc_id)

    def ids(self) -> list[str]:
        return list(self._entries)

    def __contains__(self, calc_id: object) -> bool:
        return calc_id in self._entries

    def __len__(self) -> int:
        return len(self._entries)


# --- process-level current ledger ------------------------------------------
# Runs are serialized, so a single module-level current ledger is sufficient and
# matches the existing process-global run-context convention in dataflows.config.
_CURRENT: dict[str, ComputationLedger] = {}


def reset_current_ledger() -> ComputationLedger:
    """Start a fresh ledger for a new run and make it current. Returns it."""
    ledger = ComputationLedger()
    _CURRENT["ledger"] = ledger
    return ledger


def get_current_ledger() -> ComputationLedger | None:
    """The ledger for the active run, or ``None`` if no run has started one."""
    return _CURRENT.get("ledger")
