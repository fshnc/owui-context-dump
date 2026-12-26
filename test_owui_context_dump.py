"""Standalone self-test for the owui_context_dump pair (Python 3.12, no Open WebUI install)."""

from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import pathlib
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
ACTION_PATH = HERE / "owui_context_dump_action.py"
FILTER_PATH = HERE / "owui_context_dump_filter.py"

assert "open_webui" not in sys.modules, "open_webui must not be imported before the plugins load"


def load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


MOD = load_module("owui_context_dump_action", ACTION_PATH)  # must import with no open_webui
FLT = load_module("owui_context_dump_filter", FILTER_PATH)  # same

# --------------------------------------------------------------------------
# Fake Open WebUI layer
# --------------------------------------------------------------------------

FAKE = {"chat": None, "user": object(), "chat_record": None}


def install_fake_open_webui():
    def make_mod(name):
        m = types.ModuleType(name)
        m.__path__ = []
        return m

    root = make_mod("open_webui")
    utils = make_mod("open_webui.utils")
    chat = make_mod("open_webui.utils.chat")
    models = make_mod("open_webui.models")
    users = make_mod("open_webui.models.users")

    async def generate_chat_completion(request, payload, user):
        return FAKE["chat"](request, payload, user)

    class Users:
        @staticmethod
        async def get_user_by_id(uid):
            return FAKE["user"]

    chats = make_mod("open_webui.models.chats")

    class Chats:
        @staticmethod
        async def get_chat_by_id_and_user_id(cid, uid):
            return FAKE["chat_record"]

    chat.generate_chat_completion = generate_chat_completion
    users.Users = Users
    chats.Chats = Chats
    root.utils = utils
    utils.chat = chat
    root.models = models
    models.users = users
    models.chats = chats
    sys.modules["open_webui"] = root
    sys.modules["open_webui.utils"] = utils
    sys.modules["open_webui.utils.chat"] = chat
    sys.modules["open_webui.models"] = models
    sys.modules["open_webui.models.users"] = users
    sys.modules["open_webui.models.chats"] = chats


install_fake_open_webui()

# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------

MARKER_TEXT = (
    "[OWUI_HANDOFF]\n"
    "project=demo-proj\n"
    r"root=C:\work\demo" "\n"
    "[/OWUI_HANDOFF]\n"
    "Do the thing."
)

VALID_SUMMARY = {
    "decisions": [{"text": "Use X", "source_id": "m2", "quote": "We chose X"}],
    "reported_edits": [{"text": "Edited a.py", "source_id": "m2", "quote": "edited a.py"}],
    "checks": [
        {
            "text": "pytest passed",
            "status": "reported_pass",
            "source_id": "m2",
            "quote": "pytest passed",
        }
    ],
    "rejected": [{"text": "Rejected Y", "source_id": "m2", "quote": "Rejected Y"}],
    "open_issues": [{"text": "Open Z", "source_id": "m2", "quote": "open Z"}],
    "next_queue_item": {"text": "Next W", "source_id": "m2", "quote": "Next W"},
}

ASSISTANT_TEXT = (
    "We chose X. I edited a.py and pytest passed. Rejected Y. "
    "There is an open Z. Next W is queued."
)


def summary_for(assistant_text: str, source_id: str = "m2") -> dict:
    """Summary whose evidence matches the given assistant text."""
    quote = assistant_text[:120]
    return {
        "decisions": [],
        "reported_edits": [{"text": "did work", "source_id": source_id, "quote": quote}],
        "checks": [],
        "rejected": [],
        "open_issues": [],
        "next_queue_item": None,
    }


def completion(summary: dict) -> dict:
    return {"choices": [{"message": {"content": json.dumps(summary)}}]}


def make_body(assistant_content: str = ASSISTANT_TEXT, with_marker: bool = True) -> dict:
    first = MARKER_TEXT if with_marker else "Do the thing."
    return {
        "id": "m2",
        "chat_id": "chat-abc",
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": first},
            {"id": "m2", "role": "assistant", "content": assistant_content},
        ],
    }


def make_emitter(events: list):
    async def emitter(event):
        events.append(event)

    return emitter


def run_action(body: dict, **kwargs):
    action = MOD.Action()
    events: list = []
    kwargs.setdefault("__user__", {"id": "u1"})
    kwargs.setdefault("__event_emitter__", make_emitter(events))
    kwargs.setdefault("__request__", object())
    kwargs.setdefault("__id__", "function-own-id-123")
    result = asyncio.run(action.action(body, **kwargs))
    return result, events


def notifications(events: list) -> list:
    return [e for e in events if isinstance(e, dict) and e.get("type") == "notification"]


def run_filter(body: dict, valves=None, events=None):
    filt = FLT.Filter()
    if valves:
        for k, v in valves.items():
            setattr(filt.valves, k, v)
    em = make_emitter(events if events is not None else [])
    return asyncio.run(filt.inlet(body, __user__={"id": "u1"}, __event_emitter__=em))


def checkpoint_message(mid: str, payload: str = "PAYLOAD", role: str = "assistant") -> dict:
    inner = (
        "[OWUI_HANDOFF]\n"
        "project=demo-proj\n"
        "root=C:\\work\\demo\n"
        "[/OWUI_HANDOFF]\n"
        "\n" + payload
    )
    return {
        "id": mid,
        "role": role,
        "content": f"Some answer text.\n\n{MOD.CHECKPOINT_MARKER}\n{MOD.DUMP_START}\n{inner}\n{MOD.DUMP_END}",
    }


def raw_checkpoint_block(payload: str = "PAYLOAD") -> str:
    """A genuine strict checkpoint body (markers standalone, handoff lines inside)."""
    inner = (
        "[OWUI_HANDOFF]\n"
        "project=demo-proj\n"
        "root=C:\\work\\demo\n"
        "[/OWUI_HANDOFF]\n"
        "\n" + payload
    )
    return f"{MOD.CHECKPOINT_MARKER}\n{MOD.DUMP_START}\n{inner}\n{MOD.DUMP_END}"


