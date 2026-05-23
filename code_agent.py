import asyncio
import difflib
import json
import os
from pathlib import Path
from typing import Any, Callable

from openai import AsyncOpenAI
from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory
from prompt_toolkit.patch_stdout import patch_stdout
from rich.console import Console

DEFAULT_MODEL = "deepseek-chat"
DEFAULT_HISTORY_FILE = ".code-agent-history"
HISTORY_FILE_ENV = "CODE_AGENT_HISTORY"
EXIT_COMMANDS = {"exit", "quit"}
PROMPT = HTML("<ansicyan><b>Code agent:</b></ansicyan> ")
MAX_FILE_BYTES = 200_000
MAX_SEARCH_MATCHES = 100

IGNORED_DIRS = {
    ".git",
    ".idea",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    ".vscode",
    ".worktrees",
    "__pycache__",
    "env",
    "venv",
    "worktrees",
}
IGNORED_FILES = {
    ".DS_Store",
    ".code-agent-history",
    ".deepseek-chat-history",
}

SYSTEM_PROMPT = """You are a minimal local code agent.
Before changing code, briefly state a short plan in normal text.
Use tools to inspect the project before proposing edits.
Use propose_patch before apply_patch.
Only call apply_patch after propose_patch returns ok=true and approved=true.
Prefer small exact replacements over broad rewrites."""

ConfirmPatch = Callable[[str], bool]


class ToolError(Exception):
    pass


class ProjectTools:
    def __init__(self, root: Path | str):
        self.root = Path(root).resolve()
        self._approved_patches: set[tuple[str, str, str]] = set()

    def list_files(self) -> dict[str, Any]:
        files: list[str] = []

        for current, dirs, names in os.walk(self.root):
            dirs[:] = [name for name in dirs if name not in IGNORED_DIRS]
            current_path = Path(current)

            for name in names:
                if name in IGNORED_FILES:
                    continue

                path = current_path / name
                if not self._is_text_file(path):
                    continue

                files.append(self._relative_path(path))

        return {"ok": True, "files": sorted(files)}

    def read_file(self, path: str) -> dict[str, Any]:
        try:
            resolved = self._resolve_path(path)
            text = self._read_text(resolved)
            return {
                "ok": True,
                "path": self._relative_path(resolved),
                "content": text,
            }
        except ToolError as error:
            return {"ok": False, "error": str(error)}

    def search_code(self, query: str) -> dict[str, Any]:
        if not query:
            return {"ok": False, "error": "query must not be empty"}

        matches: list[dict[str, Any]] = []
        for file_path in self.list_files()["files"]:
            try:
                resolved = self._resolve_path(file_path)
                text = self._read_text(resolved)
            except ToolError:
                continue

            for line_number, line in enumerate(text.splitlines(), start=1):
                if query in line:
                    matches.append(
                        {
                            "path": file_path,
                            "line": line_number,
                            "text": line,
                        }
                    )
                    if len(matches) >= MAX_SEARCH_MATCHES:
                        return {"ok": True, "matches": matches}

        return {"ok": True, "matches": matches}

    def propose_patch(
        self,
        path: str,
        old_text: str,
        new_text: str,
        confirm: ConfirmPatch | None = None,
    ) -> dict[str, Any]:
        try:
            if not old_text:
                raise ToolError("old_text must not be empty")

            resolved = self._resolve_path(path)
            current = self._read_text(resolved)
            if old_text not in current:
                raise ToolError("old_text was not found in the target file")

            preview = self._build_preview(resolved, old_text, new_text)
            approved = confirm(preview) if confirm else False
            if not approved:
                return {
                    "ok": False,
                    "approved": False,
                    "preview": preview,
                    "error": "patch rejected by user",
                }

            self._approved_patches.add((str(resolved), old_text, new_text))
            return {
                "ok": True,
                "approved": True,
                "path": self._relative_path(resolved),
                "preview": preview,
            }
        except ToolError as error:
            return {"ok": False, "error": str(error)}

    def apply_patch(self, path: str, old_text: str, new_text: str) -> dict[str, Any]:
        try:
            resolved = self._resolve_path(path)
            key = (str(resolved), old_text, new_text)
            if key not in self._approved_patches:
                raise ToolError("apply_patch requires a confirmed proposal")

            current = self._read_text(resolved)
            occurrences = current.count(old_text)
            if occurrences != 1:
                raise ToolError(f"old_text appears {occurrences} times; expected 1")

            resolved.write_text(current.replace(old_text, new_text, 1), encoding="utf-8")
            self._approved_patches.remove(key)
            return {"ok": True, "path": self._relative_path(resolved)}
        except ToolError as error:
            return {"ok": False, "error": str(error)}

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        confirm_patch: ConfirmPatch | None = None,
    ) -> dict[str, Any]:
        if name == "list_files":
            return self.list_files()
        if name == "read_file":
            return self.read_file(str(arguments.get("path", "")))
        if name == "search_code":
            return self.search_code(str(arguments.get("query", "")))
        if name == "propose_patch":
            return self.propose_patch(
                str(arguments.get("path", "")),
                str(arguments.get("old_text", "")),
                str(arguments.get("new_text", "")),
                confirm=confirm_patch,
            )
        if name == "apply_patch":
            return self.apply_patch(
                str(arguments.get("path", "")),
                str(arguments.get("old_text", "")),
                str(arguments.get("new_text", "")),
            )

        return {"ok": False, "error": f"unknown tool: {name}"}

    def _resolve_path(self, path: str) -> Path:
        if not path:
            raise ToolError("path must not be empty")

        resolved = (self.root / path).resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as error:
            raise ToolError("path is outside project root") from error

        if self._is_ignored(resolved):
            raise ToolError("path is ignored by the code agent")

        if not resolved.exists():
            raise ToolError("path does not exist")
        if not resolved.is_file():
            raise ToolError("path is not a file")

        return resolved

    def _relative_path(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def _is_ignored(self, path: Path) -> bool:
        if path.name in IGNORED_FILES:
            return True
        return any(part in IGNORED_DIRS for part in path.relative_to(self.root).parts)

    def _is_text_file(self, path: Path) -> bool:
        if self._is_ignored(path) or not path.is_file():
            return False

        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                return False
            sample = path.read_bytes()[:2048]
        except OSError:
            return False

        return b"\x00" not in sample

    def _read_text(self, path: Path) -> str:
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ToolError("file is too large to read")
            data = path.read_bytes()
        except OSError as error:
            raise ToolError(str(error)) from error

        if b"\x00" in data:
            raise ToolError("binary files are not supported")

        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ToolError("file is not valid UTF-8 text") from error

    def _build_preview(self, path: Path, old_text: str, new_text: str) -> str:
        current = self._read_text(path)
        proposed = current.replace(old_text, new_text, 1)
        diff = difflib.unified_diff(
            current.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            fromfile=self._relative_path(path),
            tofile=self._relative_path(path),
        )
        return "".join(diff)


def tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List readable text files under the project root.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a UTF-8 text file inside the project root.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Project-relative path."}
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_code",
                "description": "Search project text files for a literal string.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Literal search text."}
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_patch",
                "description": "Preview an exact text replacement and ask for approval.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "old_text": {"type": "string"},
                        "new_text": {"type": "string"},
                    },
                    "required": ["path", "old_text", "new_text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "apply_patch",
                "description": "Apply a previously approved exact text replacement.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "old_text": {"type": "string"},
                        "new_text": {"type": "string"},
                    },
                    "required": ["path", "old_text", "new_text"],
                },
            },
        },
    ]


