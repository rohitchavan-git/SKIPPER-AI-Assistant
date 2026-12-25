import base64
import json
import os
import stat
import sys
import textwrap

import httpx
import pytest

from skipper.config import Config
from skipper.providers import create_provider
from skipper.providers.base import ProviderError, parse_json_object
from skipper.providers.chatgpt import ChatGPTProvider, codex_signed_in, render_conversation
from skipper.providers.openai_compat import DEFAULT_OPENAI_MODEL, OpenAICompatProvider
from skipper.screen.agent import STEP_SCHEMA

FAKE_CODEX = textwrap.dedent('''\
    """Stands in for the Codex CLI: records how it was called, answers like `codex exec --json`."""
    import json, os, sys
    args = sys.argv[1:]
    log = os.environ["FAKE_CODEX_LOG"]
    mode = os.environ.get("FAKE_CODEX_MODE", "ok")
    if args[:2] == ["login", "status"]:
        sys.exit(0 if mode != "signed-out" else 1)
    if args == ["exec", "--help"]:  # what this Codex supports ("old": none of the lockdown)
        print("" if mode == "old" else "--ignore-user-config  --ignore-rules  --no-subagents  --disable <FEATURE>")
        sys.exit(0)
    if args == ["features", "list"]:
        print("" if mode == "old" else "shell_tool  stable  true\\nunified_exec  stable  true\\nview_image  stable  true\\n"
              "browser_use  stable  true\\nplugins  stable  true\\napply_patch_freeform  removed  false")
        sys.exit(0)
    prompt = sys.stdin.read()
    image = next((a.split("=", 1)[1] for a in args if a.startswith("--image=")), None)
    with open(log, "w") as f:
        json.dump({{"args": args, "prompt": prompt, "cwd": os.getcwd(),
                   "openai_key_seen": "OPENAI_API_KEY" in os.environ,
                   "image_bytes": os.path.getsize(image) if image else 0}}, f)
    if mode == "signed-out":
        print("Error: Not logged in. Run codex login", file=sys.stderr)
        sys.exit(1)
    if mode == "limit":
        print(json.dumps({{"type": "turn.failed", "error": {{"message": "You've hit your usage limit."}}}}))
        sys.exit(1)
    def emit(e):
        print(json.dumps(e), flush=True)
    emit({{"type": "thread.started", "thread_id": "t1"}})
    emit({{"type": "item.completed", "item": {{"id": "i0", "type": "reasoning", "text": "thinking"}}}})
    if "--output-schema" in args:
        answer = json.dumps({{"say": "On it.", "actions": [], "status": "done", "question": None}})
        out = args[args.index("-o") + 1]
        with open(out, "w") as f:
            f.write(answer)
    else:
        answer = "Good evening, Boss. Opening Safari.\\n>> open_app Safari"
    emit({{"type": "item.completed", "item": {{"id": "i1", "type": "agent_message", "text": answer}}}})
    emit({{"type": "turn.completed", "usage": {{}}}})
''')


@pytest.fixture
def codex(tmp_path, monkeypatch):
    script = tmp_path / "fake_codex.py"
    script.write_text(FAKE_CODEX.format())
    exe = tmp_path / "codex"  # a shell wrapper: a #! line can't hold a path with spaces
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "codex-call.json"
    monkeypatch.setenv("SKIPPER_CODEX", str(exe))
    monkeypatch.setenv("FAKE_CODEX_LOG", str(log))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-reach-codex")

    def last_call():
        return json.loads(log.read_text())

    return last_call


def test_chat_goes_through_codex_on_the_chatgpt_plan(tmp_path, codex):
    p = ChatGPTProvider(home=tmp_path)
    reply = "".join(p.stream("You are Rohit.", [{"role": "user", "content": "open safari"}]))
    assert reply == "Good evening, Boss. Opening Safari.\n>> open_app Safari"
    call = codex()
    assert call["args"][:2] == ["exec", "--json"]
    for flag in ["--ephemeral", "--skip-git-repo-check", "read-only"]:
        assert flag in call["args"]
    assert "-m" not in call["args"]  # Codex picks the recommended model
    assert not call["openai_key_seen"]  # always the plan sign-in, never an API key
    assert os.path.realpath(call["cwd"]) == os.path.realpath(tmp_path / "codex-work")
    assert call["args"][call["args"].index("-C") + 1] == str(tmp_path / "codex-work")
    assert "You are Rohit." in call["prompt"] and "User: open safari" in call["prompt"]


def test_chatgpt_can_only_answer(tmp_path, codex):
    """F9: no config or rules of yours (so no MCP servers or plugins), no shell, browser, plugins or image files."""
    p = ChatGPTProvider(home=tmp_path)
    "".join(p.stream("s", [{"role": "user", "content": "hi"}]))
    args = codex()["args"]
    assert {"--ignore-user-config", "--ignore-rules", "--no-subagents"} <= set(args)
    off = [args[i + 1] for i, a in enumerate(args) if a == "--disable"]
    assert off == ["shell_tool", "unified_exec", "plugins", "browser_use", "view_image"]  # the ones this Codex has
    assert "read-only" in args


