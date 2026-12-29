"""Deterministic runtime simulator for parsed Cloud Firestore Security Rules ASTs."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from infra.rules_ast import FirestoreRulesProgram, FunctionDef, MatchBlock


@dataclass(frozen=True)
class SimulatedRequest:
    path: str
    operation: str
    auth_uid: str | None
    request_time_sec: int
    resource_data: dict[str, Any]
    db_documents: dict[str, dict[str, Any]]
    database: str = "(default)"


_INTERP_RE = re.compile(r"\$\(([^)]+)\)")


def _match_pattern(pattern: str, full_path: str) -> dict[str, str] | None:
    pat_parts = [p for p in pattern.strip("/").split("/") if p]
    doc_parts = [p for p in full_path.strip("/").split("/") if p]
    bindings: dict[str, str] = {}
    i = 0
    while i < len(pat_parts):
        seg = pat_parts[i]
        if seg.startswith("{") and seg.endswith("=**}"):
            var_name = seg[1:-4]
            if i >= len(doc_parts):
                return None
            bindings[var_name] = "/".join(doc_parts[i:])
            return bindings
        if i >= len(doc_parts):
            return None
        if seg.startswith("{") and seg.endswith("}"):
            bindings[seg[1:-1]] = doc_parts[i]
        elif seg != doc_parts[i]:
            return None
        i += 1
    if i != len(doc_parts):
        return None
    return bindings


def _resolve_dotted_expr(expr_text: str, env: dict[str, Any]) -> str:
    parts = [p.strip() for p in expr_text.split(".")]
    cur: Any = env.get(parts[0])
    for attr in parts[1:]:
        if not isinstance(cur, dict) or attr not in cur:
            raise KeyError(f"Cannot resolve {expr_text!r}")
        cur = cur[attr]
    if cur is None:
        raise KeyError(f"Null value in path interpolation {expr_text!r}")
    return str(cur)


def _interpolate_doc_path(raw_path: str, env: dict[str, Any]) -> str:
    def repl(match: re.Match[str]) -> str:
        return _resolve_dotted_expr(match.group(1).strip(), env)

    resolved = _INTERP_RE.sub(repl, raw_path)
    return re.sub(r"\s+", "", resolved)


def _eval_node(
    node: Any,
    env: dict[str, Any],
    functions: dict[str, FunctionDef],
    db_documents: dict[str, dict[str, Any]],
) -> Any:
    kind = node[0]
    if kind in ("bool", "null", "str", "num"):
        return node[1]
    if kind == "var":
        name = node[1]
        if name not in env:
            raise KeyError(f"Unbound identifier {name!r}")
        return env[name]
    if kind == "path":
        return _interpolate_doc_path(node[1], env)
    if kind == "attr":
        target = _eval_node(node[1], env, functions, db_documents)
        attr = node[2]
        if not isinstance(target, dict) or attr not in target:
            raise KeyError(f"Missing property {attr!r}")
        return target[attr]
    if kind == "not":
        val = _eval_node(node[1], env, functions, db_documents)
        if not isinstance(val, bool):
            raise TypeError("Logical '!' requires boolean")
        return not val
    if kind == "and":
        left = _eval_node(node[1], env, functions, db_documents)
        if left is False:
            return False
        if not isinstance(left, bool):
            raise TypeError("Logical '&&' requires boolean")
        right = _eval_node(node[2], env, functions, db_documents)
        if not isinstance(right, bool):
            raise TypeError("Logical '&&' requires boolean")
        return right
    if kind == "or":
        left = _eval_node(node[1], env, functions, db_documents)
        if left is True:
            return True
        if not isinstance(left, bool):
            raise TypeError("Logical '||' requires boolean")
        right = _eval_node(node[2], env, functions, db_documents)
        if not isinstance(right, bool):
            raise TypeError("Logical '||' requires boolean")
        return right
    if kind == "in":
        key = _eval_node(node[1], env, functions, db_documents)
        container = _eval_node(node[2], env, functions, db_documents)
        if not isinstance(container, (dict, list, tuple, set)):
            raise TypeError("Right side of 'in' must be map or list")
        return key in container
    if kind == "cmp":
        op, left_node, right_node = node[1], node[2], node[3]
        left = _eval_node(left_node, env, functions, db_documents)
        right = _eval_node(right_node, env, functions, db_documents)
        if op == "==":
            return left == right
        if op == "!=":
            return left != right
        if left is None or right is None or type(left) is not type(right):
            raise TypeError(f"Incomparable types for {op}")
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        if op == ">":
            return left > right
        if op == ">=":
            return left >= right
    if kind == "call":
        fn_name, arg_nodes = node[1], node[2]
        args = [_eval_node(a, env, functions, db_documents) for a in arg_nodes]
        if fn_name == "exists":
            if len(args) != 1 or not isinstance(args[0], str):
                raise TypeError("exists() expects 1 path argument")
            return args[0] in db_documents
        if fn_name == "get":
            if len(args) != 1 or not isinstance(args[0], str):
                raise TypeError("get() expects 1 path argument")
            if args[0] not in db_documents:
                raise KeyError(f"Document not found in get(): {args[0]}")
            return {"data": db_documents[args[0]]}
        if fn_name not in functions:
            raise KeyError(f"Unknown rules function {fn_name!r}")
        fn_def = functions[fn_name]
        if len(args) != len(fn_def.params):
            raise TypeError(f"Arity mismatch on {fn_name}")
        call_env = dict(env)
        for param, arg_val in zip(fn_def.params, args):
            call_env[param] = arg_val
        return _eval_node(fn_def.body, call_env, functions, db_documents)
    raise ValueError(f"Unsupported AST node {node!r}")


def evaluate_firestore_request(program: FirestoreRulesProgram, req: SimulatedRequest) -> str:
    """Evaluate a client Firestore request and return 'ALLOW' or 'DENY'."""
    doc_path = req.path if req.path.startswith("/databases/") else f"/databases/{req.database}/documents{req.path}"
    normalized_db: dict[str, dict[str, Any]] = {}
    for k, v in req.db_documents.items():
        full_k = k if k.startswith("/databases/") else f"/databases/{req.database}/documents{k}"
        normalized_db[full_k] = v

    for match_block in program.matches:
        bindings = _match_pattern(match_block.full_pattern, doc_path)
        if bindings is None:
            continue
        base_env: dict[str, Any] = dict(bindings)
        base_env["request"] = {
            "auth": {"uid": req.auth_uid} if req.auth_uid is not None else None,
            "time": req.request_time_sec,
        }
        base_env["resource"] = {"data": dict(req.resource_data)}
        for allow_rule in match_block.allows:
            if req.operation not in allow_rule.operations:
                continue
            try:
                outcome = _eval_node(allow_rule.condition, base_env, program.functions, normalized_db)
            except (KeyError, TypeError, ValueError):
                outcome = False
            if outcome is True:
                return "ALLOW"
    return "DENY"


def matched_blocks_for_path(program: FirestoreRulesProgram, rel_path: str) -> list[MatchBlock]:
    doc_path = f"/databases/(default)/documents{rel_path}"
    return [m for m in program.matches if _match_pattern(m.full_pattern, doc_path) is not None]
