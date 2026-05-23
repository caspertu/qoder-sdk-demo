import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from code_agent import ProjectTools, run_agent_turn


class FakeFunction:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = json.dumps(arguments)


class FakeToolCall:
    def __init__(self, call_id, name, arguments):
        self.id = call_id
        self.type = "function"
        self.function = FakeFunction(name, arguments)


class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls


class FakeChoice:
    def __init__(self, message):
        self.message = message


class FakeResponse:
    def __init__(self, message):
        self.choices = [FakeChoice(message)]


class FakeCompletions:
    def __init__(self, messages):
        self.messages = list(messages)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(self.messages.pop(0))


class FakeChat:
    def __init__(self, messages):
        self.completions = FakeCompletions(messages)


class FakeClient:
    def __init__(self, messages):
        self.chat = FakeChat(messages)


def test_read_file_rejects_paths_outside_project_root(tmp_path):
    project = tmp_path / "project"
    outside = tmp_path / "outside.txt"
    project.mkdir()
    outside.write_text("secret", encoding="utf-8")

    tools = ProjectTools(project)

    result = tools.read_file("../outside.txt")

    assert result["ok"] is False
    assert "outside project root" in result["error"]


def test_search_code_reports_matching_line_numbers(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("first\nneedle here\nlast\n", encoding="utf-8")
    tools = ProjectTools(tmp_path)

    result = tools.search_code("needle")

    assert result == {
        "ok": True,
        "matches": [{"path": "app.py", "line": 2, "text": "needle here"}],
    }


def test_apply_patch_replaces_unique_text(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("alpha\nbeta\n", encoding="utf-8")
    tools = ProjectTools(tmp_path)
    tools.propose_patch("app.py", "beta\n", "gamma\n", confirm=lambda _preview: True)

    result = tools.apply_patch("app.py", "beta\n", "gamma\n")

    assert result["ok"] is True
    assert source.read_text(encoding="utf-8") == "alpha\ngamma\n"


def test_apply_patch_rejects_ambiguous_text(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("beta\nbeta\n", encoding="utf-8")
    tools = ProjectTools(tmp_path)
    tools.propose_patch("app.py", "beta\n", "gamma\n", confirm=lambda _preview: True)

    result = tools.apply_patch("app.py", "beta\n", "gamma\n")

    assert result["ok"] is False
    assert "appears 2 times" in result["error"]
    assert source.read_text(encoding="utf-8") == "beta\nbeta\n"


def test_apply_patch_requires_confirmed_proposal(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("alpha\nbeta\n", encoding="utf-8")
    tools = ProjectTools(tmp_path)

    rejected = tools.propose_patch(
        "app.py",
        "beta\n",
        "gamma\n",
        confirm=lambda _preview: False,
    )
    result = tools.apply_patch("app.py", "beta\n", "gamma\n")

    assert rejected["ok"] is False
    assert "rejected by user" in rejected["error"]
    assert result["ok"] is False
    assert "confirmed proposal" in result["error"]
    assert source.read_text(encoding="utf-8") == "alpha\nbeta\n"


def test_propose_patch_rejects_empty_old_text(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("alpha\n", encoding="utf-8")
    tools = ProjectTools(tmp_path)

    result = tools.propose_patch(
        "app.py",
        "",
        "gamma\n",
        confirm=lambda _preview: True,
    )

    assert result["ok"] is False
    assert "old_text must not be empty" in result["error"]
    assert source.read_text(encoding="utf-8") == "alpha\n"


def test_run_agent_turn_executes_tool_call_and_returns_final_text(tmp_path):
    source = tmp_path / "app.py"
    source.write_text("print('hello')\n", encoding="utf-8")
    tools = ProjectTools(tmp_path)
    client = FakeClient(
        [
            FakeMessage(
                tool_calls=[
                    FakeToolCall("call_1", "read_file", {"path": "app.py"}),
                ],
            ),
            FakeMessage(content="Read app.py successfully."),
        ]
    )

    messages = []
    reply = asyncio.run(
        run_agent_turn(
            client,
            messages,
            tools,
            "read app.py",
            model="fake-model",
        )
    )

    assert reply == "Read app.py successfully."
    assert client.chat.completions.calls[0]["tools"]
    assert messages[-1] == {"role": "assistant", "content": "Read app.py successfully."}
    tool_message = next(message for message in messages if message["role"] == "tool")
    assert tool_message["tool_call_id"] == "call_1"
    assert "print('hello')" in tool_message["content"]


def test_run_agent_turn_stops_after_max_tool_rounds(tmp_path):
    tools = ProjectTools(tmp_path)
    client = FakeClient(
        [
            FakeMessage(tool_calls=[FakeToolCall("call_1", "list_files", {})]),
            FakeMessage(tool_calls=[FakeToolCall("call_2", "list_files", {})]),
        ]
    )

    with pytest.raises(RuntimeError, match="maximum tool rounds"):
        asyncio.run(
            run_agent_turn(
                client,
                [],
                tools,
                "keep using tools",
                model="fake-model",
                max_tool_rounds=1,
            )
        )
