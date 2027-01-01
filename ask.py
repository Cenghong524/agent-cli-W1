"""ask.py —— W1 周二：第一个大模型请求。

用法：uv run ask.py 你的问题
"""
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()  # 把 .env 里的变量读进 os.environ

client = OpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
)
MODEL = os.environ["LLM_MODEL"]


def main() -> None:
    question = " ".join(sys.argv[1:]) or "用一句话解释什么是 token"

    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "你是简洁的助手。"},
            {"role": "user", "content": question},
        ],
        temperature=0.3,
    )

    print(resp.choices[0].message.content)
    print()
    print("-" * 40)
    print("模型:", resp.model)
    print("结束原因:", resp.choices[0].finish_reason)
    print("tokens: 输入", resp.usage.prompt_tokens,
          "/ 输出", resp.usage.completion_tokens,
          "/ 共", resp.usage.total_tokens)


if __name__ == "__main__":
    main()
