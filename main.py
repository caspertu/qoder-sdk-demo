import asyncio
import os
from typing import Any, Protocol

from openai import AsyncOpenAI
from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory
from prompt_toolkit.patch_stdout import patch_stdout
from rich.console import Console

EXIT_COMMANDS = {"exit", "quit"}
DEFAULT_HISTORY_FILE = ".deepseek-chat-history"
HISTORY_FILE_ENV = "DEEPSEEK_CHAT_HISTORY"
PROMPT = HTML("<ansicyan><b>You:</b></ansicyan> ")


class PromptSessionLike(Protocol):
    async def prompt_async(self, *args: Any, **kwargs: Any) -> str:
        pass


def create_prompt_session() -> PromptSession[str]:
    history_file = os.environ.get(HISTORY_FILE_ENV, DEFAULT_HISTORY_FILE)
    return PromptSession(history=FileHistory(history_file))


def chunk_content(chunk: Any) -> str:
    if not getattr(chunk, "choices", None):
        return ""

    delta = getattr(chunk.choices[0], "delta", None)
    return getattr(delta, "content", None) or ""


async def run_chat_shell(
    client: AsyncOpenAI,
    model: str = "deepseek-chat",
    session: PromptSessionLike | None = None,
    console: Console | None = None,
) -> None:
    session = session or create_prompt_session()
    console = console or Console()

    console.print(
        "DeepSeek Chat Shell. Type 'exit' or 'quit' to leave.",
        style="bold cyan",
    )
    messages: list[dict[str, str]] = []

    while True:
        try:
            with patch_stdout():
                prompt = (await session.prompt_async(PROMPT)).strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\nBye.", style="dim")
            return

        if not prompt or prompt.lower() in EXIT_COMMANDS:
            console.print("Bye.", style="dim")
            return

        messages.append({"role": "user", "content": prompt})
        started_reply = False

        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=list(messages),
                stream=True,
            )

            console.print("Assistant: ", style="bold green", end="")
            started_reply = True
            reply = ""
            async for chunk in stream:
                content = chunk_content(chunk)
                if content:
                    console.print(content, end="", markup=False, highlight=False)
                    reply += content
            console.print()

            messages.append({"role": "assistant", "content": reply})
        except Exception as e:
            messages.pop()
            if started_reply:
                console.print()
            console.print("Error: ", style="bold red", end="")
            console.print(str(e), style="red", markup=False)


async def main() -> None:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise SystemExit("DEEPSEEK_API_KEY environment variable is not set")

    client = AsyncOpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com",
    )

    await run_chat_shell(client)


if __name__ == "__main__":
    asyncio.run(main())
