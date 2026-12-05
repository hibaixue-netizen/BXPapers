from __future__ import annotations

from pydantic import BaseModel


class CategoryIn(BaseModel):
    name: str
    parent_id: str | None = None


class MetaIn(BaseModel):
    category_id: str
    text: str


class RunIn(BaseModel):
    category_id: str


class ReviewIn(BaseModel):
    target_type: str  # gap | topic
    target_id: str
    decision: str  # 有效 | 无效 | 存疑
    score: int = 0
    comment: str = ""
