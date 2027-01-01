"""tools.py —— W1 周四：工具的实现 + 给模型看的 schema。

两个东西必须配对：
  - 函数本体（真正在本地执行的代码）
  - TOOLS 里的 schema（告诉模型有这个工具、参数长什么样）
"""
import ast
import operator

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


# ---------- 2. 给模型看的工具说明 ----------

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
    }
]

# 工具名 -> 本地函数
DISPATCH = {"calculator": lambda a: calculator(a["expression"])}
