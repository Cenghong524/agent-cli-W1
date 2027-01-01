"""tools.py —— W1 周四：工具的实现 + 给模型看的 schema。

两个东西必须配对：
  - 函数本体（真正在本地执行的代码）
  - TOOLS 里的 schema（告诉模型有这个工具、参数长什么样）
"""
import ast
import operator
import os

import httpx

# ---------- 1. 计算器：用 ast 安全求值，不用 eval ----------

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("指数不能超过 100，请拆成几步计算")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval_node(node.operand))
    raise ValueError("不支持的表达式")


def calculator(expression: str) -> str:
    """只允许数字和 + - * / // % ** 与括号。"""
    try:
        tree = ast.parse(expression, mode="eval")
        value = _eval_node(tree)
        return str(value)
    except Exception as e:
        return f"计算失败：{e}"


# ---------- 2. 搜索：有 TAVILY_API_KEY 走 Tavily，没有就用 ddgs ----------

def _format(items: list[dict]) -> str:
    if not items:
        return "没有搜到结果"
    lines = []
    for i, x in enumerate(items, 1):
        lines.append(
            f"{i}. {x.get('title', '')}\n"
            f"   {x.get('body', '')[:120]}\n"
            f"   来源: {x.get('url') or x.get('href', '')}"
        )
    return "\n".join(lines)


def _tavily(query: str, k: int) -> list[dict]:
    r = httpx.post(
        "https://api.tavily.com/search",
        json={"api_key": os.environ["TAVILY_API_KEY"], "query": query, "max_results": k},
        timeout=25,
    )
    r.raise_for_status()
    return [{"title": x["title"], "body": x.get("content", ""), "url": x.get("url", "")}
            for x in r.json().get("results", [])]


def _ddgs(query: str, k: int) -> list[dict]:
    from ddgs import DDGS
    rows = DDGS().text(query, max_results=k, backend="google")
    return [{"title": x.get("title", ""), "body": x.get("body", ""), "url": x.get("href", "")}
            for x in rows]


def _bing_rss(query: str, k: int) -> list[dict]:
    """最后的兜底：Bing 的 RSS 输出，不用 key。"""
    import xml.etree.ElementTree as ET

    r = httpx.get(
        "https://www.bing.com/search",
        params={"q": query, "format": "rss"},
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"},
        timeout=20,
        follow_redirects=True,
    )
    r.raise_for_status()
    items = []
    for it in ET.fromstring(r.text).iter("item"):
        items.append({
            "title": it.findtext("title") or "",
            "body": it.findtext("description") or "",
            "url": it.findtext("link") or "",
        })
    return items[:k]


def search(query: str, max_results: int = 4) -> str:
    """搜不到 / 网络超时都返回一句话，不抛异常，让模型能看到并换个说法。

    顺序：Tavily（有 key 时）→ ddgs（重试 2 次）→ Bing RSS。
    """
    k = max(1, min(int(max_results), 8))
    errors = []

    if os.environ.get("TAVILY_API_KEY"):
        try:
            return _format(_tavily(query, k))
        except Exception as e:
            errors.append(f"tavily {type(e).__name__}")

    for attempt in range(2):
        try:
            rows = _ddgs(query, k)
            if rows:
                return _format(rows)
        except Exception as e:
            errors.append(f"ddgs#{attempt + 1} {type(e).__name__}")

    try:
        rows = _bing_rss(query, k)
        if rows:
            return _format(rows)
    except Exception as e:
        errors.append(f"bing {type(e).__name__}")

    return "搜索失败：" + "，".join(errors)


# ---------- 3. 给模型看的工具说明 ----------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": (
                "计算一个数学表达式，支持 + - * / // % ** 和括号。"
                "凡是涉及算术、百分比、单位换算，都必须调用本工具，不要自己心算。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "例如 3 * 29.9 * 0.8",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search",
            "description": (
                "联网搜索。凡是涉及最新事实、人物、事件、日期、数据，"
                "或者你不确定的信息，都应该先调用本工具，再根据结果回答。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词，越具体越好，例如 2025 诺贝尔物理学奖 得主",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "返回几条结果，默认 4",
                    },
                },
                "required": ["query"],
            },
        },
    },
]

# 工具名 -> 本地函数
DISPATCH = {
    "calculator": lambda a: calculator(a["expression"]),
    "search": lambda a: search(a["query"], a.get("max_results", 4)),
}