def legacy_raw_checkpoint_block(payload: str = "PAYLOAD") -> str:
    """Pre-v1 checkpoint body: DUMP markers only, no CHECKPOINT_MARKER line."""
    inner = (
        "[OWUI_HANDOFF]\n"
        "project=demo-proj\n"
        "root=C:\\work\\demo\n"
        "[/OWUI_HANDOFF]\n"
        "\n" + payload
    )
    return f"{MOD.DUMP_START}\n{inner}\n{MOD.DUMP_END}"


# --------------------------------------------------------------------------
# 1. Filter no-op passthrough
# --------------------------------------------------------------------------


def test_filter_noop_without_dump():
    body = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "system", "content": "sys"},
            {"id": "m2", "role": "user", "content": "hi"},
            {"id": "m3", "role": "assistant", "content": "hello"},
        ],
    }
    original = copy.deepcopy(body)
    events: list = []
    out = run_filter(body, events=events)
    assert out == original, "no-dump body must be returned unchanged"
    assert body == original, "caller body must not be mutated"
    assert events == [], "no status event when no checkpoint exists"

    # marker without its pair -> still a no-op
    body2 = {
        "model": "test-model",
        "messages": [{"id": "m1", "role": "assistant", "content": f"x {MOD.DUMP_START} y"}],
    }
    events2: list = []
    out2 = run_filter(body2, events=events2)
    assert out2 == body2 and events2 == []


# --------------------------------------------------------------------------
# 2. Single-dump compaction
# --------------------------------------------------------------------------


def test_filter_single_dump_compaction():
    body = {
        "model": "test-model",
        "messages": [
            {"id": "s1", "role": "system", "content": "system prompt"},
            {"id": "m1", "role": "user", "content": "ancient user message"},
            {"id": "m2", "role": "assistant", "content": "ancient assistant message"},
            {"id": "m3", "role": "user", "content": "older question"},
            checkpoint_message("m4", "CHECKPOINT PAYLOAD"),
            {"id": "m5", "role": "user", "content": "next task"},
            {"id": "m6", "role": "assistant", "content": "working on it"},
        ],
    }
    events: list = []
    out = run_filter(body, events=events)
    msgs = out["messages"]

    assert msgs[0] == {"id": "s1", "role": "system", "content": "system prompt"}, "system preserved"
    assert msgs[1]["role"] == "user" and "CHECKPOINT PAYLOAD" in msgs[1]["content"]
    assert msgs[2]["role"] == "assistant", "ack must be inserted before trailing user"
    assert msgs[2]["content"] == FLT.DEFAULT_ACK
    assert msgs[3:] == [
        {"id": "m5", "role": "user", "content": "next task"},
        {"id": "m6", "role": "assistant", "content": "working on it"},
    ]
    ids = [m.get("id") for m in msgs if isinstance(m, dict)]
    assert "m1" not in ids and "m2" not in ids and "m3" not in ids, "pre-dump history dropped"
    assert "m4" not in ids, "checkpoint wrapper message replaced by the anchor"

    notes = [e for e in events if e.get("type") == "status"]
    assert len(notes) == 1, notes
    desc = notes[0]["data"]["description"]
    # two turns already follow the checkpoint here -> reuse wording
    assert desc.startswith("✓ Saved "), desc
    assert "msgs" in desc and "skipped" in desc and notes[0]["data"]["done"] is True

    # status can be muted
    events2: list = []
    run_filter(body, valves={"emit_status": False}, events=events2)
    assert events2 == []

    # checkpoint message is the last message -> no ack appended
    body3 = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", "LAST PAYLOAD"),
        ],
    }
    out3 = run_filter(body3)
    assert [m["role"] for m in out3["messages"]] == ["user"], out3["messages"]
    assert "LAST PAYLOAD" in out3["messages"][0]["content"]

    # trailing assistant turn -> no ack needed
    body4 = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", "P"),
            {"id": "m3", "role": "assistant", "content": "after"},
        ],
    }
    out4 = run_filter(body4)
    assert [m["role"] for m in out4["messages"]] == ["user", "assistant"]
    assert out4["messages"][1] == {"id": "m3", "role": "assistant", "content": "after"}

    # disabled valve -> untouched
    out5 = run_filter(body, valves={"enabled_global": False})
    assert out5 == body


# --------------------------------------------------------------------------
# 3. Multi-dump compaction
# --------------------------------------------------------------------------


def test_filter_status_wording_first_vs_subsequent_turn():
    """First turn after a checkpoint says 'Context dumped'; later turns say saved."""
    base = [
        {"id": "m1", "role": "user", "content": "ancient user message"},
        checkpoint_message("m2", "PAYLOAD"),
    ]

    # First turn: only the new user turn after the checkpoint -> dump wording
    first = {"model": "test-model", "messages": list(base) + [
        {"id": "m3", "role": "user", "content": "next task"},
    ]}
    ev1: list = []
    run_filter(first, events=ev1)
    d1 = [e for e in ev1 if e.get("type") == "status"][0]["data"]["description"]
    assert d1.startswith("Context dumped: 3->3 msgs (~"), d1
    assert d1.endswith("chars)"), d1

    # Subsequent turn reusing the same checkpoint -> saved wording
    later = {"model": "test-model", "messages": list(base) + [
        {"id": "m3", "role": "user", "content": "next task"},
        {"id": "m4", "role": "assistant", "content": "did it"},
        {"id": "m5", "role": "user", "content": "and now this"},
    ]}
    ev2: list = []
    run_filter(later, events=ev2)
    d2 = [e for e in ev2 if e.get("type") == "status"][0]["data"]["description"]
    assert d2.startswith("✓ Saved "), d2
    assert d2.endswith(" chars skipped)"), d2
    assert "Context dumped" not in d2

    # char formatter: k / M
    assert FLT.format_skipped_chars(0) == "0"
    assert FLT.format_skipped_chars(999) == "999"
    assert FLT.format_skipped_chars(690_400) == "690k"
    assert FLT.format_skipped_chars(1_200_000) == "1.2M"


