# qoder-sdk-demo

基于 DeepSeek API 的命令行聊天 Shell，支持多轮对话、流式输出、输入历史和富文本终端渲染。

项目还包含一个最简代码读写 Agent CLI：通过 DeepSeek/OpenAI 兼容的 Tool Calls 读取项目文件、搜索代码、生成补丁，并在用户确认后写入代码。

## 环境要求

- Python 3.13+
- uv
- DeepSeek API Key（[在此申请](https://platform.deepseek.com)）

## 安装依赖

```bash
uv sync
```

主要依赖：

- `openai>=1.0`：DeepSeek 兼容 OpenAI 接口
- `prompt-toolkit>=3.0`：异步输入、输入历史和快捷键支持
- `rich>=14.0`：终端样式化输出

## 配置

设置 API Key 环境变量：

```bash
export DEEPSEEK_API_KEY="your-api-key"
```

不要将真实 Key 写入源码或提交到版本库。

各程序的输入历史默认写入当前目录，可通过环境变量自定义路径：

| 程序            | 默认文件                   | 环境变量                 |
|-----------------|--------------------------|--------------------------|
| `main.py`       | `.deepseek-chat-history` | `DEEPSEEK_CHAT_HISTORY`  |
| `code_agent.py` | `.code-agent-history`    | `CODE_AGENT_HISTORY`     |

```bash
export DEEPSEEK_CHAT_HISTORY="/path/to/chat-history"
export CODE_AGENT_HISTORY="/path/to/agent-history"
```

## 运行

```bash
uv run python main.py
```

启动后进入交互式命令行：

```text
DeepSeek Chat Shell. Type 'exit' or 'quit' to leave.
You: 你好
Assistant: 你好！有什么我可以帮助你的吗？
You:
```

- 输入问题后按 Enter 发送，回复以流式方式逐字打印
- 支持 prompt_toolkit 提供的输入编辑和历史记录
- 对话历史在整个会话内保留（多轮上下文）
- 输入 `exit`、`quit`、空行、EOF 或 Ctrl-C 退出

## 代码读写 Agent

启动独立代码 Agent：

```bash
uv run python code_agent.py
```

它运行在当前项目目录下，内置工具包括：

- `list_files`：列出可读取的项目文本文件
- `read_file`：读取项目根目录内的 UTF-8 文本文件
- `search_code`：按字面量搜索代码
- `propose_patch`：生成精确替换补丁预览
- `apply_patch`：仅在补丁确认后应用精确替换

安全约束：

- 禁止读取或修改项目根目录之外的路径
- 忽略 `.git`、`.venv`、缓存、IDE 配置等目录
- 不处理二进制文件或超过大小限制的文件
- 修改代码前必须先展示补丁，输入 `y` 确认后才允许落盘

## 代码结构

```text
.
├── main.py          # 主程序
├── code_agent.py    # 独立代码读写 Agent
├── tests/           # 单元测试
├── pyproject.toml   # 项目配置与依赖
├── uv.lock          # 锁定依赖版本
└── README.md
```

### `main.py`

- `main()`：读取 `DEEPSEEK_API_KEY`，初始化 `AsyncOpenAI` 客户端（指向 DeepSeek 端点）
- `create_prompt_session()`：创建带本地历史文件的 prompt_toolkit 输入会话
- `run_chat_shell()`：维护多轮消息列表，循环读取输入，调用 streaming API 并通过 Rich 逐 token 打印；请求失败时撤回当前轮消息并打印错误，不中断会话

### `code_agent.py`

- `ProjectTools`：实现路径安全校验、文件读取、代码搜索、补丁预览和确认后写入
- `tool_definitions()`：声明 DeepSeek/OpenAI Tool Calls 使用的函数 schema
- `run_agent_turn()`：执行模型回复、工具调用、本地工具结果回传的 agent loop
- `run_code_agent_shell()`：提供独立交互式 CLI

## 开发

```bash
uv run pytest
```

## 可扩展方向

- 支持通过命令行参数切换模型（`deepseek-chat` / `deepseek-reasoner`）
- 支持系统提示词（system prompt）配置
- 从 `.env` 文件读取配置
- 增加更多 TUI 快捷键，例如清屏、清空上下文、保存对话
