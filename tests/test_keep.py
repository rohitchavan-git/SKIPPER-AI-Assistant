"""#7: what he keeps so you can get it back. Files go to the Trash on his own list (never deleted), a document gets
a copy before his first change, what he typed goes into drafts before a Send, and the panel lists today's steps
with an Undo button on each one he can take back."""

import shutil
from pathlib import Path

import pytest

from skipper.actions import Actions, parse, ActionRefused
from skipper.journal import Journal, rows
from skipper.keep import Keep
from skipper.memory import Memory

from test_agent import act, make, step
from test_ax import board, el


def fake_trash(trash_dir: Path):
    """macOS's trashItemAtURL, for tests: moves into a folder and says where it went."""
    def move(path: Path):
        trash_dir.mkdir(parents=True, exist_ok=True)
        dest = trash_dir / path.name
        n = 2
        while dest.exists():
            dest = trash_dir / f"{path.stem} {n}{path.suffix}"
            n += 1
        shutil.move(str(path), str(dest))
        return True, str(dest)
    return move


@pytest.fixture
def keep(tmp_path):
    return Keep(tmp_path / "home", trash_with=fake_trash(tmp_path / "Trash"))


def test_the_trash_on_his_own_list_and_back(tmp_path, keep):
    f = tmp_path / "docs" / "Budget 2026.xlsx"
    f.parent.mkdir()
    f.write_text("numbers")
    ok, undo = keep.trash(f)
    assert ok and not f.exists() and undo["kind"] == "untrash" and undo["was"] == str(f)
    assert [i.name for i in keep.trashed()] == ["Budget 2026.xlsx"]
    assert keep.find("budget").name == "Budget 2026.xlsx" and keep.find("the budget file").name == "Budget 2026.xlsx"
    assert keep.find("taxes") is None
    assert keep.put_back(undo) == "" and f.read_text() == "numbers" and keep.trashed() == []
    assert keep.put_back(undo) == "gone"


def test_put_back_never_overwrites(tmp_path, keep):
    f = tmp_path / "a.txt"
    f.write_text("old")
    _, undo = keep.trash(f)
    f.write_text("someone made a new one")
    assert keep.put_back(undo) == "taken" and f.read_text() == "someone made a new one"


def test_several_come_back_together(tmp_path, keep):
    files = [tmp_path / n for n in ("a.txt", "b.txt")]
    undos = []
    for f in files:
        f.write_text(f.name)
        undos.append(keep.trash(f)[1])
    assert keep.put_back({"kind": "untrash", "items": undos}) == "" and all(f.exists() for f in files)


def test_a_copy_before_a_change_and_putting_it_back(tmp_path, keep):
    doc = tmp_path / "Letter.txt"
    doc.write_text("Dear Asha,")
    undo = keep.copy_before(doc)
    assert undo["kind"] == "restore_copy" and Path(undo["copy"]).read_text() == "Dear Asha,"
    doc.write_text("Dear Asha, PS")
    assert keep.restore(undo) == "" and doc.read_text() == "Dear Asha,"
    copies = [p for p in keep.copies.rglob("*") if p.is_file()]
    assert sorted(p.read_text() for p in copies) == ["Dear Asha,", "Dear Asha, PS"]  # the replaced one too
    assert keep.copy_before(tmp_path / "missing.txt") is None


def test_old_copies_are_pruned(tmp_path, keep, monkeypatch):
    import os
    import time

    doc = tmp_path / "x.txt"
    doc.write_text("1")
    old = Path(keep.copy_before(doc)["copy"])
    os.utime(old, (time.time() - 40 * 86400,) * 2)
    keep.copy_before(doc)
    assert not old.exists()


def test_drafts_before_sends(keep):
    assert keep.draft("See you at 5", where="Mail") and keep.last_draft() == "See you at 5"
    assert keep.draft("See you at 5", where="Mail")  # the same text isn't kept twice
    body = keep.drafts_path.read_text()
    assert body.count("See you at 5") == 1 and "Mail" in body and not keep.draft("  ")