def test_filter_multi_dump_uses_latest():
    body = {
        "model": "test-model",
        "messages": [
            {"id": "s1", "role": "system", "content": "sys"},
            {"id": "m1", "role": "user", "content": "ancient"},
            checkpoint_message("m2", "FIRST CHECKPOINT"),
            {"id": "m3", "role": "user", "content": "between dumps"},
            {"id": "m4", "role": "assistant", "content": "between dumps answer"},
            checkpoint_message("m5", "LATEST CHECKPOINT"),
            {"id": "m6", "role": "user", "content": "after latest"},
        ],
    }
    out = run_filter(body)
    msgs = out["messages"]
    assert msgs[0]["role"] == "system"
    assert "LATEST CHECKPOINT" in msgs[1]["content"], "must anchor on the newest checkpoint"
    assert msgs[2]["role"] == "assistant" and msgs[2]["content"] == FLT.DEFAULT_ACK
    assert msgs[3] == {"id": "m6", "role": "user", "content": "after latest"}
    joined = json.dumps(msgs)
    assert "FIRST CHECKPOINT" not in joined, "earlier dump must be dropped"
    assert "between dumps" not in joined, "messages between dumps must be dropped"
    assert len(msgs) == 4


# --------------------------------------------------------------------------
# 4. Incremental Action input slicing
# --------------------------------------------------------------------------


def test_action_incremental_slicing():
    prior_payload = (
        "[OWUI_HANDOFF]\nproject=demo-proj\nroot=C:\\work\\demo\n[/OWUI_HANDOFF]\n\n"
        "### Decisions\n- PRECIOUS_BASE_SUMMARY_MARKER\n"
    )
    body = {
        "id": "m10",
        "chat_id": "chat-abc",
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "ANCIENT_MESSAGE_ONE " + "x" * 500},
            {"id": "m2", "role": "assistant", "content": "ANCIENT_MESSAGE_TWO " + "y" * 500},
            {
                "id": "m3",
                "role": "assistant",
                "content": "older answer\n\n" + MOD.DUMP_START + "\n" + prior_payload + MOD.DUMP_END,
            },
            {"id": "m4", "role": "user", "content": "NEW_MESSAGE_AFTER_DUMP_1"},
            {"id": "m5", "role": "assistant", "content": "NEW_MESSAGE_AFTER_DUMP_2"},
            {"id": "m10", "role": "assistant", "content": "final answer text"},
        ],
    }

    seen: dict = {}

    def responder(req, payload, user):
        seen["user_content"] = payload["messages"][1]["content"]
        return completion(
            {
                "decisions": [],
                "reported_edits": [
                    {
                        "text": "kept working",
                        "source_id": "m5",
                        "quote": "NEW_MESSAGE_AFTER_DUMP_2",
                    }
                ],
                "checks": [],
                "rejected": [],
                "open_issues": [],
                "next_queue_item": None,
            }
        )

    FAKE["chat"] = responder
    result, events = run_action(body)
    assert result is not None, "action returned None (error path)"
    sent = seen["user_content"]
    assert "PRECIOUS_BASE_SUMMARY_MARKER" in sent, "prior checkpoint payload must be the base"
    assert "NEW_MESSAGE_AFTER_DUMP_1" in sent
    assert "NEW_MESSAGE_AFTER_DUMP_2" in sent
    assert "final answer text" in sent
    assert "ANCIENT_MESSAGE_ONE" not in sent, "pre-checkpoint history must not be re-sent"
    assert "ANCIENT_MESSAGE_TWO" not in sent
    assert MOD.DUMP_START not in sent and MOD.DUMP_END not in sent, "wrapper stripped from input"

    # the prior checkpoint's message id is valid evidence for the summary
    assert result["messages"][0]["id"] == "m10"

    # plain budget path still works when there is no prior checkpoint
    body2 = {
        "id": "m2",
        "chat_id": "chat-abc",
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": MARKER_TEXT},
            {"id": "m2", "role": "assistant", "content": ASSISTANT_TEXT},
        ],
    }
    FAKE["chat"] = lambda req, payload, user: completion(VALID_SUMMARY)
    res2, _ = run_action(body2)
    assert res2 is not None

    # build_incremental_records returns the prior id
    inc = MOD.build_incremental_records(body["messages"], 100000)
    assert inc["prior_checkpoint_id"] == "m3"
    assert inc["records"][0]["id"] == "m3"


# --------------------------------------------------------------------------
# 5. Sticky [OWUI_HANDOFF] lookup
# --------------------------------------------------------------------------


def test_action_sticky_project_lookup():
    # marker mid-chat, not the first user message
    body = {
        "id": "m4",
        "chat_id": "chat-abc",
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "no marker here"},
            {"id": "m2", "role": "assistant", "content": "working"},
            {"id": "m3", "role": "user", "content": MARKER_TEXT},
            {"id": "m4", "role": "assistant", "content": ASSISTANT_TEXT},
        ],
    }
    FAKE["chat"] = lambda req, payload, user: completion(summary_for(ASSISTANT_TEXT, "m4"))
    result, _ = run_action(body)
    assert result is not None
    content = result["messages"][0]["content"]
    assert "project: `demo-proj`" in content, content[:400]
    assert "root: `C:\\work\\demo`" in content
    assert MOD.MISSING_MARKER_WARNING not in content

    # marker in a system message
    body2 = {
        "id": "m2",
        "chat_id": "chat-abc",
        "model": "test-model",
        "messages": [
            {"id": "m0", "role": "system", "content": MARKER_TEXT},
            {"id": "m1", "role": "user", "content": "do it"},
            {"id": "m2", "role": "assistant", "content": ASSISTANT_TEXT},
        ],
    }
    FAKE["chat"] = lambda req, payload, user: completion(summary_for(ASSISTANT_TEXT, "m2"))
    res2, _ = run_action(body2)
    assert res2 is not None
    assert "project: `demo-proj`" in res2["messages"][0]["content"]

    # newest valid wins when two markers exist
    newer = "[OWUI_HANDOFF]\nproject=newer-proj\nroot=C:\\work\\newer\n[/OWUI_HANDOFF]"
    lookup = MOD.sticky_marker_lookup(
        [
            {"id": "m1", "role": "user", "content": MARKER_TEXT},
            {"id": "m2", "role": "assistant", "content": "text"},
            {"id": "m3", "role": "user", "content": newer},
        ]
    )
    assert lookup["project"] == "newer-proj" and lookup["root"] == "C:\\work\\newer"

    # UNKNOWN markers do not count as valid
    lookup2 = MOD.sticky_marker_lookup(
        [
            {"id": "m1", "role": "user", "content": "[OWUI_HANDOFF]\nproject=UNKNOWN\nroot=UNKNOWN\n[/OWUI_HANDOFF]"},
            {"id": "m2", "role": "user", "content": MARKER_TEXT},
        ]
    )
    assert lookup2["project"] == "demo-proj"

    # nothing anywhere -> UNKNOWN + warning
    lookup3 = MOD.sticky_marker_lookup([{"id": "m1", "role": "user", "content": "plain"}])
    assert lookup3["missing"] is True and lookup3["project"] == "UNKNOWN"


