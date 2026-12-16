"""Checks the Python snippets of the docs against the SDK. Used by packages/sdk-js/tests/docs-snippets.test.js.

Reads a JSON list of {"id", "code"} from the file named in argv[1] and prints a JSON list of problems:
  - the snippet does not compile (after dropping IPython `!cmd` and `%magic` lines, which a notebook cell may hold);
  - `from apidly import NAME` names something the package does not export;
  - a call or attribute chain starting at a `Client` / `AsyncClient` variable names a resource or method that does
    not exist, or passes arguments its signature does not accept (checked with `inspect.signature(...).bind`).
Run: python3 check_docs_snippets.py snippets.json (it puts packages/sdk-python on sys.path itself)
"""

from __future__ import annotations

import ast
import inspect
import json
import sys
from typing import Any

import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import apidly  # noqa: E402

CLIENT_TYPES = {"Client": apidly.Client, "AsyncClient": apidly.AsyncClient}


def strip_magics(code: str) -> str:
    return "\n".join(
        "" if line.lstrip().startswith(("!", "%")) else line
        for line in code.split("\n")
    )


def parse(code: str, name: str) -> ast.AST | str:
    """The syntax tree, or the compile error. Top-level `await` is fine, and so is a fragment that `return`s."""
    flags = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT
    try:
        compile(code, name, "exec", flags=flags, dont_inherit=True)
        return ast.parse(code)
    except SyntaxError as e:
        first = e
    wrapped = "async def _snippet():\n" + "\n".join(
        "    " + line for line in code.split("\n")
    )
    try:
        compile(wrapped, name, "exec", dont_inherit=True)
        return ast.parse(wrapped)
    except SyntaxError:
        return f"does not compile: {first.msg} (line {first.lineno})"


def chain(node: ast.AST) -> tuple[str, list[str]] | None:
    """`a.b.c` as ("a", ["b", "c"]); None when the base is not a plain name."""
    names: list[str] = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return node.id, list(reversed(names))
    return None


def client_vars(tree: ast.AST) -> dict[str, Any]:
    """Names bound to Client(...) / AsyncClient(...) in the snippet (default: `client` is a Client)."""
    found: dict[str, Any] = {}
    for node in ast.walk(tree):
        pairs: list[tuple[ast.AST | None, ast.AST]] = []
        if isinstance(node, ast.Assign):
            pairs = [(t, node.value) for t in node.targets]
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            pairs = [(i.optional_vars, i.context_expr) for i in node.items]
        for target, value in pairs:
            if isinstance(target, ast.Name) and isinstance(value, ast.Call):
                fn = value.func
                name = (
                    fn.id
                    if isinstance(fn, ast.Name)
                    else fn.attr
                    if isinstance(fn, ast.Attribute)
                    else ""
                )
                if name in CLIENT_TYPES:
                    found[target.id] = name
    return found


def assigned_names(tree: ast.AST) -> set[str]:
    """Names the snippet binds itself (so a `client` made by another library is not taken for ours)."""
    return {
        n.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }


def make(kind: str) -> Any:
    return CLIENT_TYPES[kind](api_key="apc_live_docs_check")


def resolve(obj: Any, names: list[str]) -> tuple[Any, str | None]:
    for i, n in enumerate(names):
        if not hasattr(obj, n):
            return None, ".".join(names[: i + 1])
        obj = getattr(obj, n)
    return obj, None


def check_call(call: ast.Call, target: Any) -> str | None:
    if any(isinstance(a, ast.Starred) for a in call.args) or any(
        k.arg is None for k in call.keywords
    ):
        return None
    if not callable(target):
        return "is not callable"
    try:
        sig = inspect.signature(target)
    except (TypeError, ValueError):
        return None
    try:
        sig.bind(
            *[None] * len(call.args), **{k.arg: None for k in call.keywords if k.arg}
        )
    except TypeError as e:
        return str(e)
    return None


def check(snippet: dict[str, str]) -> list[str]:
    code = strip_magics(snippet["code"])
    tree = parse(code, snippet["id"])
    if isinstance(tree, str):
        return [tree]
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "apidly":
            for a in node.names:
                if not hasattr(apidly, a.name):
                    problems.append(
                        f"`from apidly import {a.name}`: apidly exports no such name"
                    )
    bound = client_vars(tree)
    if "client" not in assigned_names(tree):
        bound.setdefault("client", "Client")
    instances: dict[str, Any] = {}
    called: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called.add(id(node.func))
    for node in ast.walk(tree):
        call = node if isinstance(node, ast.Call) else None
        expr = call.func if call else node
        if not isinstance(expr, ast.Attribute) or (not call and id(expr) in called):
            continue
        c = chain(expr)
        if not c or c[0] not in bound:
            continue
        root, names = c
        inst = instances.setdefault(bound[root], make(bound[root]))
        target, missing = resolve(inst, names)
        text = f"{root}." + ".".join(names)
        if missing:
            problems.append(f"`{text}`: the {bound[root]} has no `{missing}`")
        elif call:
            err = check_call(call, target)
            if err:
                problems.append(f"`{text}(...)`: {err}")
    return problems


def main() -> None:
    with open(sys.argv[1], encoding="utf-8") as f:
        snippets = json.load(f)
    out = []
    for s in snippets:
        for p in check(s):
            out.append({"id": s["id"], "problem": p})
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
