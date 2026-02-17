"""
plugin_sandbox.py — AI가 생성하는 플러그인 코드의 안전성 검증
• AST 파싱으로 위험한 노드(import os, subprocess, exec, eval 등) 차단
• 허용된 모듈만 import 가능
• 통과한 코드만 plugins/ 디렉토리에 저장
"""
import ast

ALLOWED_IMPORTS = {
    "math", "random", "datetime", "time", "json", "re",
    "collections", "itertools", "functools", "typing",
    "asyncio", "os.path",
}

FORBIDDEN_CALLS = {
    "exec", "eval", "compile", "__import__",
    "subprocess", "os.system", "os.popen",
    "open",
    "exit", "quit",
}

FORBIDDEN_ATTRS = {
    "__subclasses__", "__bases__", "__globals__",
    "__code__", "__builtins__",
}

MAX_PLUGIN_LINES = 500


class SafetyError(Exception):
    pass


def validate_plugin_code(code: str) -> tuple[bool, str]:
    """
    AI가 생성한 코드의 안전성을 검증.
    Returns: (is_safe, message)
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"구문 오류: {e}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mod = alias.name.split(".")[0]
                if mod not in ALLOWED_IMPORTS and alias.name not in ALLOWED_IMPORTS:
                    return False, f"금지된 import: {alias.name}"

        if isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            full = node.module or ""
            if mod not in ALLOWED_IMPORTS and full not in ALLOWED_IMPORTS:
                return False, f"금지된 import: {node.module}"

        if isinstance(node, ast.Call):
            func = node.func
            name = ""
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
                if isinstance(func.value, ast.Name):
                    name = f"{func.value.id}.{func.attr}"

            if name in FORBIDDEN_CALLS:
                return False, f"금지된 함수 호출: {name}"

        if isinstance(node, ast.Attribute):
            if node.attr in FORBIDDEN_ATTRS:
                return False, f"금지된 속성 접근: {node.attr}"

    if code.count("\n") > MAX_PLUGIN_LINES:
        return False, f"코드가 너무 깁니다 (최대 {MAX_PLUGIN_LINES}줄)"

    return True, "안전한 코드입니다"