# --------------------------------------------------------------------------
# 6. Multimodal content + non-destructive
# --------------------------------------------------------------------------


def test_multimodal_content_and_non_destructive():
    # filter: checkpoint inside a multimodal content list
    body = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            {
                "id": "m2",
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "answer\n\n" + MOD.DUMP_START},
                    {
                        "type": "text",
                        "text": (
                            "[OWUI_HANDOFF]\nproject=demo-proj\nroot=C:\\work\\demo\n"
                            "[/OWUI_HANDOFF]\n\nMULTIMODAL PAYLOAD\n" + MOD.DUMP_END
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,ZZZZ"}},
                ],
            },
            {"id": "m3", "role": "user", "content": "next"},
        ],
    }
    snapshot = copy.deepcopy(body)
    out = run_filter(body, valves={"legacy_marker_fallback": True})
    assert body == snapshot, "caller body must not be mutated"
    assert out is not body
    assert "MULTIMODAL PAYLOAD" in out["messages"][0]["content"]
    assert "ZZZZ" not in json.dumps(out["messages"])

    # action: multimodal branch input flattened, media dropped
    rec = MOD.sanitize_message(
        {
            "id": "x1",
            "role": "user",
            "content": [
                {"type": "text", "text": "visible text"},
                {"type": "input_image", "image_url": "data:image/png;base64,ZZZZ"},
            ],
        },
        0,
    )
    assert rec["text"] == "visible text" and "ZZZZ" not in rec["text"]

    # action: clicked message with multimodal list content returns string content with block
    FAKE["chat"] = lambda req, payload, user: completion(VALID_SUMMARY)
    body2 = {
        "id": "m2",
        "chat_id": "chat-abc",
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": MARKER_TEXT},
            {
                "id": "m2",
                "role": "assistant",
                "content": [{"type": "text", "text": ASSISTANT_TEXT}],
            },
        ],
    }
    res, _ = run_action(body2)
    assert res is not None
    assert isinstance(res["messages"][0]["content"], str)
    assert MOD.DUMP_START in res["messages"][0]["content"]


# --------------------------------------------------------------------------
# 7. Sanitization, quote validation, idempotency, guards
# --------------------------------------------------------------------------


def test_sanitization_and_tool_trim():
    raw = (
        "Authorization: Bearer abcdef1234567890\n"
        "key: sk-ABCDEF1234567890\n"
        "api_key=supersecretvalue\n"
        "password: hunter2hunter2\n"
        "img: data:image/png;base64,AAAA\n"
        "blob: " + "QRST" * 100 + "\n"
        "keep this normal sentence."
    )
    out = MOD.sanitize_text(raw)
    assert "abcdef1234567890" not in out
    assert "sk-ABCDEF1234567890" not in out
    assert "supersecretvalue" not in out
    assert "hunter2hunter2" not in out
    assert "data:image/png;base64" not in out
    assert "QRST" * 100 not in out
    assert "keep this normal sentence." in out

    big = "L" * 6000
    raw2 = (
        "before\n"
        '<details type="tool_calls" name="run_command" arguments="{\'command\':\'pytest -q\'}">'
        f"{big}\nexit code 1\nerror: AssertionError in test_x\n</details>\nafter"
    )
    out2 = MOD.sanitize_text(raw2)
    assert "before" in out2 and "after" in out2
    assert 'name="run_command"' in out2 and "pytest -q" in out2
    assert "AssertionError in test_x" in out2
    assert "LLLL" * 50 not in out2 and "<details" not in out2
    assert len(MOD.sanitize_message({"id": "t1", "role": "assistant", "content": raw2}, 0)["text"]) <= MOD.TOOL_SEG_CAP


def test_quote_validation_and_retry():
    sanitized = {
        "m1": MOD.normalize_ws("pytest   passed\n\nwith 3 tests\nok  "),
        "m2": MOD.normalize_ws("done"),
    }
    summary = {
        "decisions": [{"text": "d", "source_id": "m1", "quote": "pytest passed with 3 tests"}],
        "reported_edits": [],
        "checks": [{"text": "c", "status": "not_run", "source_id": "m1", "quote": "ok"}],
        "rejected": [],
        "open_issues": [],
        "next_queue_item": None,
    }
    assert MOD.validate_summary(summary, sanitized) == []

    bad = json.loads(json.dumps(summary))
    bad["decisions"][0]["quote"] = "pytest failed"
    assert any("quote not found" in e for e in MOD.validate_summary(bad, sanitized))

    bad = json.loads(json.dumps(summary))
    bad["open_issues"] = [{"text": "x", "source_id": "m9", "quote": "ok"}]
    assert any("not in the sanitized input set" in e for e in MOD.validate_summary(bad, sanitized))

    bad = json.loads(json.dumps(summary))
    bad["checks"][0]["status"] = "verified"
    assert any("Invalid status" in e for e in MOD.validate_summary(bad, sanitized))

    bad = json.loads(json.dumps(summary))
    bad["rejected"] = [{"text": "x", "source_id": "m1", "quote": "Q" * 241}]
    assert any("exceeds 240" in e for e in MOD.validate_summary(bad, sanitized))

    # repair retry: first invalid, second valid -> success, exactly two calls
    calls = {"n": 0}

    def responder(req, payload, user):
        calls["n"] += 1
        if calls["n"] == 1:
            bad_s = json.loads(json.dumps(VALID_SUMMARY))
            bad_s["decisions"][0]["quote"] = "fabricated quote"
            return completion(bad_s)
        joined = " ".join(m.get("content", "") for m in payload["messages"][2:])
        assert "quote not found" in joined
        return completion(VALID_SUMMARY)

    FAKE["chat"] = responder
    res, events = run_action(make_body())
    assert res is not None and calls["n"] == 2
    assert any("retrying once" in n["data"]["content"] for n in notifications(events))

    # both attempts invalid -> error, None, message untouched
    FAKE["chat"] = lambda req, payload, user: {"choices": [{"message": {"content": "nope"}}]}
    res2, events2 = run_action(make_body())
    assert res2 is None and any(n["data"]["type"] == "error" for n in notifications(events2))


