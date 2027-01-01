"""agent.py —— W1 周四：工具循环（ReAct 的雏形）。

用法：
  uv run agent.py "买 3 本 29.9 元的书，打 8 折，一共多少钱？"
"""
import json
from datetime import datetime
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

from tools import DISPATCH, TOOLS

load_dotenv()

client = OpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
)
MODEL = os.environ["LLM_MODEL"]

SYSTEM = (
    "你是一个会使用工具的助手，有两个工具：calculator 和 search。"
    "遇到任何需要计算的问题，必须调用 calculator 工具，不要自己心算。"
    "遇到需要最新事实、人物、日期数据的问题，先调用 search 工具，再根据结果回答。"
    "能用一次搜索问清楚的事情，不要拆成多次搜索。"
    "如果 search 的结果里没有你要的答案，换一个更具体的关键词再搜。"
    "拿到足够信息后，用一两条简洁的话给出最终答案。"
    f"今天是 {datetime.now().strftime('%Y-%m-%d')}，算年龄、天数时以此为准。"
)


def run(question: str, max_steps: int = 8, verbose: bool = True):
    """最多走 max_steps 步：模型想调工具就执行，不想调了就返回文本。"""
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]

    for step in range(1, max_steps + 1):
        resp = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            temperature=0,
        )
        msg = resp.choices[0].message
        messages.append(msg)

        # 模型没想调工具 → 说明它认为可以回答了，循环结束
        if not msg.tool_calls:
            if verbose:
                print(f"[step {step}] 没有工具调用，结束。")
            return msg.content

        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError as e:
                args = {}
                result = f"参数不是合法 JSON：{e}"
            else:
                fn = DISPATCH.get(name)
                if fn is None:
                    result = f"未知工具：{name}"
                else:
                    try:
                        result = fn(args)
                    except Exception as e:          # 工具自己抛错也要接住
                        result = f"工具报错：{e}"

            if verbose:
                print(f"[step {step}]  Action: {name}({tc.function.arguments})")
                print(f"[step {step}]  Observation: {result}")

            # 把工具结果作为 tool 消息交回给模型
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": str(result),
            })

    return f"超过最大步数 {max_steps}，强制停止。"


def main() -> None:
    question = " ".join(sys.argv[1:]) or "买 3 本 29.9 元的书，打 8 折，一共多少钱？"
    print("问题:", question)
    print("-" * 50)
    answer = run(question)
    print("-" * 50)
    print("最终答案:", answer)


if __name__ == "__main__":
    main()
