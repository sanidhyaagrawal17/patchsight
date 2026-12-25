from src.sessions import SessionStore


def test_sliding_window_session_eviction():
    store = SessionStore(idle_ttl=100)
    store.create("s1", "u1", "t1", now=0, initial_jti="j1")
    store.create("s2", "u2", "t1", now=0, initial_jti="j2")
    # Touch s1 at t=80 -> expires at t=180
    assert store.touch("s1", now=80) is not None
    # At t=100: s2 reached idle_ttl (100 - 0 >= 100) and MUST be evicted; s1 stays alive
    evicted = store.evict_expired(now=100)
    assert evicted == ["s2"]
    assert store.touch("s1", now=120) is not None
