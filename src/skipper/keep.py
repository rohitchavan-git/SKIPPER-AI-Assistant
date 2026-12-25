"""What he keeps so you can get it back (plan #7): files he moves to the Trash, a copy of a file before he changes
it, and what he wrote before it's sent.

Everything is in his folder (~/.skipper) and never leaves the computer:

    kept/trashed.jsonl     every file he moved to the Trash: where it was and where it is in the Trash
    kept/copies/           a copy of each document he changed, taken before his first change in a task
    drafts.md              the text he typed before each Send, newest last, so a send you stop isn't lost

He never deletes a file: "delete" means the Trash, from where he (or Finder's Put Back) can bring it back.
Copies are kept for KEEP_DAYS days, and at most KEEP_BYTES in all; the oldest go first.
"""

from __future__ import annotations

import json
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

KEEP_DAYS = 30
KEEP_BYTES = 1_000_000_000  # 1 GB of copies at most
MAX_COPY = 100_000_000  # a file over 100 MB isn't copied (he says so)
MAX_DRAFT = 20_000


@dataclass
class Trashed:
    name: str
    was: str  # where it was
    now: str  # where it is in the Trash ("" when he couldn't tell)
    t: float
    id: str
    back: bool = False  # put back since


def _trash_url(path: Path) -> tuple[bool, str]:
    """Move to the Trash with macOS's own call: Finder's Put Back works on it too. (moved?, where it went)"""
    try:
        from Foundation import NSURL, NSFileManager
    except ImportError:  # not on a Mac
        return False, ""
    ok, url, _err = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
        NSURL.fileURLWithPath_(str(path)), None, None)
    return bool(ok), (str(url.path()) if ok and url is not None else "")


class Keep:
    def __init__(self, home: Path, trash_with=_trash_url) -> None:
        self.home = Path(home)
        self.dir = self.home / "kept"
        self.list_path = self.dir / "trashed.jsonl"
        self.copies = self.dir / "copies"
        self.drafts_path = self.home / "drafts.md"
        self._trash_with = trash_with

    # ---- the Trash, with his own list ------------------------------------------------------------------

    def trash(self, path: Path) -> tuple[bool, dict]:
        """Move a file or folder to the Trash and add it to his list. (moved?, the journal's undo)"""
        path = Path(path).expanduser()
        if not path.exists():
            return False, {}
        ok, now = self._trash_with(path)
        if not ok:
            return False, {}
        item = Trashed(path.name, str(path), now, time.time(), uuid.uuid4().hex[:8])
        self.dir.mkdir(parents=True, exist_ok=True)
        with self.list_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(item.__dict__, ensure_ascii=False) + "\n")
        return True, {"kind": "untrash", "id": item.id, "was": item.was, "now": item.now}

    def trashed(self) -> list[Trashed]:
        """What he moved to the Trash, newest first, without what's been put back."""
        items: dict[str, Trashed] = {}
        try:
            lines = self.list_path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        for line in lines:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("back"):
                if d.get("id") in items:
                    items[d["id"]].back = True
                continue
            try:
                items[d["id"]] = Trashed(**{k: d[k] for k in ("name", "was", "now", "t", "id")})
            except (KeyError, TypeError):
                continue
        return [i for i in sorted(items.values(), key=lambda i: i.t, reverse=True) if not i.back]

    def find(self, words: str) -> Trashed | None:
        """The newest thing he trashed whose name has all these words ("" = the newest)."""
        want = [w for w in words.lower().replace("_", " ").replace("-", " ").split() if w not in _FILLER]
        for item in self.trashed():
            name = item.name.lower().replace("_", " ").replace("-", " ")
            if all(w in name for w in want):
                return item
        return None

    def put_back(self, undo: dict) -> str:
        """Bring a file back from the Trash to where it was. "" when it's back, else why not: "taken" (something
        else is there now), "gone" (it isn't in the Trash any more: emptied, or put back by hand). Several at once
        ({"items": [...]}): "" when any came back."""
        if isinstance(undo.get("items"), list):
            whys = [self.put_back(i) for i in undo["items"] if isinstance(i, dict)]
            return "" if "" in whys else (whys[0] if whys else "gone")
        was, now = Path(str(undo.get("was", ""))), Path(str(undo.get("now", "")))
        if not str(undo.get("now", "")) or not now.exists():
            return "gone"
        if was.exists():
            return "taken"
        was.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(now), str(was))
        with self.list_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"id": undo.get("id", ""), "back": True, "t": time.time()}) + "\n")
        return ""

    # ---- a copy before a change -------------------------------------------------------------------------

    def copy_before(self, path: Path) -> dict | None:
        """Keep a copy of a document before he changes it. The journal's undo, or None (no such file, too big)."""
        path = Path(path).expanduser()
        if not path.is_file() or path.stat().st_size > MAX_COPY:
            return None
        day = time.strftime("%Y-%m-%d")
        dest = self.copies / day / f"{uuid.uuid4().hex[:6]}-{path.name}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        self._prune()
        return {"kind": "restore_copy", "copy": str(dest), "to": str(path)}

    def restore(self, undo: dict) -> str:
        """Put a kept copy back over the file. The version it replaces is kept too, so this can be undone.
        "" when done, "gone" when the copy has been pruned."""
        copy, to = Path(str(undo.get("copy", ""))), Path(str(undo.get("to", "")))
        if not copy.is_file():
            return "gone"
        if to.is_file():
            self.copy_before(to)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(copy, to)
        return ""

    def _prune(self) -> None:
        if not self.copies.exists():
            return
        cutoff = time.time() - KEEP_DAYS * 86400
        files = sorted((p for p in self.copies.rglob("*") if p.is_file()), key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files)
        for p in files:
            if p.stat().st_mtime >= cutoff and total <= KEEP_BYTES:
                break
            total -= p.stat().st_size
            p.unlink(missing_ok=True)
        for d in sorted(self.copies.iterdir()):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()

    # ---- drafts ---------------------------------------------------------------------------------------------

    def draft(self, text: str, where: str = "") -> bool:
        """Keep what he wrote before it's sent, in drafts.md."""
        text = (text or "").strip()[:MAX_DRAFT]
        if not text:
            return False
        if self.last_draft() == text:
            return True
        self.home.mkdir(parents=True, exist_ok=True)
        head = time.strftime("%Y-%m-%d %H:%M") + (f" · {where}" if where else "")
        new = not self.drafts_path.exists()
        with self.drafts_path.open("a", encoding="utf-8") as f:
            f.write(("# What SKIPPER wrote before sending\n" if new else "") + f"\n## {head}\n\n{text}\n")
        return True

    def last_draft(self) -> str:
        try:
            body = self.drafts_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""
        parts = body.rsplit("\n## ", 1)
        return parts[1].split("\n\n", 1)[1].strip() if len(parts) == 2 and "\n\n" in parts[1] else ""


_FILLER = {"the", "a", "an", "my", "file", "folder", "back", "put", "that", "this", "wali", "vali", "ki", "ka", "ke",
           "फ़ाइल", "फाइल", "वाली", "ची", "चा"}
