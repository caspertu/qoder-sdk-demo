import anyio

from qoder_agent_sdk import (
    AssistantMessage,
    QoderAgentOptions,
    QoderSDKClient,
    ResultMessage,
    TextBlock,
    access_token_from_env,
)


EXIT_COMMANDS = {"exit", "quit"}


async def run_chat_shell(
    client,
    input_func=input,
    output_func=print,
):
    output_func("Qoder Agent Shell. Type 'exit' or 'quit' to leave.")

    while True:
        try:
            prompt = input_func("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            output_func("Bye.")
            return

        if not prompt or prompt.lower() in EXIT_COMMANDS:
            output_func("Bye.")
            return

        await client.query(prompt)

        async for msg in client.receive_response():
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        output_func(f"Assistant: {block.text}")
            elif isinstance(msg, ResultMessage) and msg.is_error:
                output_func(f"Error: {msg.result or msg.subtype}")


async def main():
    options = QoderAgentOptions(auth=access_token_from_env())

    async with QoderSDKClient(options=options) as client:
        await run_chat_shell(client)


if __name__ == "__main__":
    anyio.run(main)
