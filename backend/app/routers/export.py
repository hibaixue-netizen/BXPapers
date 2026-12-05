from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse, Response

from ..services import exporters, results

router = APIRouter(prefix="/api/export", tags=["export"])

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.get("/{tid}/md")
def markdown(tid: str):
    if not results.get_results(tid):
        raise HTTPException(404, "任务不存在")
    return PlainTextResponse(
        exporters.build_markdown(tid),
        headers={"Content-Disposition": f'attachment; filename="{tid}.md"'},
    )


@router.get("/{tid}/docx")
def docx(tid: str):
    if not results.get_results(tid):
        raise HTTPException(404, "任务不存在")
    return Response(
        content=exporters.build_docx(tid),
        media_type=_DOCX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{tid}.docx"'},
    )
