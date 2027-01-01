"""agent.py —— W1 周四：工具循环（ReAct 的雏形）。

用法：
  uv run agent.py "买 3 本 29.9 元的书，打 8 折，一共多少钱？"
"""
import json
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
    "你是一个会使用工具的助手。"
    "遇到任何需要计算的问题，必须调用 calculator 工具，不要自己心算。"
    "拿到工具结果后，用一句话给出最终答案。"
)


def run(question: str, max_steps: int = 5, verbose: bool = True):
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