# ---- the commands --------------------------------------------------------------------------------------------


def actions_for(tmp_path, keep):
    a = Actions(Memory(tmp_path / "home"), say=print, log=lambda _l: None)
    a.system, a.keep, a.home = "Darwin", keep, tmp_path
    a.journal = Journal(tmp_path / "home")
    return a


def test_trash_and_putback_commands(tmp_path, keep):
    assert parse(">> delete ~/Desktop/old.txt").verb == "trash" and parse("restore budget").verb == "putback"
    with pytest.raises(ActionRefused):
        parse("trash old.txt")  # a full path only
    with pytest.raises(ActionRefused):
        parse("trash ~/Documents/../../etc")
    a = actions_for(tmp_path, keep)
    f = tmp_path / "Desktop" / "old notes.txt"
    f.parent.mkdir()
    f.write_text("x")
    assert a.run(f"trash {f}") == "Moved old notes.txt to the Trash. Say \u201cundo that\u201d to bring it back."
    step_ = a.journal.last()
    assert step_.what == "Moved old notes.txt to the Trash" and step_.undo["kind"] == "untrash"
    assert a.undo(step_) == (True, "") and f.exists()
    a.run(f"trash {f}")
    assert a.run("putback old notes") == "old notes.txt is back in Desktop." and f.exists()


@pytest.mark.parametrize("where", ["", "Documents", "Library/Preferences/x.plist", ".skipper/memory.json"])
def test_he_never_trashes_your_macs_own_folders(tmp_path, keep, where):
    a = actions_for(tmp_path, keep)
    target = tmp_path / where
    target.parent.mkdir(parents=True, exist_ok=True)
    if where and not target.exists():
        target.mkdir() if "." not in Path(where).name else target.write_text("x")
    reply = a.run(f"trash {target}")
    assert reply.startswith("I don't move") and target.exists()


def test_outside_your_home_folder_is_refused(tmp_path, keep):
    a = actions_for(tmp_path / "inner", keep)
    (tmp_path / "inner").mkdir()
    outside = tmp_path / "elsewhere.txt"
    outside.write_text("x")
    assert a.run(f"trash {outside}").startswith("I don't move") and outside.exists()


def test_hindi_replies(tmp_path, keep):
    a = actions_for(tmp_path, keep)
    a.lang = "hi"
    f = tmp_path / "Desktop" / "बजट.txt"
    f.parent.mkdir()
    f.write_text("x")
    assert a.run(f"trash {f}").startswith("बजट.txt ट्रैश में डाल दी।")


# ---- on the screen -------------------------------------------------------------------------------------------


def screen(tmp_path, keep, steps, control="full", front="Finder", answers=()):
    agent, brain, said, logged, asked, _ = make(tmp_path, steps, control=control, consent=control != "full",
                                                answers=list(answers))
    kept = []
    agent.keep, agent.on_kept = keep, lambda line, undo: kept.append((line, undo))
    agent.hands.front = front
    return agent, said, logged, asked, kept


def test_finders_move_to_trash_goes_through_his_list(tmp_path, keep):
    files = [tmp_path / "a.pdf", tmp_path / "b.pdf"]
    for f in files:
        f.write_text("x")
    agent, said, logged, asked, kept = screen(tmp_path, keep, [step("", [act("keys", text="cmd+backspace")]),
                                                               step("", status="done")])
    agent.hands.selection = [str(f) for f in files]
    agent.run("put the two PDFs on my desktop in the trash")
    assert agent.hands.calls == [] and not any(f.exists() for f in files)
    line, undo = kept[0]
    assert line == "\u2713 Moved 2 items to the Trash" and len(undo["items"]) == 2


