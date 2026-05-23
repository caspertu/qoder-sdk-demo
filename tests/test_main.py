import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import run_chat_shell


class FakeConsole:
    def __init__(self):
        self.output = []

    def print(self, *objects, sep=" ", end="\n", **kwargs):
        self.output.append(sep.join(str(obj) for obj in objects) + end)

    @property
    def text(self):
        return "".join(self.output)


class FakeSession:
    def __init__(self, prompts):
        self.prompts = list(prompts)

    async def prompt_async(self, *args, **kwargs):
        if not self.prompts:
            raise EOFError

        prompt = self.prompts.pop(0)
        if isinstance(prompt, BaseException):
            raise prompt
        return prompt


class FakeDelta:
    def __init__(self, content):
        self.content = content


class FakeChoice:
    def __init__(self, content):
        self.delta = FakeDelta(content)


class FakeChunk:
    def __init__(self, content):
        self.choices = [FakeChoice(content)]


class FakeStream:
    def __init__(self, parts):
        self.parts = list(parts)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.parts:
            raise StopAsyncIteration
        return FakeChunk(self.parts.pop(0))


class FakeCompletions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return FakeStream(outcome)


class FakeChat:
    def __init__(self, outcomes):
        self.completions = FakeCompletions(outcomes)


class FakeClient:
    def __init__(self, outcomes):
        self.chat = FakeChat(outcomes)


def test_run_chat_shell_streams_reply_and_keeps_history():
    client = FakeClient([["Hi"], ["Second", " reply"]])
    session = FakeSession(["hello", "next", "quit"])
    console = FakeConsole()

    asyncio.run(run_chat_shell(client, session=session, console=console))

    assert len(client.chat.completions.calls) == 2
    assert client.chat.completions.calls[0]["messages"] == [
        {"role": "user", "content": "hello"},
    ]
    assert client.chat.completions.calls[1]["messages"] == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "Hi"},
        {"role": "user", "content": "next"},
    ]
    assert "DeepSeek Chat Shell" in console.text
    assert "Assistant: Hi" in console.text
    assert "Assistant: Second reply" in console.text


def test_run_chat_shell_rolls_back_failed_prompt_and_continues():
    client = FakeClient([RuntimeError("boom"), ["ok"]])
    session = FakeSession(["bad", "good", "exit"])
    console = FakeConsole()

    asyncio.run(run_chat_shell(client, session=session, console=console))

    assert len(client.chat.completions.calls) == 2
    assert client.chat.completions.calls[1]["messages"] == [
        {"role": "user", "content": "good"},
    ]
    assert "Error: boom" in console.text
    assert "Assistant: ok" in console.text


def test_run_chat_shell_handles_interrupted_prompt():
    client = FakeClient([])
    session = FakeSession([KeyboardInterrupt()])
    console = FakeConsole()

    asyncio.run(run_chat_shell(client, session=session, console=console))

    assert client.chat.completions.calls == []
    assert "Bye." in console.text
