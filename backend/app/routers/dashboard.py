from __future__ import annotations

from fastapi import APIRouter

from ..services.results import dashboard as _dashboard

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def dashboard(n: int = 3):
    return _dashboard(n)