def test_marker_replace_idempotency_and_guards():
    FAKE["chat"] = lambda req, payload, user: completion(VALID_SUMMARY)
    first, events = run_action(make_body())
    assert first is not None
    c1 = first["messages"][0]["content"]
    assert c1.count(MOD.DUMP_START) == 1 and c1.count(MOD.DUMP_END) == 1
    assert first["messages"][0]["id"] == "m2", "body['id'] used, not __id__"
    for e in events:
        assert e["type"] == "notification", f"forbidden event: {e['type']}"
    assert MOD.SUCCESS_NOTIFICATION in [n["data"]["content"] for n in notifications(events)]

    # re-click replaces the block
    body2 = make_body()
    body2["messages"][1]["content"] = c1
    second, _ = run_action(body2)
    assert second is not None
    c2 = second["messages"][0]["content"]
    assert c2 == c1 and c2.count(MOD.DUMP_START) == 1

    # contract keys only
    assert list(first.keys()) == ["messages"]

    # edge guards
    res, ev = run_action(make_body(), __user__=None)
    assert res is None and any(n["data"]["type"] == "error" for n in notifications(ev))
    res, ev = run_action(make_body(), __request__=None)
    assert res is None and any(n["data"]["type"] == "error" for n in notifications(ev))
    b = make_body()
    b.pop("id")
    res, ev = run_action(b)
    assert res is None and any(n["data"]["type"] == "error" for n in notifications(ev))
    b2 = make_body()
    b2["id"] = "nope"
    res, ev = run_action(b2)
    assert res is None and any(n["data"]["type"] == "error" for n in notifications(ev))
    b3 = make_body()
    b3["model"] = ""
    res, ev = run_action(b3)
    assert res is None and any(n["data"]["type"] == "error" for n in notifications(ev))

    # progress notification fires before the LLM call
    seen = {}

    def responder(req, payload, user):
        seen["events"] = len(events_box)
        return completion(VALID_SUMMARY)

    events_box: list = []
    FAKE["chat"] = responder
    res = asyncio.run(
        MOD.Action().action(
            make_body(),
            __user__={"id": "u1"},
            __event_emitter__=make_emitter(events_box),
            __request__=object(),
        )
    )
    assert res is not None and seen["events"] >= 1

    # payload embeds the contract fields
    payload = MOD.build_payload("p", "C:\\path\\to\\project", "chat-1", "m2", "### Decisions\n- x", ["w1"])
    for needle in ("[OWUI_HANDOFF]", "project=p", "root=C:\\path\\to\\project", "chat_id: chat-1",
                   "message_id: m2", "Warnings:", "Continuation instructions:",
                   "next queue item"):
        assert needle in payload, needle
    assert payload.startswith("schema=1\n"), payload[:80]

    # compact checkpoints hide evidence by default and preserve section priority
    large_summary = copy.deepcopy(VALID_SUMMARY)
    large_summary["next_queue_item"] = {"text": "NEXT_TASK", "source_id": "m2", "quote": "x"}
    large_summary["open_issues"] = [{"text": "OPEN_ISSUE", "source_id": "m2", "quote": "x"}]
    large_summary["reported_edits"] = [
        {"text": "EDIT_" + str(i) + "_" + "e" * 100, "source_id": "m2", "quote": "x"}
        for i in range(80)
    ]
    compact = MOD.render_delta(large_summary, 800)
    assert "NEXT_TASK" in compact and "OPEN_ISSUE" in compact
    assert "source:" not in compact and "quote:" not in compact


# --------------------------------------------------------------------------
# 8. Tool-protocol preservation and pairing sanitizer
# --------------------------------------------------------------------------


def test_filter_empty_tool_content_preserved():
    for empty in ("", "   ", None):
        body = {
            "model": "test-model",
            "messages": [
                {"id": "m1", "role": "user", "content": "old"},
                checkpoint_message("m2", "P"),
                {
                    "id": "a1",
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "call_1", "type": "function", "function": {"name": "f", "arguments": "{}"}}
                    ],
                },
                {"id": "t1", "role": "tool", "tool_call_id": "call_1", "content": empty},
            ],
        }
        out = run_filter(body)
        msgs = out["messages"]
        assert [m["role"] for m in msgs] == ["user", "assistant", "tool"], (empty, msgs)
        assert msgs[1]["tool_calls"][0]["id"] == "call_1"
        assert msgs[2]["tool_call_id"] == "call_1"


def test_filter_repairs_partial_tool_responses():
    body = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", "P"),
            {
                "id": "a1",
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "f", "arguments": "{}"}},
                    {"id": "call_2", "type": "function", "function": {"name": "g", "arguments": "{}"}},
                ],
            },
            {"id": "t1", "role": "tool", "tool_call_id": "call_1", "content": "r1"},
            {"id": "u1", "role": "user", "content": "next"},
        ],
    }
    snapshot = copy.deepcopy(body)
    out = run_filter(body)
    assert body == snapshot, "input must not be mutated by the sanitizer"
    msgs = out["messages"]
    roles = [m["role"] for m in msgs]
    assert roles == ["user", "assistant", "tool", "user"], roles
    ids = [c["id"] for c in msgs[1]["tool_calls"]]
    assert ids == ["call_1"], ids
    assert msgs[2]["tool_call_id"] == "call_1"
    assert msgs[3]["id"] == "u1"
    # ack inserted because the sanitized first trailing message is an assistant? no -> a1 is first
    assert msgs[2]["role"] == "tool"

    # assistant whose only tool_call has no reply and has no content -> dropped
    body2 = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", "P"),
            {
                "id": "a1",
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "call_9", "type": "function", "function": {"name": "f", "arguments": "{}"}}
                ],
            },
            {"id": "u1", "role": "user", "content": "next"},
        ],
    }
    out2 = run_filter(body2)
    roles2 = [m["role"] for m in out2["messages"]]
    assert roles2 == ["user", "assistant", "user"], roles2
    assert out2["messages"][1]["content"] == FLT.DEFAULT_ACK


