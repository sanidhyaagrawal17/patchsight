from dataclasses import dataclass, field


@dataclass
class SessionRecord:
    session_id: str
    user_id: str
    tenant_id: str
    last_active: int
    active_refresh_jti: str
    used_refresh_jtis: set[str] = field(default_factory=set)
    revoked: bool = False


class SessionStore:
    def __init__(self, idle_ttl: int = 3600) -> None:
        self.idle_ttl = idle_ttl
        self._sessions: dict[str, SessionRecord] = {}

    def create(
        self,
        session_id: str,
        user_id: str,
        tenant_id: str,
        *,
        now: int,
        initial_jti: str,
    ) -> SessionRecord:
        rec = SessionRecord(
            session_id=session_id,
            user_id=user_id,
            tenant_id=tenant_id,
            last_active=now,
            active_refresh_jti=initial_jti,
        )
        self._sessions[session_id] = rec
        return rec

    def evict_expired(self, now: int) -> list[str]:
        """Evict sessions whose sliding idle window has elapsed (now - last_active >= idle_ttl)."""
        expired = [
            sid
            for sid, rec in self._sessions.items()
            if rec.revoked or (now - rec.last_active) >= self.idle_ttl
        ]
        for sid in expired:
            del self._sessions[sid]
        return expired

    def touch(self, session_id: str, now: int) -> SessionRecord | None:
        rec = self._sessions.get(session_id)
        if rec is None or rec.revoked:
            return None
        if (now - rec.last_active) >= self.idle_ttl:
            del self._sessions[session_id]
            return None
        rec.last_active = now
        return rec

    def rotate_refresh(self, session_id: str, presented_jti: str, new_jti: str, now: int) -> bool:
        """Rotate refresh token; revoke entire session on reuse of an already-rotated token."""
        rec = self._sessions.get(session_id)
        if rec is None or rec.revoked:
            return False
        if presented_jti in rec.used_refresh_jtis:
            rec.revoked = True
            return False
        if presented_jti != rec.active_refresh_jti:
            rec.revoked = True
            return False
        rec.used_refresh_jtis.add(presented_jti)
        rec.active_refresh_jti = new_jti
        rec.last_active = now
        return True
