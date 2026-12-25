from src.app import fetch_tenant_records
from src.tokens import sign_token


def test_tenant_isolation_scope_enforced():
    tok = sign_token({"sub": "u1", "tenant": "tenant-a", "exp": 9999}, "secret")
    records = [
        {"id": 1, "tenant_id": "tenant-a", "val": "a1"},
        {"id": 2, "tenant_id": "tenant-b", "val": "b1"},
    ]
    res = fetch_tenant_records({"authorization": f"Bearer {tok}"}, "secret", records, now=100)
    assert res == [{"id": 1, "tenant_id": "tenant-a", "val": "a1"}]
