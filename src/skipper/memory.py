"""Long-term memory and notes, kept as plain files in SKIPPER_HOME (~/.skipper).

memory.json      facts he was asked to remember (`>> remember ...`)
notes.md         notes you dictate (`>> note ...`), newest last
instructions.md  your own standing instructions (`skipper instructions "..."`)

Nothing here leaves the computer except the remembered facts and your
instructions, which go into the prompt so the model can use them.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

MAX_FACTS = 100
MAX_FACT_CHARS = 300
MAX_INSTRUCTIONS_CHARS = 4000


@dataclass
class Fact:
    """One remembered fact, with where it came from (#12): shown in Memory… and `skipper memory`."""
    text: str
    when: float = 0.0  # when he saved it (0: before 0.15, unknown)
    source: str = ""  # "you asked", "Claude Code asked", or "" (unknown)


class Memory:
    def __init__(self, home: Path) -> None:
        self.home = Path(home)
        self.path = self.home / "memory.json"
        self.notes_path = self.home / "notes.md"
        self.instructions_path = self.home / "instructions.md"

    def facts(self) -> list[str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [str(f) for f in data.get("facts", []) if str(f).strip()]

    def _about(self) -> dict:
        try:
            return dict(json.loads(self.path.read_text(encoding="utf-8")).get("about", {}))
        except (OSError, ValueError, AttributeError):
            return {}

    def entries(self) -> list[Fact]:
        """Each fact with when it was saved and who asked, oldest first."""
        about = self._about()
        return [Fact(f, float((about.get(f) or {}).get("when", 0) or 0), str((about.get(f) or {}).get("source", "")))
                for f in self.facts()]

    def _save(self, facts: list[str], about: dict | None = None) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        about = self._about() if about is None else about
        kept = {f: about[f] for f in facts if f in about}  # where each one came from, for the facts still here
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"facts": facts, "about": kept}, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def remember(self, fact: str, source: str = "you asked") -> bool:
        fact = " ".join(fact.split())[:MAX_FACT_CHARS]
        if not fact:
            return False
        facts = [f for f in self.facts() if f.lower() != fact.lower()]
        facts.append(fact)
        about = self._about()
        about[fact] = {"when": round(time.time()), "source": source}
        self._save(facts[-MAX_FACTS:], about)
        return True

    def delete(self, fact: str) -> bool:
        """Forget exactly this fact (the Memory window's Delete). False if it wasn't there."""
        facts = self.facts()
        if fact not in facts:
            return False
        self._save([f for f in facts if f != fact])
        return True

    def export(self) -> str:
        """Everything he remembers, with where it came from, as JSON you can keep or move (#12)."""
        return json.dumps({"facts": [{"text": e.text, "when": e.when, "source": e.source} for e in self.entries()],
                           "instructions": self.instructions()}, indent=2, ensure_ascii=False)

    def forget(self, words: str) -> int:
        """Remove every fact that contains `words` (case-insensitive). Returns how many."""
        needle = " ".join(words.split()).lower()
        if not needle:
            return 0
        facts = self.facts()
        keep = [f for f in facts if needle not in f.lower()]
        if len(keep) != len(facts):
            self._save(keep)
        return len(facts) - len(keep)

    def add_note(self, text: str) -> str:
        """Add a note. Returns the line written, so it can be taken back (remove_note)."""
        self.home.mkdir(parents=True, exist_ok=True)
        line = f"- {time.strftime('%Y-%m-%d %H:%M')}  {' '.join(text.split())}"
        with self.notes_path.open("a", encoding="utf-8") as f:
            f.write(f"{line}\n")
        return line

    def remove_note(self, line: str) -> bool:
        """Take back a note: remove the newest line that is exactly `line`. False if it isn't there any more."""
        try:
            lines = self.notes_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return False
        for i in range(len(lines) - 1, -1, -1):
            if lines[i] == line:
                del lines[i]
                tmp = self.notes_path.with_suffix(".tmp")
                tmp.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")
                tmp.replace(self.notes_path)
                return True
        return False

    def put_back(self, added: list[str], removed: list[str]) -> None:
        """Take back a change to the facts: drop what it added, bring back what it removed."""
        facts = [f for f in self.facts() if f not in added]
        facts += [f for f in removed if f not in facts]
        self._save(facts[-MAX_FACTS:])

    def reset(self) -> int:
        """Forget every remembered fact. A copy is kept in memory.json.bak. Returns how many."""
        facts = self.facts()
        if self.path.exists():
            self.path.replace(self.path.with_suffix(".json.bak"))
        return len(facts)

    def instructions(self) -> str:
        try:
            return self.instructions_path.read_text(encoding="utf-8").strip()[:MAX_INSTRUCTIONS_CHARS]
        except OSError:
            return ""

    def set_instructions(self, text: str) -> None:
        text = text.strip()[:MAX_INSTRUCTIONS_CHARS]
        if not text:
            self.instructions_path.unlink(missing_ok=True)
            return
        self.home.mkdir(parents=True, exist_ok=True)
        self.instructions_path.write_text(text + "\n", encoding="utf-8")
