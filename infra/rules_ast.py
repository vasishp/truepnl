"""Dependency-free AST parser and evaluator for Cloud Firestore Security Rules v2."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


class RulesSyntaxError(ValueError):
    """Raised when firestore.rules fails lexical or syntactic parsing."""


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    pos: int


@dataclass(frozen=True)
class AllowRule:
    operations: tuple[str, ...]
    condition: Any


@dataclass(frozen=True)
class MatchBlock:
    full_pattern: str
    allows: tuple[AllowRule, ...]


@dataclass(frozen=True)
class FunctionDef:
    name: str
    params: tuple[str, ...]
    body: Any


@dataclass(frozen=True)
class FirestoreRulesProgram:
    version: str
    functions: dict[str, FunctionDef]
    matches: tuple[MatchBlock, ...]


_TOKEN_SPEC = re.compile(
    r"""
    (?P<WS>\s+)
  | (?P<COMMENT>//[^\n]*)
  | (?P<OP>==|!=|<=|>=|&&|\|\|)
  | (?P<STR>'[^']*'|"[^"]*")
  | (?P<NUM>\d+)
  | (?P<PUNCT>[{}().,;:<>=!/$*\[\]-])
  | (?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)
    """,
    re.VERBOSE,
)


def tokenize_rules(source: str) -> list[Token]:
    tokens: list[Token] = []
    idx = 0
    while idx < len(source):
        m = _TOKEN_SPEC.match(source, idx)
        if m is None:
            raise RulesSyntaxError(f"Unexpected character at offset {idx}: {source[idx:idx+20]!r}")
        kind = m.lastgroup or "UNKNOWN"
        val = m.group()
        if kind not in ("WS", "COMMENT"):
            tokens.append(Token(kind=kind, value=val, pos=idx))
        idx = m.end()
    tokens.append(Token(kind="EOF", value="", pos=len(source)))
    return tokens


class _Parser:
    def __init__(self, source: str) -> None:
        self.source = source
        self.tokens = tokenize_rules(source)
        self.idx = 0

    def peek(self, offset: int = 0) -> Token:
        pos = min(self.idx + offset, len(self.tokens) - 1)
        return self.tokens[pos]

    def consume(self, expected_val: str | None = None, expected_kind: str | None = None) -> Token:
        tok = self.peek()
        if expected_val is not None and tok.value != expected_val:
            raise RulesSyntaxError(f"Expected {expected_val!r} at {tok.pos}, got {tok.value!r}")
        if expected_kind is not None and tok.kind != expected_kind:
            raise RulesSyntaxError(f"Expected {expected_kind} at {tok.pos}, got {tok.kind} ({tok.value!r})")
        self.idx += 1
        return tok

    def parse_program(self) -> FirestoreRulesProgram:
        self.consume("rules_version")
        self.consume("=")
        ver_tok = self.consume(expected_kind="STR")
        version = ver_tok.value[1:-1]
        self.consume(";")
        self.consume("service")
        self.consume("cloud")
        self.consume(".")
        self.consume("firestore")
        self.consume("{")

        functions: dict[str, FunctionDef] = {}
        matches: list[MatchBlock] = []
        while self.peek().value != "}":
            if self.peek().value == "match":
                self._parse_match_into("", functions, matches)
            elif self.peek().value == "function":
                fn = self._parse_function()
                functions[fn.name] = fn
            else:
                raise RulesSyntaxError(f"Unexpected token {self.peek().value!r} in service body")
        self.consume("}")
        self.consume(expected_kind="EOF")
        return FirestoreRulesProgram(version=version, functions=functions, matches=tuple(matches))

    def _read_raw_until_brace(self) -> str:
        start_tok = self.peek()
        while True:
            cur = self.peek()
            if cur.kind == "EOF":
                raise RulesSyntaxError("Unterminated match header")
            if cur.value == "{":
                # A wildcard segment is '{ident}' or '{ident=**}', whereas the match body '{'
                # is followed by 'function', 'allow', 'match', or '}'.
                nxt = self.peek(1).value
                after_nxt = self.peek(2).value
                if nxt in ("function", "allow", "match", "}"):
                    break
                if after_nxt == "}" or (after_nxt == "=" and self.peek(5).value == "}"):
                    while self.peek().value != "}":
                        if self.peek().kind == "EOF":
                            raise RulesSyntaxError("Unterminated wildcard segment in match path")
                        self.idx += 1
                    self.idx += 1  # consume wildcard closing '}'
                    continue
                break
            self.idx += 1
        end_tok = self.peek()
        return re.sub(r"\s+", "", self.source[start_tok.pos : end_tok.pos])

    def _parse_match_into(
        self,
        parent_prefix: str,
        functions: dict[str, FunctionDef],
        matches: list[MatchBlock],
    ) -> None:
        self.consume("match")
        raw_path = self._read_raw_until_brace()
        if not raw_path.startswith("/"):
            raise RulesSyntaxError(f"Match path must start with '/': {raw_path!r}")
        full_pattern = f"{parent_prefix}{raw_path}"
        self.consume("{")

        allows: list[AllowRule] = []
        while self.peek().value != "}":
            cur = self.peek().value
            if cur == "function":
                fn = self._parse_function()
                functions[fn.name] = fn
            elif cur == "allow":
                allows.append(self._parse_allow())
            elif cur == "match":
                self._parse_match_into(full_pattern, functions, matches)
            else:
                raise RulesSyntaxError(f"Unexpected token {cur!r} inside match {full_pattern}")
        self.consume("}")
        if allows:
            matches.append(MatchBlock(full_pattern=full_pattern, allows=tuple(allows)))

    def _parse_function(self) -> FunctionDef:
        self.consume("function")
        name = self.consume(expected_kind="IDENT").value
        self.consume("(")
        params: list[str] = []
        if self.peek().value != ")":
            params.append(self.consume(expected_kind="IDENT").value)
            while self.peek().value == ",":
                self.consume(",")
                params.append(self.consume(expected_kind="IDENT").value)
        self.consume(")")
        self.consume("{")
        self.consume("return")
        expr = self._parse_or()
        self.consume(";")
        self.consume("}")
        return FunctionDef(name=name, params=tuple(params), body=expr)

    def _parse_allow(self) -> AllowRule:
        self.consume("allow")
        ops: list[str] = [self.consume(expected_kind="IDENT").value]
        while self.peek().value == ",":
            self.consume(",")
            ops.append(self.consume(expected_kind="IDENT").value)
        if self.peek().value == ":":
            self.consume(":")
            self.consume("if")
            cond = self._parse_or()
        else:
            cond = ("bool", True)
        self.consume(";")
        return AllowRule(operations=tuple(_expand_ops(ops)), condition=cond)

    def _parse_or(self) -> Any:
        left = self._parse_and()
        while self.peek().value == "||":
            self.consume("||")
            right = self._parse_and()
            left = ("or", left, right)
        return left

    def _parse_and(self) -> Any:
        left = self._parse_not()
        while self.peek().value == "&&":
            self.consume("&&")
            right = self._parse_not()
            left = ("and", left, right)
        return left

    def _parse_not(self) -> Any:
        if self.peek().value == "!":
            self.consume("!")
            return ("not", self._parse_not())
        return self._parse_compare()

    def _parse_compare(self) -> Any:
        left = self._parse_postfix()
        if self.peek().value == "in":
            self.consume("in")
            right = self._parse_postfix()
            return ("in", left, right)
        if self.peek().value in ("==", "!=", "<", "<=", ">", ">="):
            op = self.consume().value
            right = self._parse_postfix()
            return ("cmp", op, left, right)
        return left

    def _parse_postfix(self) -> Any:
        node = self._parse_primary()
        while self.peek().value == ".":
            self.consume(".")
            attr = self.consume(expected_kind="IDENT").value
            node = ("attr", node, attr)
        return node

    def _parse_primary(self) -> Any:
        tok = self.peek()
        if tok.value == "(":
            self.consume("(")
            inner = self._parse_or()
            self.consume(")")
            return inner
        if tok.value == "/":
            return self._parse_doc_path_literal()
        if tok.kind == "STR":
            self.consume()
            return ("str", tok.value[1:-1])
        if tok.kind == "NUM":
            self.consume()
            return ("num", int(tok.value))
        if tok.kind == "IDENT":
            ident = self.consume().value
            if ident == "true":
                return ("bool", True)
            if ident == "false":
                return ("bool", False)
            if ident == "null":
                return ("null", None)
            if self.peek().value == "(":
                self.consume("(")
                args: list[Any] = []
                if self.peek().value != ")":
                    args.append(self._parse_or())
                    while self.peek().value == ",":
                        self.consume(",")
                        args.append(self._parse_or())
                self.consume(")")
                return ("call", ident, tuple(args))
            return ("var", ident)
        raise RulesSyntaxError(f"Unexpected primary token {tok.value!r} at {tok.pos}")

    def _parse_doc_path_literal(self) -> Any:
        start_pos = self.peek().pos
        depth = 0
        while True:
            cur = self.peek()
            if cur.kind == "EOF":
                raise RulesSyntaxError("Unterminated path literal")
            if cur.value == "(":
                depth += 1
                self.idx += 1
            elif cur.value == ")":
                if depth == 0:
                    break
                depth -= 1
                self.idx += 1
            elif cur.value in (",", ";") and depth == 0:
                break
            else:
                self.idx += 1
        end_pos = self.peek().pos
        raw_lit = self.source[start_pos:end_pos].strip()
        return ("path", raw_lit)


def _expand_ops(ops: list[str]) -> list[str]:
    expanded: list[str] = []
    for op in ops:
        if op == "read":
            expanded.extend(["read", "get", "list"])
        elif op == "write":
            expanded.extend(["write", "create", "update", "delete"])
        else:
            expanded.append(op)
    return list(dict.fromkeys(expanded))


def parse_firestore_rules(source: str) -> FirestoreRulesProgram:
    return _Parser(source).parse_program()