def test_a_move_to_trash_button_too_and_finder_does_it_when_he_cant_read_the_selection(tmp_path, keep):
    f = tmp_path / "c.txt"
    f.write_text("x")
    agent, said, logged, asked, kept = screen(tmp_path, keep, [step("", [act("click", 1, 1)]), step("", status="done")])
    board(agent, {(1, 1): el("AXMenuItem", "Move to Trash")})
    agent.hands.selection = [str(f)]
    agent.run("trash c.txt")
    assert kept[0][0] == "\u2713 Moved c.txt to the Trash" and agent.hands.calls == []
    agent, said, logged, asked, kept = screen(tmp_path, keep, [step("", [act("click", 1, 1)]), step("", status="done")])
    board(agent, {(1, 1): el("AXMenuItem", "Move to Trash")})
    agent.run("trash it")
    assert kept == [] and agent.hands.calls == [("press", "Move to Trash")]


def test_a_copy_before_his_first_change_to_a_document(tmp_path, keep):
    doc = tmp_path / "Plan.txt"
    doc.write_text("v1")
    agent, said, logged, asked, kept = screen(tmp_path, keep, [step("", [act("type", text="more"),
                                                                         act("keys", text="cmd+s")]),
                                                               step("", status="done")], control="live",
                                              front="TextEdit")
    agent.hands.document = str(doc)
    agent.run("add a line to my plan")
    assert [line for line, _ in kept] == ["\u2713 Kept a copy of Plan.txt before changing it"]
    assert Path(kept[0][1]["copy"]).read_text() == "v1"


def test_no_copy_when_he_only_looks(tmp_path, keep):
    agent, said, logged, asked, kept = screen(tmp_path, keep, [step("It says v1.", status="done")], control="guide",
                                              front="TextEdit")
    agent.hands.document = str(tmp_path / "Plan.txt")
    agent.run("what does my plan say?", look=True)
    assert kept == []


def test_a_draft_before_send_and_he_tells_you_when_you_say_no(tmp_path, keep):
    agent, said, logged, asked, kept = screen(tmp_path, keep, [step("", [act("type", text="Running late, sorry!"),
                                                                         act("click", 1, 1)])],
                                              control="live", front="Mail", answers=[False])
    board(agent, {(1, 1): el("AXButton", "Send")})
    agent.run("reply to Asha that I'm running late")
    assert keep.last_draft() == "Running late, sorry!"
    assert "I kept what I wrote in your drafts (~/.skipper/drafts.md)." in said


# ---- the panel's window ---------------------------------------------------------------------------------------


def test_the_windows_rows(tmp_path):
    j = Journal(tmp_path)
    j.add("\u2713 Opened Notes", why="app")
    a = j.add("\u2713 Moved a.txt to the Trash", undo={"kind": "untrash", "was": "/x/a.txt", "now": "/t/a.txt"})
    j.add("\u2713 Kept a copy of Plan.txt before changing it", undo={"kind": "restore_copy", "copy": "c", "to": "t"})
    j.add("\u21b6 Undid: Moved a.txt to the Trash", undid=a.id)
    r = rows(j)
    assert [x.what for x in r] == ["Kept a copy of Plan.txt before changing it", "Moved a.txt to the Trash",
                                   "Opened Notes"]
    assert [x.state for x in r] == ["undo", "undone", ""] and r[0].undo_label == "Put the copy back"


def test_the_controller_undoes_from_the_window(tmp_path, keep):
    from types import SimpleNamespace

    from skipper.app.controller import Controller

    f = tmp_path / "Desktop" / "z.txt"
    f.parent.mkdir()
    f.write_text("x")
    a = actions_for(tmp_path, keep)
    a.run(f"trash {f}")
    fake = SimpleNamespace(cfg=SimpleNamespace(reply_language="en", title="Boss"),
                           assistant=lambda: SimpleNamespace(journal=a.journal, actions=a))
    step_id = rows(a.journal)[0].id
    assert Controller.undo_step(fake, step_id) == "Done, I took that back: Moved z.txt to the Trash."
    assert f.exists() and rows(a.journal)[0].state == "undone"
    assert Controller.undo_step(fake, step_id).startswith("I haven't done anything to take back")
