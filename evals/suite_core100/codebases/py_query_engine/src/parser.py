from typing import Any

from src.tokenizer import Token, tokenize


class Parser:
    """Recursive-descent parser where AND binds tighter than OR."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _consume(self, expected: str | None = None) -> Token:
        tok = self._peek()
        if tok is None:
            raise ValueError("Unexpected end of expression")
        if expected is not None and tok.kind != expected:
            raise ValueError(f"Expected {expected}, got {tok.kind}")
        self.pos += 1
        return tok

    def parse(self) -> Any:
        node = self._parse_or()
        if self._peek() is not None:
            raise ValueError(f"Unexpected token: {self._peek()}")
        return node

    def _parse_or(self) -> Any:
        node = self._parse_and()
        while (tok := self._peek()) is not None and tok.kind == "OR":
            self._consume("OR")
            right = self._parse_and()
            node = ("OR", node, right)
        return node

    def _parse_and(self) -> Any:
        node = self._parse_primary()
        while (tok := self._peek()) is not None and tok.kind == "AND":
            self._consume("AND")
            right = self._parse_primary()
            node = ("AND", node, right)
        return node

    def _parse_primary(self) -> Any:
        tok = self._peek()
        if tok is None:
            raise ValueError("Unexpected end of expression")
        if tok.kind == "(":
            self._consume("(")
            node = self._parse_or()
            self._consume(")")
            return node
        ident = self._consume("IDENT").value
        nxt = self._peek()
        if nxt is not None and nxt.kind == "IS":
            self._consume("IS")
            if self._peek() is not None and self._peek().kind == "NOT":
                self._consume("NOT")
                self._consume("NULL")
                return ("CMP", ident, "IS_NOT_NULL", None)
            self._consume("NULL")
            return ("CMP", ident, "IS_NULL", None)
        op = self._consume("OP").value
        val_tok = self._consume()
        if val_tok.kind == "STRING":
            val: Any = val_tok.value
        elif val_tok.kind == "NUMBER":
            val = float(val_tok.value) if "." in val_tok.value else int(val_tok.value)
        elif val_tok.kind == "NULL":
            val = None
        else:
            raise ValueError(f"Unexpected literal token: {val_tok}")
        return ("CMP", ident, op, val)


def parse_expression(expr: str) -> Any:
    return Parser(tokenize(expr)).parse()