def test_an_old_codex_still_works_and_the_doctor_says_so(tmp_path, codex, monkeypatch):
    from skipper.providers.chatgpt import find_codex, locked_down, lockdown_args

    monkeypatch.setenv("FAKE_CODEX_MODE", "old")
    p = ChatGPTProvider(home=tmp_path)
    assert "".join(p.stream("s", [{"role": "user", "content": "hi"}])).startswith("Good evening")
    assert "--disable" not in codex()["args"] and not locked_down(lockdown_args(find_codex()))


def test_a_screen_step_attaches_the_screenshot_and_the_schema(tmp_path, codex):
    p = ChatGPTProvider("gpt-6.3-astra", home=tmp_path)
    out = p.step("rules", "Task: x", b"\xff\xd8" + b"0" * 98, "image/jpeg", STEP_SCHEMA)
    assert out == {"say": "On it.", "actions": [], "status": "done", "question": None}
    call = codex()
    assert call["image_bytes"] == 100
    assert "--output-schema" in call["args"] and call["args"][call["args"].index("-m") + 1] == "gpt-6.3-astra"
    assert call["prompt"].startswith("rules")


def test_signed_out_is_explained(tmp_path, codex, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "signed-out")
    assert not codex_signed_in()
    with pytest.raises(ProviderError, match="codex login"):
        list(ChatGPTProvider(home=tmp_path).stream("s", [{"role": "user", "content": "hi"}]))


def test_usage_limits_are_explained(tmp_path, codex, monkeypatch):
    monkeypatch.setenv("FAKE_CODEX_MODE", "limit")
    with pytest.raises(ProviderError, match="usage limit"):
        list(ChatGPTProvider(home=tmp_path).stream("s", [{"role": "user", "content": "hi"}]))


def test_signed_in(codex):
    assert codex_signed_in()


def test_missing_codex_says_how_to_install(tmp_path, monkeypatch):
    monkeypatch.setenv("SKIPPER_CODEX", str(tmp_path / "no-such-codex"))
    with pytest.raises(ProviderError, match="codex login"):
        ChatGPTProvider(home=tmp_path)


def test_chatgpt_is_the_default_brain(tmp_path, codex):
    assert Config().model == "chatgpt"
    assert create_provider(Config(home=tmp_path)).name == "chatgpt"


def test_render_conversation_keeps_turns_in_order():
    text = render_conversation("SYS", [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
                                       {"role": "user", "content": "c"}])
    assert text.index("User: a") < text.index("You: b") < text.index("User: c")


# ---- the OpenAI API route ---------------------------------------------------


def api(handler):
    p = OpenAICompatProvider("openai", "", "sk-test")
    p.http = httpx.Client(transport=httpx.MockTransport(handler))
    return p


def test_openai_step_sends_the_image_and_a_strict_schema():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        seen["auth"] = request.headers["authorization"]
        content = json.dumps({"say": "Found it.", "actions": [], "status": "done", "question": None})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    p = api(handler)
    assert p.model == DEFAULT_OPENAI_MODEL
    out = p.step("rules", "Task: x", b"JPEGDATA", "image/jpeg", STEP_SCHEMA)
    assert out["say"] == "Found it."
    user = seen["messages"][1]["content"]
    assert user[0] == {"type": "text", "text": "Task: x"}
    assert user[1]["image_url"]["url"] == "data:image/jpeg;base64," + base64.b64encode(b"JPEGDATA").decode()
    fmt = seen["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    assert seen["auth"] == "Bearer sk-test"


def test_openai_unknown_model_suggests_another():
    p = api(lambda r: httpx.Response(404, json={"error": {"message": "The model `gpt-x` does not exist"}}))
    with pytest.raises(ProviderError, match="--model openai:"):
        p.step("s", "p", b"x", "image/jpeg", STEP_SCHEMA)


def test_openai_refusal_is_reported():
    p = api(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": None, "refusal": "No."}}]}))
    with pytest.raises(ProviderError, match="declined"):
        p.step("s", "p", b"x", "image/jpeg", STEP_SCHEMA)


def test_parse_json_object_tolerates_fences_and_rejects_junk():
    assert parse_json_object('```json\n{"a": 1}\n```', "x") == {"a": 1}
    with pytest.raises(ProviderError):
        parse_json_object("no json here", "x")
    with pytest.raises(ProviderError):
        parse_json_object("{broken", "x")


def test_demo_brain_only_ever_points():
    from skipper.providers.demo import DemoProvider

    out = DemoProvider().step("s", "The attached screenshot is 1229x768 pixels.", b"", "image/jpeg", STEP_SCHEMA)
    assert [a["do"] for a in out["actions"]] == ["point"] and out["status"] == "done"
    assert out["actions"][0]["x"] == 614
