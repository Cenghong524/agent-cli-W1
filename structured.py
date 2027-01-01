"""structured.py —— W1 周三：让模型返回固定结构，解析失败就带着报错重试。

用法：
  uv run structured.py "问题"
  uv run structured.py --no-json "问题"   # 故意不约束格式，看解析失败怎么重试
"""
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field, ValidationError

load_dotenv()

client = OpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
)
MODEL = os.environ["LLM_MODEL"]


class Answer(BaseModel):
    answer: str
    confidence: float = Field(ge=0, le=1, description="0 到 1 之间的置信度")
    steps: list[str] = Field(description="推理步骤")


SYSTEM = (
    "你是一个严谨的助手。只返回一个 JSON 对象，不要 Markdown 代码块，不要多余文字。"
    "字段：answer(string)、confidence(0 到 1 的小数)、steps(字符串数组)。"
)


def ask_json(question: str, retries: int = 3, use_json_mode: bool = True,
             simulate_bad_first: bool = False) -> Answer:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]
    last_err = None
    for attempt in range(1, retries + 1):
        kwargs = {"temperature": 0}
        if use_json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        resp = client.chat.completions.create(model=MODEL, messages=messages, **kwargs)
        raw = resp.choices[0].message.content
        if simulate_bad_first and attempt == 1:
            raw = '{"answer":"x","confidence":"很高","steps":"无"}'
        print(f"[第 {attempt} 次] 原始输出: {raw[:120]}")

        try:
            answer = Answer.model_validate_json(raw)
            print(f"[第 {attempt} 次] 校验通过")
            return answer
        except ValidationError as e:
            last_err = e
            print(f"[第 {attempt} 次] 校验失败: {e.error_count()} 处错误")
            print(f"           原因: {e.errors()[0]['loc']} -> {e.errors()[0]['msg']}")
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"你上次的输出不合法：{e}。请只返回符合要求的 JSON。"},
            ]

    raise RuntimeError(f"重试 {retries} 次仍然失败：{last_err}")


def main() -> None:
    use_json_mode = "--no-json" not in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    question = " ".join(args) or "用一句话解释什么是 token"

    ans = ask_json(
        question,
        use_json_mode=use_json_mode,
        simulate_bad_first="--break" in sys.argv,
    )

    print("\n=== 解析后的对象 ===")
    print(ans)
    print("answer     :", ans.answer)
    print("confidence :", ans.confidence)
    print("steps      :", ans.steps)


if __name__ == "__main__":
    main()
