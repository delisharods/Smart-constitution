from __future__ import annotations
# app/audit.py — append-only audit trail of admin actions
from datetime import datetime


async def audit(db, admin: dict, action: str, target_type: str = "", target_id: str = "", details: dict | None = None):
    """Record who did what. Never raises: auditing must not break the action itself."""
    try:
        await db.audit_logs.insert_one({
            "ts": datetime.utcnow(),
            "admin": admin.get("email", "unknown"),
            "admin_role": admin.get("admin_role", "super_admin"),
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id),
            "details": details or {},
        })
    except Exception as exc:  # pragma: no cover
        print(f"[audit] failed to write log: {exc}")
