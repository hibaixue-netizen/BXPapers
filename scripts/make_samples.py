"""Generate synthetic text-layer PDF samples for the MVP self-test / demo.

Designed so that limitation / under-explored / transfer sentences share enough
tokens across documents to cluster into coverage>=2 (valid, non-inference) gaps,
while a Chinese document contributes single-source (inference) gaps.

Run:  uv run python scripts/make_samples.py
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"

_CJK_TTF = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
]
CJK_FONT = "CJK"
_ok = False
for _p in _CJK_TTF:
    if Path(_p).exists():
        pdfmetrics.registerFont(TTFont(CJK_FONT, _p))
        _ok = True
        break
if not _ok:
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    CJK_FONT = "STSong-Light"

DOC1_TITLE = "Transfer Learning for Low-Resource Cross-Lingual NLP"
DOC1 = [
    "Abstract. This paper studies transfer learning for low resource languages.",
    "Method. We fine tune a multilingual encoder with a light adapter.",
    "Cross-lingual transfer under zero-shot settings is under-explored.",
    "Dataset. We evaluate on the XNLI benchmark and a small in house corpus.",
    "A key limitation is that models degrade when domains differ.",
    "Conclusion. The adapter is competitive while training far fewer parameters.",
    "The method has not been applied to edge deployment yet.",
]

DOC2_TITLE = "Cross-Lingual Adaptation with Pretrained Multilingual Models"
DOC2 = [
    "Abstract. We revisit cross lingual adaptation and compare adaptation strategies.",
    "Method. Our approach combines task heads with a shared multilingual backbone.",
    "Cross-lingual transfer in zero-shot settings is under-explored.",
    "Dataset. Experiments use the XNLI benchmark and a multilingual corpus we collected.",
    "A major limitation is that models degrade when domains differ.",
    "Conclusion. Shared backbone adaptation is stable across languages.",
    "The method has not been applied to edge deployment often.",
]

DOC3_TITLE = "低资源场景下的迁移学习方法研究"
DOC3 = [
    "摘要。本文研究低资源场景下的迁移学习方法，关注标注稀少条件下的适配效果。",
    "方法。采用轻量适配器对多语言模型微调，并冻结大部分参数。",
    "现有迁移学习方法在低资源场景下仍存在明显不足，跨域迁移的鲁棒性尚未得到充分研究。",
    "数据。使用公开多语言基准数据集与自建小语料评测。",
    "此外，模型在源域与目标域分布不一致时往往出现掉点，这一瓶颈限制了实际部署。",
    "结论。所提方法在减少训练参数的同时保持较好精度。",
    "展望。后续将扩展到更多语言并改进工程实现。",
]


def _write(path: Path, title: str, paras: list[str], cjk: bool) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    _, h = letter
    body = CJK_FONT if cjk else "Helvetica"
    head = CJK_FONT if cjk else "Helvetica-Bold"
    lh = 16 if cjk else 14
    y = h - 70
    c.setFont(head, 14)
    c.drawString(60, y, title)
    y -= 28
    c.setFont(body, 10.5 if cjk else 10)
    for para in paras:
        if y < 60:
            c.showPage()
            c.setFont(body, 10.5 if cjk else 10)
            y = h - 70
        c.drawString(60, y, para)
        y -= lh + 8
    c.save()


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("sample_en_1.pdf", DOC1_TITLE, DOC1, False),
        ("sample_en_2.pdf", DOC2_TITLE, DOC2, False),
        ("sample_zh_1.pdf", DOC3_TITLE, DOC3, True),
    ]
    for name, title, paras, cjk in jobs:
        out = SAMPLES_DIR / name
        _write(out, title, paras, cjk)
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