async def run_agent_turn(
    client: AsyncOpenAI,
    messages: list[dict[str, Any]],
    tools: ProjectTools,
    user_prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    max_tool_rounds: int = 8,
    confirm_patch: ConfirmPatch | None = None,
) -> str:
    messages.append({"role": "user", "content": user_prompt})
    tool_rounds = 0

    while True:
        response = await client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}, *messages],
            tools=tool_definitions(),
            tool_choice="auto",
        )
        message = response.choices[0].message
        tool_calls = getattr(message, "tool_calls", None) or []

        if not tool_calls:
            content = getattr(message, "content", None) or ""
            messages.append({"role": "assistant", "content": content})
            return content

        tool_rounds += 1
        if tool_rounds > max_tool_rounds:
            raise RuntimeError("maximum tool rounds exceeded")

        messages.append(_assistant_tool_message(message))
        for tool_call in tool_calls:
            result = tools.execute(
                _tool_call_name(tool_call),
                _tool_call_arguments(tool_call),
                confirm_patch=confirm_patch,
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": _tool_call_id(tool_call),
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )


def _assistant_tool_message(message: Any) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": getattr(message, "content", None),
        "tool_calls": [_tool_call_dict(tool_call) for tool_call in message.tool_calls],
    }


def _tool_call_dict(tool_call: Any) -> dict[str, Any]:
    return {
        "id": _tool_call_id(tool_call),
        "type": getattr(tool_call, "type", "function"),
        "function": {
            "name": _tool_call_name(tool_call),
            "arguments": getattr(tool_call.function, "arguments", "{}") or "{}",
        },
    }


def _tool_call_id(tool_call: Any) -> str:
    return str(getattr(tool_call, "id", ""))


def _tool_call_name(tool_call: Any) -> str:
    return str(getattr(tool_call.function, "name", ""))


def _tool_call_arguments(tool_call: Any) -> dict[str, Any]:
    raw_arguments = getattr(tool_call.function, "arguments", "{}") or "{}"
    try:
        arguments = json.loads(raw_arguments)
    except json.JSONDecodeError:
        return {}

    return arguments if isinstance(arguments, dict) else {}


def create_prompt_session() -> PromptSession[str]:
    history_file = os.environ.get(HISTORY_FILE_ENV, DEFAULT_HISTORY_FILE)
    return PromptSession(history=FileHistory(history_file))


def make_confirm_patch(console: Console) -> ConfirmPatch:
    def confirm(preview: str) -> bool:
        console.print("\nProposed patch:", style="bold yellow")
        console.print(preview, markup=False, highlight=False)
        answer = input("Apply this patch later if the model requests it? [y/N] ")
        return answer.strip().lower() == "y"

    return confirm


async def run_code_agent_shell(
    client: AsyncOpenAI,
    *,
    model: str = DEFAULT_MODEL,
    root: Path | str | None = None,
    console: Console | None = None,
) -> None:
    session = create_prompt_session()
    console = console or Console()
    tools = ProjectTools(root or Path.cwd())
    messages: list[dict[str, Any]] = []

    console.print(
        "Code Agent Shell. Type 'exit' or 'quit' to leave.",
        style="bold cyan",
    )
    console.print(f"Project root: {tools.root}", style="dim")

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

        try:
            reply = await run_agent_turn(
                client,
                messages,
                tools,
                prompt,
                model=model,
                confirm_patch=make_confirm_patch(console),
            )
            console.print("Assistant: ", style="bold green", end="")
            console.print(reply, markup=False, highlight=False)
        except Exception as error:
            console.print("Error: ", style="bold red", end="")
            console.print(str(error), style="red", markup=False)


async def main() -> None:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise SystemExit("DEEPSEEK_API_KEY environment variable is not set")

    client = AsyncOpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com",
    )
    await run_code_agent_shell(client)


if __name__ == "__main__":
    asyncio.run(main())
