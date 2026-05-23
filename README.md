# qoder-sdk-demo

这是一个最小化的 Qoder Agent SDK Python 示例项目。它提供一个命令行聊天 Shell，用于向 Qoder Agent 发送用户输入，并流式接收、打印 Assistant 的文本回复。

## 环境要求

- Python 3.13+
- uv
- Qoder Personal Access Token

## 安装依赖

项目使用 `uv.lock` 锁定依赖，进入项目目录后运行：

```bash
uv sync
```

主要运行时依赖：

- `qoder-agent-sdk>=1.0.2`

开发依赖：

- `pytest>=8.0`

## 配置认证

当前代码通过 `access_token_from_env()` 读取访问令牌。默认环境变量名是：

```bash
QODER_PERSONAL_ACCESS_TOKEN
```

运行前先设置该变量：

```bash
export QODER_PERSONAL_ACCESS_TOKEN="your-personal-access-token"
```

不要把真实 token 写入源码或提交到版本库。

## 运行

```bash
uv run python main.py
```

启动后会进入交互式命令行：

```text
Qoder Agent Shell. Type 'exit' or 'quit' to leave.
You:
```

输入问题后，程序会把内容发送给 Qoder Agent，并打印返回的文本回复：

```text
Assistant: ...
```

以下输入会退出程序：

- 空输入
- `exit`
- `quit`
- EOF
- Ctrl-C

## 代码结构

```text
.
├── main.py
├── pyproject.toml
├── uv.lock
└── README.md
```

### `main.py`

- 创建 `QoderAgentOptions`，并通过环境变量配置认证。
- 使用 `QoderSDKClient` 建立异步客户端会话。
- 在 `run_chat_shell()` 中循环读取终端输入。
- 调用 `client.query(prompt)` 发送用户 prompt。
- 通过 `client.receive_response()` 异步接收消息。
- 对 `AssistantMessage` 中的 `TextBlock` 打印文本内容。
- 对错误类型的 `ResultMessage` 打印错误信息。

## 开发

运行测试：

```bash
uv run pytest
```

当前项目还没有测试文件；如果要扩展示例，建议优先为 `run_chat_shell()` 添加基于 fake client、fake input/output 的单元测试。

## 后续可扩展方向

- 支持更多消息块类型的展示。
- 增加会话参数配置，例如工作目录、系统提示词、最大轮次等。
- 支持从 `.env` 或配置文件读取本地开发配置。
- 增加测试覆盖和 CI 配置。
