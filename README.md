# agent-cli-w1

一个从零手写的 LLM Agent 命令行工具 + HTTP 服务：会自己决定调用 **计算器** 还是 **联网搜索**，多步推理后给出答案。

W1 的学习项目，没有用任何 Agent 框架（LangChain / LangGraph 都没用），循环、工具分发、重试逻辑全是手写。

## 它能做什么

```powershell
uv run agent.py "买 3 本 29.9 元的书，打 8 折，一共多少钱？"
# [step 1] Action: calculator({"expression": "3 * 29.9 * 0.8"})
# [step 1] Observation: 71.75999999999999
# 最终答案: 买 3 本 29.9 元的书打 8 折，一共约 71.76 元。

uv run agent.py "2025 年诺贝尔物理学奖得主是谁，他哪年出生，今年多大？"
# 先 search 再 calculator，给出三位得主和年龄
```

## 文件结构

| 文件 | 作用 |
|---|---|
| `ask.py` | 最小请求：一次 chat completion + token 用量 |
| `structured.py` | 结构化输出：pydantic 校验，失败带着报错重试 |
| `tools.py` | 两个工具的实现 + 给模型看的 schema + 工具分发 |
| `agent.py` | 工具循环（同步版）：ReAct 雏形 |
| `async_agent.py` | 工具循环（异步版）+ 并发基准测试 |
| `main.py` | FastAPI 服务：`/chat`、`/chat/stream`（SSE）、`/health` |

## 快速开始

需要 Python 3.11+ 和 [uv](https://docs.astral.sh/uv/)。

```powershell
uv sync
```

新建 `.env`（参考 `.env.example`）：

```
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-你的key
LLM_MODEL=deepseek-chat
TAVILY_API_KEY=tvly-你的key
```

`.env` 已在 `.gitignore` 里，不会被提交。

## 运行

```powershell
# 1. 最小请求
uv run ask.py "用一句话解释什么是 token"

# 2. 结构化输出与重试
uv run structured.py "为什么任何整数乘以 2 都是偶数？"
uv run structured.py --break "1+1 等于几"      # 故意让第一次校验失败，看重试

# 3. 工具循环
uv run agent.py "买 3 本 29.9 元的书，打 8 折，一共多少钱？"

# 4. 并发基准：串行 vs 并发
uv run async_agent.py

# 5. HTTP 服务
uv run uvicorn main:app --reload
# 打开 http://127.0.0.1:8000/docs 可以直接试
```

HTTP 接口：

```powershell
curl.exe -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" -d "{\"question\":\"计算 12*34 等于多少\"}"
curl.exe -N -X POST http://127.0.0.1:8000/chat/stream -H "Content-Type: application/json" -d "{\"question\":\"计算 12*34 等于多少\"}"
```

## 设计上的几个点

- **工具循环**：模型返回 `tool_calls` 就执行工具、把结果作为 `tool` 消息接回去，直到模型不再调工具；`max_steps` 兜底，防止死循环。
- **工具报错不抛异常**：把错误信息当成 Observation 交回给模型，模型能自己绕过（例如 `3 / 0` 时会解释除数不能为 0）。
- **计算器不用 `eval`**：`ast.parse` 只允许数字、`+ - * / // % **` 和括号。
- **搜索三层保底**：Tavily（有 key）→ ddgs（重试 2 次）→ Bing RSS。
- **结构化输出**：`response_format={"type": "json_object"}` 只是提醒，真正把关的是 `Answer.model_validate_json()`；重试时会回传上一次的原始输出和校验错误。
- **system prompt 里带日期**：模型不知道今天几号，问年龄会算错。
- **async**：LLM 用 `AsyncOpenAI`，同步工具用 `asyncio.to_thread` 丢线程池，避免阻塞事件循环。

## 实测数据

| 项目 | 结果 |
|---|---|
| 串行 3 个问题 | 3.3s |
| 并发 3 个问题（`asyncio.gather`） | 1.0s（3.2x） |
| 诺奖那个多步问题 | 7 步，约 40s（Tavily） |

## 已知限制

- 没有对话记忆（每问独立）
- 没有流式 token 输出，SSE 只推「工具事件 + 最终答案」
- 年龄问题按 `年 - 出生年` 算，没有判断生日是否已过，可能差一岁
- 单进程内存态，没有持久化

## 下一步

- W2：RAG（切块、embedding、检索、重排）
- W3：手写 ReAct 循环的完整版
- W4：LangGraph / MCP
- W5：eval 体系
