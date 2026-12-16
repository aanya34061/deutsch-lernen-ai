from datetime import datetime, timezone
from typing import Literal

PolicyVersion = Literal["2026-12-16.preview.1"]


def acceptance(version: PolicyVersion, purpose: str) -> dict:
    return {"version": version, "purpose": purpose, "accepted_at": datetime.now(timezone.utc)}
