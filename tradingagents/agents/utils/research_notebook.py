"""Cross-session research notebook for reusable analysis knowledge.

The decision log (:class:`tradingagents.agents.utils.memory.TradingMemoryLog`)
records *decisions and their profit/loss* — it can only be written once the
market outcome is known, and it recalls prior entries by recency. This notebook
is the complement: it stores reusable analysis *frameworks* and cross-company
*insights* (e.g. "DCF with 3% terminal growth; core driver is data-center
demand"), written right after an analysis without waiting for any outcome, and
recalled by instrument and sector so a later cross-company run can build on
earlier work instead of starting from scratch.

Format mirrors the decision log's naive, dependency-free approach: an
append-only markdown file, HTML-comment separators, atomic temp-file writes.
Each entry carries a date, so historical/backtest runs filter it point-in-time
with the same ``as_of`` cutoff used for lessons.
"""

from pathlib import Path


class ResearchNotebook:
    """Append-only markdown store of reusable research frameworks/insights."""

    # HTML comment: cannot appear in LLM prose, so it is a safe hard delimiter.
    _SEPARATOR = "\n\n<!-- NOTE_END -->\n\n"

    def __init__(self, config: dict | None = None):
        cfg = config or {}
        self._enabled = cfg.get("research_memory_enabled", True)
        self._log_path = None
        path = cfg.get("research_notebook_path")
        if path:
            self._log_path = Path(path).expanduser()
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
        self._max_entries = cfg.get("research_notebook_max_entries")

    # --- Write path ---

    def add_note(
        self,
        trade_date: str,
        ticker: str,
        content: str,
        sector: str | None = None,
        tags: list[str] | None = None,
    ) -> None:
        """Append one note. No LLM call here — ``content`` is already distilled."""
        if not self._enabled or not self._log_path or not content or not content.strip():
            return
        tag = self._build_tag(trade_date, ticker, sector, tags)
        entry = f"{tag}\nNOTE:\n{content.strip()}{self._SEPARATOR}"
        with open(self._log_path, "a", encoding="utf-8") as f:
            f.write(entry)
        self._apply_rotation()

    # --- Read path ---

    def load_entries(self) -> list[dict]:
        """Parse all notes from the file. Returns a list of dicts (oldest first)."""
        if not self._log_path or not self._log_path.exists():
            return []
        text = self._log_path.read_text(encoding="utf-8")
        raw_entries = [e.strip() for e in text.split(self._SEPARATOR) if e.strip()]
        entries = []
        for raw in raw_entries:
            parsed = self._parse_entry(raw)
            if parsed:
                entries.append(parsed)
        return entries

    def get_relevant_notes(
        self,
        ticker: str,
        sector: str | None = None,
        tags: list[str] | None = None,
        as_of: str | None = None,
        n: int = 5,
    ) -> str:
        """Return a formatted block of relevant notes for prompt injection.

        Recall rules: notes for the same ``ticker`` come first, then notes that
        match ``sector`` or any of ``tags`` (this is what makes cross-company
        reuse work — a NVDA run surfaces an AAPL note tagged the same sector).
        At most ``n`` notes, most recent first.

        When ``as_of`` (yyyy-mm-dd) is given, only notes dated on or before it
        are considered, so a historical/backtest run cannot read notes written
        in its future. ``as_of=None`` disables the filter (live behaviour).
        """
        if not self._enabled:
            return ""
        entries = self.load_entries()
        if as_of is not None:
            entries = [e for e in entries if e["date"] <= as_of]
        if not entries:
            return ""

        want_tags = {t.lower() for t in (tags or []) if t}
        want_sector = sector.lower() if sector else None

        same, related = [], []
        for e in reversed(entries):  # most recent first
            if e["ticker"] == ticker:
                same.append(e)
            elif self._matches(e, want_sector, want_tags):
                related.append(e)

        chosen = (same + related)[:n]
        if not chosen:
            return ""
        return "\n\n".join(self._format(e) for e in chosen)

    # --- Helpers ---

    @staticmethod
    def _matches(entry: dict, want_sector: str | None, want_tags: set[str]) -> bool:
        if want_sector and entry["sector"] and entry["sector"].lower() == want_sector:
            return True
        if want_tags and {t.lower() for t in entry["tags"]} & want_tags:
            return True
        return False

    @staticmethod
    def _build_tag(trade_date, ticker, sector, tags) -> str:
        parts = [str(trade_date), str(ticker)]
        parts.append(f"sector:{sector}" if sector else "sector:")
        parts.append("tags:" + (",".join(t for t in (tags or []) if t)))
        return "[" + " | ".join(parts) + "]"

    def _apply_rotation(self) -> None:
        """Drop the oldest notes once the count exceeds ``max_entries``."""
        if not self._max_entries or self._max_entries <= 0 or not self._log_path:
            return
        if not self._log_path.exists():
            return
        text = self._log_path.read_text(encoding="utf-8")
        blocks = [b for b in text.split(self._SEPARATOR) if b.strip()]
        if len(blocks) <= self._max_entries:
            return
        kept = blocks[len(blocks) - self._max_entries:]
        new_text = self._SEPARATOR.join(kept) + self._SEPARATOR
        tmp_path = self._log_path.with_suffix(".tmp")
        tmp_path.write_text(new_text, encoding="utf-8")
        tmp_path.replace(self._log_path)

    @staticmethod
    def _parse_entry(raw: str) -> dict | None:
        lines = raw.strip().splitlines()
        if not lines:
            return None
        tag_line = lines[0].strip()
        if not (tag_line.startswith("[") and tag_line.endswith("]")):
            return None
        fields = [f.strip() for f in tag_line[1:-1].split("|")]
        if len(fields) < 2:
            return None
        sector = None
        tags: list[str] = []
        for f in fields[2:]:
            if f.startswith("sector:"):
                sector = f[len("sector:"):].strip() or None
            elif f.startswith("tags:"):
                tags = [t.strip() for t in f[len("tags:"):].split(",") if t.strip()]
        body = "\n".join(lines[1:]).strip()
        if body.startswith("NOTE:"):
            body = body[len("NOTE:"):].strip()
        return {
            "date": fields[0],
            "ticker": fields[1],
            "sector": sector,
            "tags": tags,
            "content": body,
        }

    @staticmethod
    def _format(e: dict) -> str:
        label_bits = [e["date"], e["ticker"]]
        if e["sector"]:
            label_bits.append(e["sector"])
        header = " | ".join(label_bits)
        return f"[{header}]\n{e['content']}"
