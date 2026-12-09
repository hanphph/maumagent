"""data/maum_guide.txt → data/maum_guide.pdf (가상 RAG 문서 생성용 보조 스크립트).
문서를 고치면 이 스크립트를 다시 실행한다. Windows 맑은 고딕 글꼴을 사용함.
"""
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parent.parent
SRC, DST = ROOT / "data/maum_guide.txt", ROOT / "data/maum_guide.pdf"

pdfmetrics.registerFont(TTFont("Malgun", "C:/Windows/Fonts/malgun.ttf"))
pdfmetrics.registerFont(TTFont("MalgunBd", "C:/Windows/Fonts/malgunbd.ttf"))
title = ParagraphStyle("t", fontName="MalgunBd", fontSize=15, leading=22, spaceAfter=6)
head = ParagraphStyle("h", fontName="MalgunBd", fontSize=12, leading=18, spaceBefore=10, spaceAfter=4)
body = ParagraphStyle("b", fontName="Malgun", fontSize=10.5, leading=16, spaceAfter=5)

lines = [l.strip() for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
story = [Paragraph(lines[0], title)]
for line in lines[1:]:
    style = head if line.startswith("제") and "장 " in line[:5] else body
    story.append(Paragraph(line.replace("&", "&amp;").replace("<", "&lt;"), style))
story.append(Spacer(1, 6))
SimpleDocTemplate(str(DST), pagesize=A4, leftMargin=56, rightMargin=56, topMargin=56, bottomMargin=56,
                  title="한빛대학교 학생상담센터 이용 및 위기 대응 안내(가상)").build(story)
print("written", DST)