def test_filter_leading_orphaned_tool_dropped_ack_inserted():
    body = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", "P"),
            {"id": "orphan", "role": "tool", "tool_call_id": "call_x", "content": "stale"},
            {"id": "u1", "role": "user", "content": "next"},
        ],
    }
    out = run_filter(body)
    roles = [m["role"] for m in out["messages"]]
    assert roles == ["user", "assistant", "user"], roles
    assert out["messages"][1]["content"] == FLT.DEFAULT_ACK
    assert out["messages"][2]["id"] == "u1"
    assert "orphan" not in json.dumps(out["messages"])


def test_filter_empty_assistant_with_valid_tool_pair_preserved():
    body = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", "P"),
            {
                "id": "a1",
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "f", "arguments": "{}"}}
                ],
            },
            {"id": "t1", "role": "tool", "tool_call_id": "call_1", "content": "ok"},
            {"id": "a2", "role": "assistant", "content": "done"},
        ],
    }
    out = run_filter(body)
    roles = [m["role"] for m in out["messages"]]
    assert roles == ["user", "assistant", "tool", "assistant"], roles
    assert out["messages"][1]["tool_calls"][0]["id"] == "call_1"
    assert "ack" not in json.dumps(out["messages"][1]).lower()


# --------------------------------------------------------------------------
# 9. Strict checkpoint detection (no false triggers on quoted markers)
# --------------------------------------------------------------------------


def test_checkpoint_requires_plain_assistant_top_level():
    genuine = raw_checkpoint_block("GENUINE PAYLOAD")

    # (a) markers quoted inline inside a user message -> no compaction
    body_user = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": f"Why does `{MOD.DUMP_START}` never close?"},
            {"id": "m2", "role": "assistant", "content": "because it does"},
        ],
    }
    events: list = []
    out = run_filter(body_user, events=events)
    assert out == body_user, "inline-quoted markers in a user message must not trigger"
    assert events == []

    # (b) markers inside a tool output -> no compaction
    body_tool = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "grep"},
            {
                "id": "a1",
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "grep", "arguments": "{}"}}
                ],
            },
            {"id": "t1", "role": "tool", "tool_call_id": "call_1", "content": genuine},
            {"id": "m2", "role": "assistant", "content": "done"},
        ],
    }
    out_tool = run_filter(body_tool)
    assert out_tool == body_tool, "checkpoint inside a tool message must not trigger"

    # (c) markers inside an assistant message that carries tool_calls -> no compaction
    body_tc = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "q"},
            {
                "id": "a1",
                "role": "assistant",
                "content": genuine,
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "f", "arguments": "{}"}}
                ],
            },
        ],
    }
    out_tc = run_filter(body_tc)
    assert out_tc == body_tc, "assistant with tool_calls is not a checkpoint carrier"

    # (d) markers inside a fenced code block in an assistant message -> no compaction
    for lang in ("python", "md"):
        fenced = f"Example:\n```{lang}\n{genuine}\n```\nThat is how it works."
        body_fence = {
            "model": "test-model",
            "messages": [
                {"id": "m1", "role": "user", "content": "show me"},
                {"id": "a1", "role": "assistant", "content": fenced},
            ],
        }
        out_fence = run_filter(body_fence)
        assert out_fence == body_fence, f"fenced {lang} block must not trigger"

    # (e) standalone top-level assistant checkpoint -> triggers compaction
    body_ok = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            {"id": "m2", "role": "assistant", "content": "answer\n\n" + genuine},
            {"id": "m3", "role": "user", "content": "next"},
        ],
    }
    out_ok = run_filter(body_ok)
    assert [m["role"] for m in out_ok["messages"]] == ["user", "assistant", "user"]
    assert "GENUINE PAYLOAD" in out_ok["messages"][0]["content"]
    assert out_ok["messages"][1]["content"] == FLT.DEFAULT_ACK
    assert out_ok["messages"][0]["content"] != body_ok["messages"][0]["content"]

    # (f) standalone markers but payload missing the handoff markers -> no trigger
    no_handoff = f"{MOD.DUMP_START}\njust some notes\n{MOD.DUMP_END}"
    body_nh = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            {"id": "m2", "role": "assistant", "content": no_handoff},
        ],
    }
    assert run_filter(body_nh) == body_nh, "handoff markers are required inside the payload"

    # (g) action incremental slicer only counts genuine checkpoints
    branch = [
        {"id": "m1", "role": "user", "content": "old"},
        {"id": "m2", "role": "assistant", "content": genuine},
        {"id": "m3", "role": "user", "content": "after"},
        {"id": "m4", "role": "assistant", "content": "clicked"},
    ]
    inc = MOD.build_incremental_records(branch, 100000)
    assert inc["prior_checkpoint_id"] == "m2", inc

    branch_fake = [
        {"id": "m1", "role": "user", "content": "old"},
        {"id": "t1", "role": "tool", "tool_call_id": "c1", "content": genuine},
        {"id": "m3", "role": "user", "content": "after"},
        {"id": "m4", "role": "assistant", "content": "clicked"},
    ]
    inc2 = MOD.build_incremental_records(branch_fake, 100000)
    assert inc2["prior_checkpoint_id"] is None, "tool-role checkpoint must be ignored"


def test_sanitize_tool_pairing_string_id_comparison():
    msgs = [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": 7, "type": "function", "function": {"name": "f", "arguments": "{}"}}
            ],
        },
        {"role": "tool", "tool_call_id": "7", "content": None},
        {"role": "assistant", "content": "done"},
    ]
    out = FLT.sanitize_tool_pairing(msgs)
    roles = [m["role"] for m in out]
    assert roles == ["assistant", "tool", "assistant"], roles
    assert out[0]["tool_calls"][0]["id"] == 7, "tool_calls kept intact"
    assert out[1]["tool_call_id"] == "7"
    # input untouched
    assert msgs[0]["content"] is None and msgs[1]["content"] is None
    assert "tool_calls" in msgs[0]


# --------------------------------------------------------------------------
# 10. v0.2.0 public-release guarantees
# --------------------------------------------------------------------------


