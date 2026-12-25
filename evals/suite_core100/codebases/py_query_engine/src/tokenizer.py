from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    kind: str
    value: str


def tokenize(expr: str) -> list[Token]:
    """Tokenize filter expressions with single-quoted strings supporting backslash escapes."""
    tokens: list[Token] = []
    i = 0
    n = len(expr)

    while i < n:
        ch = expr[i]
        if ch.isspace():
            i += 1
            continue
        if ch in "()":
            tokens.append(Token(ch, ch))
            i += 1
            continue
        if ch == "'":
            i += 1
            buf: list[str] = []
            closed = False
            while i < n:
                c = expr[i]
                if c == "\\" and i + 1 < n:
                    buf.append(expr[i + 1])
                    i += 2
                    continue
                if c == "'":
                    closed = True
                    i += 1
                    break
                buf.append(c)
                i += 1
            if not closed:
                raise ValueError("Unterminated string literal")
            tokens.append(Token("STRING", "".join(buf)))
            continue
        if expr[i : i + 2] in ("==", "!=", "<=", ">="):
            tokens.append(Token("OP", expr[i : i + 2]))
            i += 2
            continue
        if ch in "=<>":
            tokens.append(Token("OP", ch))
            i += 1
            continue
        if ch.isdigit() or (ch == "-" and i + 1 < n and expr[i + 1].isdigit()):
            start = i
            i += 1
            while i < n and (expr[i].isdigit() or expr[i] == "."):
                i += 1
            tokens.append(Token("NUMBER", expr[start:i]))
            continue
        if ch.isalpha() or ch == "_":
            start = i
            i += 1
            while i < n and (expr[i].isalnum() or expr[i] in "_."):
                i += 1
            word = expr[start:i]
            upper = word.upper()
            if upper in ("AND", "OR", "NOT", "IS", "NULL"):
                tokens.append(Token(upper, upper))
            else:
                tokens.append(Token("IDENT", word))
            continue
        raise ValueError(f"Unexpected character: {ch!r}")

    return tokens
