# qoder-sdk-demo

基于 DeepSeek API 的命令行聊天 Shell，支持多轮对话和流式输出。

## 环境要求

- Python 3.13+
- uv
- DeepSeek API Key（[在此申请](https://platform.deepseek.com)）

## 安装依赖

```bash
uv sync
```

主要依赖：`openai>=1.0`（DeepSeek 兼容 OpenAI 接口）

## 配置

设置 API Key 环境变量：

```bash
export DEEPSEEK_API_KEY="your-api-key"
```

不要将真实 Key 写入源码或提交到版本库。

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
- 对话历史在整个会话内保留（多轮上下文）
- 输入 `exit`、`quit`、空行、EOF 或 Ctrl-C 退出

## 代码结构

```text
.
├── main.py          # 主程序
├── pyproject.toml   # 项目配置与依赖
├── uv.lock          # 锁定依赖版本
└── README.md
```

### `main.py`

- `main()`：读取 `DEEPSEEK_API_KEY`，初始化 `AsyncOpenAI` 客户端（指向 DeepSeek 端点）
- `run_chat_shell()`：维护多轮消息列表，循环读取输入，调用 streaming API 并逐 token 打印；请求失败时撤回当前轮消息并打印错误，不中断会话

## 开发

```bash
uv run pytest
```

## 可扩展方向

- 支持通过命令行参数切换模型（`deepseek-chat` / `deepseek-reasoner`）
- 支持系统提示词（system prompt）配置
- 从 `.env` 文件读取配置
- 添加单元测试（mock `AsyncOpenAI` client）