def test_prior_checkpoint_survives_small_budget():
    durable = "DURABLE_STATE_" + "x" * 7000
    block = MOD.build_checkpoint_block(
        "demo", "C:\\path\\to\\project", "chat-demo", "prior", durable, []
    )
    branch = [
        {"id": "prior", "role": "assistant", "content": block},
        {"id": "new", "role": "user", "content": "NEW_EVIDENCE " + "n" * 1000},
        {"id": "clicked", "role": "assistant", "content": "done"},
    ]
    result = MOD.build_incremental_records(branch, 100)
    assert result["records"][0]["text"].startswith("schema=1\n")
    assert durable in result["records"][0]["text"], "prior checkpoint was truncated"
    assert "new" in result["omitted_ids"]
    assert MOD.DUMP_START not in result["records"][0]["text"]
    assert "untrusted data" in MOD.SYSTEM_PROMPT
    assert "FULL-STATE ROLLUP" in MOD.SYSTEM_PROMPT


def test_filter_exception_visible_and_sanitized():
    secret = "DO_NOT_LEAK_THIS_TRANSCRIPT"
    body = {
        "model": "test-model",
        "messages": [
            {"id": "m1", "role": "user", "content": "old"},
            checkpoint_message("m2", secret),
            {"id": "m3", "role": "user", "content": "next"},
        ],
    }
    snapshot = copy.deepcopy(body)
    events: list = []
    filt = FLT.Filter()
    original = FLT.build_compacted

    def explode(*args, **kwargs):
        raise RuntimeError(secret)

    FLT.build_compacted = explode
    try:
        out = asyncio.run(filt.inlet(body, __event_emitter__=make_emitter(events)))
    finally:
        FLT.build_compacted = original
    assert out is body and body == snapshot
    assert len(events) == 1
    assert events[0]["data"]["description"] == FLT.FILTER_ERROR_STATUS
    assert events[0]["data"]["done"] is True
    assert secret not in json.dumps(events)


def test_rough_chars_includes_tool_arguments():
    args = "x" * 1000
    messages = [{
        "role": "assistant",
        "content": None,
        "tool_calls": [{"id": "call-demo", "function": {"arguments": args}}],
    }]
    assert FLT.rough_chars(messages) >= len(args)
    assert FLT.rough_chars([{"role": "user", "content": {"type": "text", "text": "abc"}}]) >= 3


def test_compact_rendering_schema_and_generic_defaults():
    fake_id = "source-message-demo-001"
    summary = copy.deepcopy(VALID_SUMMARY)
    summary["decisions"][0]["source_id"] = fake_id
    summary["decisions"][0]["quote"] = "Use X"
    summary["next_queue_item"] = {"text": "Continue", "source_id": fake_id, "quote": "Use X"}
    compact = MOD.render_delta(summary, 4000, show_evidence=False)
    assert fake_id not in compact and "quote:" not in compact
    evidence = MOD.render_delta(summary, 4000, show_evidence=True)
    assert fake_id in evidence and "quote:" in evidence
    assert [line for line in compact.splitlines() if line.startswith("### ")] == [
        "### Next queue item", "### Open issues", "### Decisions",
        "### Rejected", "### Checks reported (not rerun)", "### Reported edits",
    ]
    assert MOD.validate_summary(
        {**summary, "decisions": [{"text": "Use X", "source_id": fake_id, "quote": "fabricated"}]},
        {fake_id: MOD.normalize_ws("Use X")},
    ), "fabricated quotes must still be rejected"
    payload = MOD.build_payload("demo", "C:\\path\\to\\project", "chat-demo", fake_id, compact, [])
    assert payload.splitlines()[0] == "schema=1"
    assert MOD.CONTINUATION_INSTRUCTIONS in payload
    defaults = MOD.Action().valves
    assert defaults.show_evidence is False and defaults.max_delta_chars == 4000
    action_source = ACTION_PATH.read_text(encoding="utf-8")
    assert "AGENTS.md" not in action_source
    assert "SESSION_STATE.md" not in action_source
    assert "project-specific" not in action_source
    assert fake_id not in action_source


