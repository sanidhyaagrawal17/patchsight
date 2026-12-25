from src.tokenizer import tokenize


def test_tokenizer_escaped_quotes():
    tokens = tokenize(r"name = 'O\'Brien'")
    assert [(t.kind, t.value) for t in tokens] == [
        ("IDENT", "name"),
        ("OP", "="),
        ("STRING", "O'Brien"),
    ]
