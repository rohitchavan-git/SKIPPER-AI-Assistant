"""Long-term memory and notes, kept as plain files in FRIDAY_HOME (~/.friday).

memory.json      facts she was asked to remember (`>> remember ...`)
notes.md         notes you dictate (`>> note ...`), newest last
instructions.md  your own standing instructions (`friday instructions "..."`)

Nothing here leaves the computer except the remembered facts and your
instructions, which go into the prompt so the model can use them.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

MAX_FACTS = 100
MAX_FACT_CHARS = 300
MAX_INSTRUCTIONS_CHARS = 4000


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

    def _save(self, facts: list[str]) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"facts": facts}, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def remember(self, fact: str) -> bool:
        fact = " ".join(fact.split())[:MAX_FACT_CHARS]
        if not fact:
            return False
        facts = [f for f in self.facts() if f.lower() != fact.lower()]
        facts.append(fact)
        self._save(facts[-MAX_FACTS:])
        return True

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

    def add_note(self, text: str) -> Path:
        self.home.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M")
        with self.notes_path.open("a", encoding="utf-8") as f:
            f.write(f"- {stamp}  {' '.join(text.split())}\n")
        return self.notes_path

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
