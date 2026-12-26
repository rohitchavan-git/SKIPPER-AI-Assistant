"""Long-term memory and notes, kept as plain files in SKIPPER_HOME (~/.skipper).

memory.json      facts he was asked to remember (`>> remember ...`)
notes.md         notes you dictate (`>> note ...`), newest last
instructions.md  your own standing instructions (`skipper instructions "..."`)
about.md         who you are, in your words (Settings > About you, `skipper about "..."`, #24)

A fact can belong to a project (#12): then it goes into the prompt only when you
name that project, or the mode with its name is on.

Nothing here leaves the computer except the remembered facts, your
instructions and About you, which go into the prompt so the model can use them.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

MAX_FACTS = 100
MAX_FACT_CHARS = 300
MAX_INSTRUCTIONS_CHARS = 4000
MAX_ABOUT_CHARS = 2000
MAX_PROJECT_CHARS = 40


@dataclass
class Fact:
    """One remembered fact, with where it came from (#12): shown in Memory… and `skipper memory`."""
    text: str
    when: float = 0.0  # when he saved it (0: before 0.15, unknown)
    source: str = ""  # "you asked", "Claude Code asked", or "" (unknown)
    project: str = ""  # "" for every request; else only when this project comes up


def split_project(arg: str) -> tuple[str, str]:
    """"for Skipper | the release is on Friday" -> ("Skipper", "the release is on Friday"); no project: ("", arg)."""
    m = re.match(r"^for (.{1,60}?)\s*\|\s*(.+)$", arg.strip(), re.IGNORECASE | re.DOTALL)
    name = re.sub(r"^(?:the )?(?:project )?|\s+project$", "", " ".join(m.group(1).split()), flags=re.IGNORECASE) if m else ""
    return (name[:MAX_PROJECT_CHARS].strip(), m.group(2).strip()) if m and name else ("", arg)


def names(text: str, project: str) -> bool:
    """Does `text` name this project?"""
    return bool(project) and re.search(rf"(?<!\w){re.escape(project.lower())}(?!\w)", (text or "").lower()) is not None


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
        return [Fact(f, float((about.get(f) or {}).get("when", 0) or 0), str((about.get(f) or {}).get("source", "")),
                     str((about.get(f) or {}).get("project", ""))) for f in self.facts()]

    def projects(self) -> list[str]:
        """The projects he remembers something about, by name."""
        return sorted({e.project for e in self.entries() if e.project}, key=str.lower)

    def facts_for(self, text: str, mode: str = "") -> tuple[list[str], list[str]]:
        """What goes with this request: the facts for every request, and those of the projects it names (or the mode
        that's on). And the other projects, by name only."""
        about: list[str] = []
        others: list[str] = []
        for e in self.entries():
            if not e.project:
                about.append(e.text)
            elif names(text, e.project) or e.project.lower() == mode.lower():
                about.append(f"({e.project}) {e.text}")
            elif e.project not in others:
                others.append(e.project)
        return about, others

    def _save(self, facts: list[str], about: dict | None = None) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        about = self._about() if about is None else about
        kept = {f: about[f] for f in facts if f in about}  # where each one came from, for the facts still here
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"facts": facts, "about": kept}, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def remember(self, fact: str, source: str = "you asked", project: str = "") -> bool:
        fact = " ".join(fact.split())[:MAX_FACT_CHARS]
        if not fact:
            return False
        facts = [f for f in self.facts() if f.lower() != fact.lower()]
        facts.append(fact)
        about = self._about()
        same = next((p for p in self.projects() if p.lower() == project.lower()), project)  # "skipper" is Skipper
        about[fact] = {"when": round(time.time()), "source": source, **({"project": same} if same else {})}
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
        return json.dumps({"facts": [{"text": e.text, "when": e.when, "source": e.source,
                                      **({"project": e.project} if e.project else {})} for e in self.entries()],
                           "instructions": self.instructions(), "about": self.about()}, indent=2, ensure_ascii=False)

    def forget(self, words: str) -> int:
        """Remove every fact that contains `words` (case-insensitive), or is about the project with that name.
        Returns how many."""
        needle = " ".join(words.split()).lower()
        if not needle:
            return 0
        facts = self.facts()
        project = re.sub(r"^(?:the )?(?:project )?|\s+project$", "", needle)
        keep = [e.text for e in self.entries() if needle not in e.text.lower() and e.project.lower() != project]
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

    def put_back(self, added: list[str], removed: list[str], origins: dict | None = None) -> None:
        """Take back a change to the facts: drop what it added, bring back what it removed, with where it came from
        and its project (`origins`)."""
        about = {**{k: v for k, v in (origins or {}).items() if k in removed and isinstance(v, dict)}, **self._about()}
        facts = [f for f in self.facts() if f not in added]
        facts += [f for f in removed if f not in facts]
        self._save(facts[-MAX_FACTS:], about)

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

    def about(self) -> str:
        """Who you are, in your words (#24). "" when you haven't said."""
        try:
            return (self.home / "about.md").read_text(encoding="utf-8").strip()[:MAX_ABOUT_CHARS]
        except OSError:
            return ""

    def set_about(self, text: str) -> int:
        """Keep it, without lines that hold a card, ID or bank number or a code. How many lines weren't kept."""
        from .screen.privacy import private_text

        lines = text.strip()[:MAX_ABOUT_CHARS].splitlines()
        kept = [x for x in lines if not private_text(x)]
        path = self.home / "about.md"
        if not "".join(kept).strip():
            path.unlink(missing_ok=True)
        else:
            self.home.mkdir(parents=True, exist_ok=True)
            path.touch(mode=0o600)
            path.write_text("\n".join(kept) + "\n", encoding="utf-8")
        return len(lines) - len(kept)

    def set_instructions(self, text: str) -> None:
        text = text.strip()[:MAX_INSTRUCTIONS_CHARS]
        if not text:
            self.instructions_path.unlink(missing_ok=True)
            return
        self.home.mkdir(parents=True, exist_ok=True)
        self.instructions_path.write_text(text + "\n", encoding="utf-8")