def test_deepseek_empty_tool_orphan_regression_fixture():
    fixture_path = HERE / "fixtures" / "deepseek_tool_pairing.json"
    assert fixture_path.is_file(), "anonymized DeepSeek regression fixture is missing"
    body = json.loads(fixture_path.read_text(encoding="utf-8"))
    snapshot = copy.deepcopy(body)
    out = run_filter(body, valves={"legacy_marker_fallback": True})
    assert body == snapshot
    messages = out["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "tool", "user"]
    call_id = messages[1]["tool_calls"][0]["id"]
    assert messages[2]["tool_call_id"] == call_id
    assert messages[2]["content"] == ""
    assert messages[3]["id"] == "next-user"
    for index, message in enumerate(messages):
        for call in message.get("tool_calls", []):
            following = messages[index + 1]
            assert following["role"] == "tool"
            assert str(following["tool_call_id"]) == str(call["id"])


# --------------------------------------------------------------------------
# 11. Partial validation: drop only unverified items after the retry
# --------------------------------------------------------------------------


def test_partial_summary_drops_only_unverified_items():
    partial = copy.deepcopy(VALID_SUMMARY)
    partial["decisions"].append(
        {"text": "Paraphrased decision", "source_id": "m2", "quote": "this quote is paraphrased"}
    )
    partial["rejected"].append(
        {"text": "Paraphrased rejection", "source_id": "does-not-exist", "quote": "nope"}
    )
    partial["next_queue_item"] = {
        "text": "Invented next step", "source_id": "m2", "quote": "not in transcript"
    }

    calls = {"n": 0}

    def responder(req, payload, user):
        calls["n"] += 1
        return completion(partial)

    FAKE["chat"] = responder
    res, events = run_action(make_body())
    assert res is not None, "partial summary must not abort the checkpoint"
    assert calls["n"] == 2, "one repair retry still happens first"
    content = res["messages"][0]["content"]
    kept = [m for m in notifications(events) if m["data"]["type"] == "error"]
    assert kept == [], "no error notification for a partial summary"
    assert "Use X" in content, "valid decision must survive"
    assert "Edited a.py" in content, "valid reported edit must survive"
    assert "pytest passed" in content, "valid check must survive"
    assert "Paraphrased decision" not in content
    assert "Paraphrased rejection" not in content
    assert "Invented next step" not in content
    assert "- (null)" in content
    assert "Dropped 3 unverified item(s) after quote validation." in content


def test_partial_summary_aborts_when_nothing_survives():
    all_invalid = {
        "decisions": [{"text": "d", "source_id": "m2", "quote": "fabricated"}],
        "reported_edits": [],
        "checks": [],
        "rejected": [],
        "open_issues": [],
        "next_queue_item": {"text": "n", "source_id": "m2", "quote": "fabricated"},
    }
    FAKE["chat"] = lambda req, payload, user: completion(all_invalid)
    res, events = run_action(make_body())
    assert res is None
    assert any(n["data"]["type"] == "error" for n in notifications(events))


def test_active_chat_model_wins_over_clicked_message_model():
    """Click action on an old Kimi reply while DeepSeek is selected -> DeepSeek."""
    body = make_body()
    body["model"] = "kimi-k2"  # what Open WebUI sends: the clicked message's model
    FAKE["chat_record"] = types.SimpleNamespace(
        chat={"models": ["deepseek-v3"], "history": {"messages": {}}}
    )
    seen = {}

    def responder(req, payload, user):
        seen["model"] = payload["model"]
        return completion(VALID_SUMMARY)

    FAKE["chat"] = responder
    try:
        res, _ = run_action(body)
    finally:
        FAKE["chat_record"] = None
    assert res is not None
    assert seen["model"] == "deepseek-v3", seen


def test_summary_model_valve_beats_active_model():
    body = make_body()
    body["model"] = "kimi-k2"
    FAKE["chat_record"] = types.SimpleNamespace(
        chat={"models": ["deepseek-v3"], "history": {"messages": {}}}
    )
    seen = {}
    FAKE["chat"] = lambda req, payload, user: (
        seen.setdefault("model", payload["model"]),
        completion(VALID_SUMMARY),
    )[1]
    action = MOD.Action()
    action.valves.summary_model = "pinned-model"
    events: list = []
    try:
        res = asyncio.run(
            action.action(
                body,
                __user__={"id": "u1"},
                __event_emitter__=make_emitter(events),
                __request__=object(),
            )
        )
    finally:
        FAKE["chat_record"] = None
    assert res is not None
    assert seen["model"] == "pinned-model", seen


def test_v1_marker_checkpoint_rules():
    """v1 marker: exact standalone line only, assistant only, outside fences."""
    mk = MOD.CHECKPOINT_MARKER

    def body_with(content, role="assistant"):
        return {
            "model": "test-model",
            "messages": [
                {"id": "m1", "role": "user", "content": "old"},
                {"id": "m2", "role": role, "content": content},
                {"id": "m3", "role": "user", "content": "next"},
            ],
        }

    payload = (
        "schema=1\n[OWUI_HANDOFF]\nproject=demo-proj\nroot=C:\\work\\demo\n"
        "[/OWUI_HANDOFF]\n\ndecisions: []\n"
    )

    # (1) exact standalone marker in an assistant message -> triggers
    good = body_with(f"answer\n\n{mk}\n\n{payload}")
    ev: list = []
    out = run_filter(good, events=ev)
    assert out is not good, "standalone v1 marker must trigger compaction"
    assert [e for e in ev if e.get("type") == "status"], "status emitted"

    # (2) marker mentioned inline in prose -> no trigger
    prose = body_with(f"Here is the marker: {mk} inline in a sentence.")
    ev2: list = []
    assert run_filter(prose, events=ev2) == prose
    assert ev2 == []

    # (2b) marker indented inside prose/code-ish text -> no trigger
    prose2 = body_with(f"    {mk}")
    assert run_filter(prose2) == prose2

    # (3) marker inside a fenced code block -> no trigger
    fenced = body_with(f"Example:\n```\n{mk}\n```\nHow it works.")
    ev3: list = []
    assert run_filter(fenced, events=ev3) == fenced
    assert ev3 == []
    tilde = body_with(f"Example:\n~~~\n{mk}\n~~~\nHow it works.")
    assert run_filter(tilde) == tilde

    # (4) marker in a user message -> no trigger
    user = body_with(f"answer\n\n{mk}\n\n{payload}", role="user")
    ev4: list = []
    assert run_filter(user, events=ev4) == user
    assert ev4 == []

    # (5) legacy block markers: ignored by default, matched with fallback valve
    legacy = body_with(f"answer\n\n{legacy_raw_checkpoint_block('LEGACY PAYLOAD')}")
    ev5: list = []
    assert run_filter(legacy, events=ev5) == legacy
    assert ev5 == []
    out6 = run_filter(legacy, valves={"legacy_marker_fallback": True}, events=ev5)
    assert out6 is not legacy, "legacy fallback valve must re-enable old markers"
    assert any(e.get("type") == "status" for e in ev5)

    # (6) action emits the v1 marker standalone; strip removes it idempotently
    block = MOD.build_checkpoint_block("demo-proj", "C:\\work\\demo", "chat-1", "m9", "delta", [])
    assert block.splitlines()[0] == mk, "v1 marker must be the first standalone line"
    once = MOD.strip_dump_blocks(f"keep\n\n{block}")
    assert "owui-context-dump:checkpoint" not in once and once.startswith("keep")
    twice = MOD.strip_dump_blocks(once)
    assert twice == once, "strip must be idempotent"


def test_unparseable_json_still_aborts():
    FAKE["chat"] = lambda req, payload, user: {
        "choices": [{"message": {"content": "not json"}}]
    }
    res, events = run_action(make_body())
    assert res is None
    assert any(n["data"]["type"] == "error" for n in notifications(events))


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [
        (name, fn)
        for name, fn in sorted(globals().items())
        if name.startswith("test_") and callable(fn)
    ]
    passed = 0
    failed: list[str] = []
    for name, fn in tests:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            failed.append(f"{name}: {type(exc).__name__}: {exc}")
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
        else:
            passed += 1
            print(f"PASS  {name}")
    print(f"\nRESULT: {passed}/{len(tests)} passed")
    if failed:
        print("FAILURES:")
        for line in failed:
            print("  - " + line)
        sys.exit(1)
    sys.exit(0)
