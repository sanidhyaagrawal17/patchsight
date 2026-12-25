from src.ratelimit_mw import get_header


def test_header_lookup_case_insensitive():
    headers = {"x-request-id": "abc", "Authorization": "Bearer tok"}
    assert get_header(headers, "authorization") == "Bearer tok"
    assert get_header(headers, "X-REQUEST-ID") == "abc"
    assert get_header(headers, "missing") is None
