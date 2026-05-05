import time
import asyncio
import ast
import operator

# Allowed operators for safe eval in calculate()
_ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _safe_eval(expr: str) -> float:
    """Safely evaluate a math expression."""
    tree = ast.parse(expr, mode="eval")

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.BinOp):
            op = _ALLOWED_OPS[type(node.op)]
            return op(_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp):
            op = _ALLOWED_OPS[type(node.op)]
            return op(_eval(node.operand))
        if isinstance(node, ast.Constant):
            return node.value
        raise ValueError(f"Unsupported: {type(node).__name__}")

    return float(_eval(tree))


# --- Tool implementations ---

def think(thought: str) -> str:
    """Record a reasoning step."""
    return f"Thought recorded."


def calculate(expr: str) -> str:
    """Evaluate a math expression (takes 2-5s)."""
    time.sleep(3)
    try:
        result = _safe_eval(expr)
        return f"Result: {expr} = {result}"
    except Exception as e:
        return f"Error evaluating '{expr}': {e}"


def search_web(query: str) -> str:
    """Simulate a web search (takes 25-35s)."""
    time.sleep(30)
    return (
        f"Search results for '{query}':\n"
        f"  [1] Relevant article about {query} (2024)\n"
        f"  [2] Tutorial: understanding {query} in depth\n"
        f"  [3] Academic paper: a survey of {query} techniques"
    )


def generate_report(topic: str) -> str:
    """Simulate generating a detailed report (takes 20-40s)."""
    time.sleep(25)
    return (
        f"Report: Analysis of '{topic}'\n"
        f"================================\n"
        f"Executive Summary: This report analyzes {topic} across 5 dimensions.\n"
        f"Key Findings:\n"
        f"  1. {topic} has grown 34% year-over-year\n"
        f"  2. Market adoption is accelerating\n"
        f"  3. Three major trends identified\n"
        f"Recommendations: Invest in {topic} capabilities."
    )


def fetch_data(source: str) -> str:
    """Fetch data from a source (takes 3-8s)."""
    time.sleep(5)
    return f"Data from '{source}': {{'records': 1042, 'status': 'ok', 'updated': '2026-05-06'}}"


def finish() -> str:
    """Signal that the agent has completed its task."""
    return "Task completed."


# --- Tool registry ---

TOOL_DEFINITIONS = [
    {
        "name": "think",
        "description": "Record a reasoning step or thought. Use this to plan your next actions.",
        "input_schema": {
            "type": "object",
            "properties": {"thought": {"type": "string", "description": "Your reasoning or plan"}},
            "required": ["thought"],
        },
    },
    {
        "name": "calculate",
        "description": "Evaluate a mathematical expression safely (e.g., '2 + 3 * 4'). Returns the computed result.",
        "input_schema": {
            "type": "object",
            "properties": {"expr": {"type": "string", "description": "Math expression to evaluate"}},
            "required": ["expr"],
        },
    },
    {
        "name": "search_web",
        "description": "Search the web for information on a query. This is SLOW (25-35s) and may be parked.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Search query"}},
            "required": ["query"],
        },
    },
    {
        "name": "generate_report",
        "description": "Generate a detailed report on a topic. This is SLOW (20-40s) and may be parked.",
        "input_schema": {
            "type": "object",
            "properties": {"topic": {"type": "string", "description": "Topic for the report"}},
            "required": ["topic"],
        },
    },
    {
        "name": "fetch_data",
        "description": "Fetch data from a named source. Moderately fast (3-8s).",
        "input_schema": {
            "type": "object",
            "properties": {"source": {"type": "string", "description": "Name of the data source"}},
            "required": ["source"],
        },
    },
    {
        "name": "finish",
        "description": "Call this when you have completed the user's request. No further actions needed.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]

TOOL_MAP: dict[str, callable] = {
    "think": think,
    "calculate": calculate,
    "search_web": search_web,
    "generate_report": generate_report,
    "fetch_data": fetch_data,
    "finish": finish,
}
