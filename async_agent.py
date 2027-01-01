"""async_agent.py —— W1 周六：把工具循环改成 async 版。

为什么需要 async：
  - 一次 LLM 调用要几秒，串行等 3 个问题就是 3 倍时间
  - FastAPI 里多个请求要能并发处理

关键点：
  - LLM 调用用 AsyncOpenAI
  - 工具函数本身是同步的（httpx.get / ddgs 是阻塞的）→ 用 asyncio.to_thread 丢到线程池
"""
import asyncio
import json
import os
import time
from datetime import datetime

from dotenv import load_dotenv
from openai import AsyncOpenAI

from tools import DISPATCH, TOOLS

load_dotenv()

client = AsyncOpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
)
MODEL = os.environ["LLM_MODEL"]

SYSTEM = (
    "你是一个会使用工具的助手，有两个工具：calculator 和 search。"
    "遇到任何需要计算的问题，必须调用 calculator 工具，不要自己心算。"
    "遇到需要最新事实、人物、日期数据的问题，先调用 search 工具，再根据结果回答。"
    "能用一次搜索问清楚的事情，不要拆成多次搜索。"
    "拿到足够信息后，用一两条简洁的话给出最终答案。"
    f"今天是 {datetime.now().strftime('%Y-%m-%d')}。"
)


async def run_tool(name: str, args: dict) -> str:
    """同步工具丢到线程池，不阻塞事件循环。"""
    fn = DISPATCH.get(name)
    if fn is None:
        return f"未知工具：{name}"
    try:
        return await asyncio.to_thread(fn, args)
    except Exception as e:
        return f"工具报错：{e}"


async def arun_events(question: str, max_steps: int = 8, verbose: bool = False):
    """异步生成器：每一步 yield 一个事件，最后 yield final。

    事件：
      {"type": "tool", "step": 1, "name": "search", "arguments": {...}, "result": "..."}
      {"type": "final", "answer": "...", "steps": 3}
    """
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]

    for step in range(1, max_steps + 1):
        resp = await client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            temperature=0,
        )
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            yield {"type": "final", "answer": msg.content, "steps": step}
            return

        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError as e:
                result = f"参数不是合法 JSON：{e}"
            else:
                result = await run_tool(name, args)

            if verbose:
                print(f"[step {step}] Action: {name}({tc.function.arguments}) -> {result[:80]}")

            yield {
                "type": "tool",
                "step": step,
                "name": name,
                "arguments": args,
                "result": str(result)[:500],
            }

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": str(result),
            })

    yield {"type": "final", "answer": f"超过最大步数 {max_steps}，强制停止。", "steps": max_steps}


async def arun(question: str, max_steps: int = 8, verbose: bool = False) -> str:
    """只要最终答案，不要中间事件。"""
    final = ""
    async for ev in arun_events(question, max_steps=max_steps, verbose=verbose):
        if ev["type"] == "final":
            final = ev["answer"] or ""
    return final


async def _bench() -> None:
    """同一批问题，串行 vs 并发各跑一次，对比总耗时。"""
    questions = [
        "计算 12 * 34 等于多少",
        "计算 99 * 99 等于多少",
        "计算 25 * 4 等于多少",
    ]

    t = time.perf_counter()
    for q in questions:
        await arun(q)
    serial = time.perf_counter() - t

    t = time.perf_counter()
    answers = await asyncio.gather(*(arun(q) for q in questions))
    concurrent = time.perf_counter() - t

    print(f"串行: {serial:.1f}s")
    print(f"并发: {concurrent:.1f}s")
    print(f"提速: {serial / concurrent:.1f}x")
    for q, a in zip(questions, answers):
        print("-", q, "->", (a or "").replace("\n", " ")[:60])


if __name__ == "__main__":
    asyncio.run(_bench())
