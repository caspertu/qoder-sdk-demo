import asyncio
import os

from openai import AsyncOpenAI

EXIT_COMMANDS = {"exit", "quit"}


async def run_chat_shell(client: AsyncOpenAI, model: str = "deepseek-chat") -> None:
    print("DeepSeek Chat Shell. Type 'exit' or 'quit' to leave.")
    messages: list[dict] = []

    while True:
        try:
            prompt = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            return

        if not prompt or prompt.lower() in EXIT_COMMANDS:
            print("Bye.")
            return

        messages.append({"role": "user", "content": prompt})

        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=messages,
                stream=True,
            )

            print("Assistant: ", end="", flush=True)
            reply = ""
            async for chunk in stream:
                delta = chunk.choices[0].delta
                if delta.content:
                    print(delta.content, end="", flush=True)
                    reply += delta.content
            print()

            messages.append({"role": "assistant", "content": reply})
        except Exception as e:
            messages.pop()
            print(f"Error: {e}")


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