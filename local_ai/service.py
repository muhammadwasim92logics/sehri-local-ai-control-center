from __future__ import annotations

import ast
import math
import os
import re
import time
from typing import Any

from ai_providers.base import ProviderError
from ai_providers.model_manager import create_provider


TASK_RULES = (
    ("coding", re.compile(r"\b(code|coding|python|javascript|typescript|debug|function|class|sql)\b", re.I)),
    ("summarization", re.compile(r"\b(summarize|summary|brief|tl;dr|key points)\b", re.I)),
    ("reasoning", re.compile(r"\b(prove|analyze|reason|compare|trade-?offs|complex|step by step)\b", re.I)),
    ("document_analysis", re.compile(r"\b(document|file|attached|knowledge|source|according to)\b", re.I)),
)


def choose_model(
    prompt: str,
    provider_statuses: dict[str, dict[str, Any]],
    preferred_provider: str = "auto",
    preferred_model: str = "",
) -> dict[str, str]:
    task = "general_chat"
    for candidate, pattern in TASK_RULES:
        if pattern.search(prompt):
            task = candidate
            break

    candidates: list[tuple[str, dict[str, Any]]] = []
    provider_order = (
        [preferred_provider, *[name for name in ("ollama", "lm_studio") if name != preferred_provider]]
        if preferred_provider in {"ollama", "lm_studio"}
        else ["ollama", "lm_studio"]
    )
    for provider in provider_order:
        status = provider_statuses.get(provider, {})
        if status.get("connected"):
            candidates.extend((provider, model) for model in status.get("models", []))

    if not candidates:
        raise ProviderError("No local models are connected. Start Ollama or LM Studio and refresh models.")

    if preferred_model:
        for provider, model in candidates:
            if model["id"] == preferred_model and (
                preferred_provider == "auto" or provider == preferred_provider
            ):
                return {
                    "provider": provider,
                    "model": model["id"],
                    "task": task,
                    "reason": "Using the project's preferred model.",
                }

    def score(candidate: tuple[str, dict[str, Any]]) -> tuple[int, int]:
        provider, model = candidate
        text = f"{model.get('id', '')} {model.get('name', '')}".lower()
        details = model.get("metadata") or {}
        family = str(details.get("family", "")).lower()
        coding = any(word in text for word in ("coder", "code", "starcoder", "deepseek-coder"))
        reasoning = any(word in text for word in ("reason", "r1", "qwq"))
        instruct = "instruct" in text or "chat" in text
        task_bonus = (
            3 if task == "coding" and coding else
            3 if task == "reasoning" and reasoning else
            2 if task == "summarization" and instruct else
            2 if task == "document_analysis" and instruct else
            1 if task == "general_chat" and instruct else 0
        )
        return task_bonus, int(bool(family))

    provider, model = max(candidates, key=score)
    return {
        "provider": provider,
        "model": model["id"],
        "task": task,
        "reason": f"Selected the best currently available local match for {task.replace('_', ' ')}.",
    }


def generate(
    provider_name: str,
    model: str,
    base_url: str,
    messages: list[dict[str, str]],
) -> tuple[str, int]:
    provider = create_provider(provider_name, base_url)
    started = time.perf_counter()
    content = "".join(provider.stream_chat(model, messages))
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    return content, elapsed_ms


def retrieve_context(project_id: str | None, query: str, store) -> list[dict[str, Any]]:
    return store.search_documents(project_id, query, limit=5) if project_id else []


def run_tool(name: str, arguments: dict[str, Any], project_id: str | None, store) -> dict[str, Any]:
    if name == "calculator":
        expression = arguments.get("expression")
        if not isinstance(expression, str) or len(expression) > 200:
            raise ValueError("Enter a mathematical expression of 200 characters or fewer.")
        return {"result": safe_calculate(expression)}
    if name == "document_search":
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > 1000:
            raise ValueError("Enter a search query of 1,000 characters or fewer.")
        if not project_id:
            raise ValueError("Select a project before searching project documents.")
        return {"results": retrieve_context(project_id, query, store)}
    if name == "file_reader":
        document_id = arguments.get("document_id")
        if not isinstance(document_id, str):
            raise ValueError("Choose a document from the project knowledge base.")
        document = store.get_document(project_id, document_id)
        if not document:
            raise ValueError("Document not found in the selected project.")
        return {"name": document["name"], "content": document["content"][:20_000]}
    raise ValueError("This tool is not enabled. Local shell execution and external web search are disabled.")


def safe_calculate(expression: str) -> float | int:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError("The expression is not valid arithmetic.") from exc

    def evaluate(node: ast.AST) -> float | int:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            if abs(node.value) > 1e100:
                raise ValueError("Number is too large.")
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp):
            left, right = evaluate(node.left), evaluate(node.right)
            operations = {
                ast.Add: lambda: left + right,
                ast.Sub: lambda: left - right,
                ast.Mult: lambda: left * right,
                ast.Div: lambda: left / right,
                ast.FloorDiv: lambda: left // right,
                ast.Mod: lambda: left % right,
                ast.Pow: lambda: left ** right,
            }
            operation = operations.get(type(node.op))
            if operation is None:
                raise ValueError("Only basic arithmetic operators are allowed.")
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("Exponent is too large.")
            try:
                result = operation()
            except (ArithmeticError, OverflowError) as exc:
                raise ValueError("The expression cannot be calculated.") from exc
            if isinstance(result, complex) or not math.isfinite(float(result)) or abs(result) > 1e100:
                raise ValueError("The result is outside supported limits.")
            return result
        raise ValueError("Only numbers, parentheses, and basic arithmetic are allowed.")

    return evaluate(tree)


def read_resources() -> dict[str, Any]:
    if os.name == "nt":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_ulong),
                ("memory_load", ctypes.c_ulong),
                ("total_phys", ctypes.c_ulonglong),
                ("avail_phys", ctypes.c_ulonglong),
                ("total_page_file", ctypes.c_ulonglong),
                ("avail_page_file", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("avail_virtual", ctypes.c_ulonglong),
                ("avail_extended_virtual", ctypes.c_ulonglong),
            ]

        memory = MemoryStatus()
        memory.length = ctypes.sizeof(memory)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            raise OSError("Windows could not report system memory.")
        return {
            "ram_total_bytes": memory.total_phys,
            "ram_available_bytes": memory.avail_phys,
            "ram_used_bytes": memory.total_phys - memory.avail_phys,
            "ram_load_percent": memory.memory_load,
            "cpu_percent": None,
            "cpu_note": "CPU sampling is not enabled.",
        }

    try:
        total, available = _read_proc_memory()
    except OSError as exc:
        raise OSError(f"Could not read local system memory: {exc}") from exc
    return {
        "ram_total_bytes": total,
        "ram_available_bytes": available,
        "ram_used_bytes": total - available,
        "ram_load_percent": round((total - available) / total * 100) if total else None,
        "cpu_percent": None,
        "cpu_note": "CPU sampling is not enabled.",
    }


def _read_proc_memory() -> tuple[int, int]:
    values: dict[str, int] = {}
    with open("/proc/meminfo", encoding="ascii") as memory_file:
        for line in memory_file:
            key, raw_value = line.split(":", 1)
            if key in {"MemTotal", "MemAvailable"}:
                values[key] = int(raw_value.split()[0]) * 1024
    return values["MemTotal"], values["MemAvailable"]
