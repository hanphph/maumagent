"""보고서 그림 1용 세로형(1단 폭) 전체 시스템 구성도. 원 안 번호 = 엣지 실행 순서.
사용: python tools/make_diagram_v.py 출력.png
"""
import math
import sys
from PIL import Image, ImageDraw, ImageFont

W, H = 972, 1205
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
F, FB = "C:/Windows/Fonts/malgun.ttf", "C:/Windows/Fonts/malgunbd.ttf"
f = lambda sz, b=False: ImageFont.truetype(FB if b else F, sz)

BLUE, BLUEF = (21, 101, 230), (230, 242, 255)
RED, REDF = (215, 30, 40), (253, 228, 232)
GREEN, GREENF = (20, 150, 70), (236, 248, 238)
DARK, GRAY = (52, 62, 74), (90, 90, 90)


def text_c(cx, y, s, font, color=(0, 0, 0)):
    d.text((cx - d.textlength(s, font=font) / 2, y), s, font=font, fill=color)


def node(x0, y0, x1, y1, title, lines, outline, fill, tsz=32, lsz=24):
    d.rounded_rectangle([x0, y0, x1, y1], 14, outline=outline, fill=fill, width=5)
    total = tsz + 12 + (lsz + 8) * len(lines)
    y = (y0 + y1) / 2 - total / 2 - 4
    text_c((x0 + x1) / 2, y, title, f(tsz, True))
    for i, l in enumerate(lines):
        text_c((x0 + x1) / 2, y + tsz + 12 + (lsz + 8) * i, l, f(lsz), (60, 60, 60))


def term(x0, y0, x1, y1, s):
    d.rounded_rectangle([x0, y0, x1, y1], 12, fill=DARK)
    text_c((x0 + x1) / 2, (y0 + y1) / 2 - 18, s, f(26, True), (255, 255, 255))


def head(p0, p1, color):
    a = math.atan2(p1[1] - p0[1], p1[0] - p0[0]); L = 20
    d.polygon([p1, (p1[0] - L * math.cos(a - 0.45), p1[1] - L * math.sin(a - 0.45)),
               (p1[0] - L * math.cos(a + 0.45), p1[1] - L * math.sin(a + 0.45))], fill=color)


def arrow(pts, color=GRAY, w=5, both=False):
    d.line(pts, fill=color, width=w, joint="curve")
    head(pts[-2], pts[-1], color)
    if both:
        head(pts[1], pts[0], color)


def badge(cx, cy, n, color=(0, 0, 0)):
    r = 19
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="white", outline=color, width=4)
    text_c(cx, cy - 18, str(n), f(26, True), color)


DY = 160  # check_id 단계만큼 아래 요소를 내림
PURPLE, PURPLEF = (120, 60, 170), (244, 236, 252)

# ① START → analyze
term(240, 12, 400, 66, "START")
arrow([(320, 66), (320, 112)]); badge(290, 89, 1)
node(140, 112, 500, 236, "analyze", ["감정·위험도·의도 분석", "+ 키워드 안전망"], BLUE, BLUEF)

# ② 위험도 높음 → handoff → ③ END
arrow([(500, 174), (618, 174)], RED); badge(559, 205, 2, RED)
d.text((522, 132), "높음", font=f(22, True), fill=RED)
node(618, 104, 940, 244, "handoff", ["고정 위기 안내", "notify_counselor(모사)"], RED, REDF, tsz=30, lsz=23)
arrow([(779, 244), (779, 290)], RED); badge(812, 267, 3, RED)
term(709, 290, 849, 340, "END")

# ④ 낮음·중간 → check_id
arrow([(320, 236), (320, 292)], BLUE); badge(290, 264, 4, BLUE)
d.text((334, 246), "낮음·중간", font=f(22, True), fill=BLUE)
node(140, 292, 500, 400, "check_id", ["학번이 있으면 코드가 MCP 확인"], PURPLE, PURPLEF, tsz=28, lsz=22)

# ⑤ 정상·학번 없음 → research
arrow([(320, 400), (320, 300 + DY)], BLUE); badge(290, 430, 5, BLUE)
d.text((334, 412), "정상·학번 없음", font=f(22, True), fill=BLUE)
d.rounded_rectangle([18, 300 + DY, 622, 662 + DY], 18, outline=GREEN, fill=GREENF, width=5)
d.text((36, 308 + DY), "research 노드 = 감독-워커", font=f(25, True), fill=GREEN)
node(190, 352 + DY, 450, 448 + DY, "model (감독)", ["워커 선택·결과 종합"], BLUE, BLUEF, tsz=28, lsz=22)
arrow([(250, 448 + DY), (250, 476 + DY), (172, 476 + DY), (172, 506 + DY)], both=True, w=4)
arrow([(390, 448 + DY), (390, 476 + DY), (467, 476 + DY), (467, 506 + DY)], both=True, w=4)
node(36, 506 + DY, 308, 640 + DY, "문서 워커", ["ask_guide_agent", "→ search_guide"], DARK, (255, 255, 255), tsz=28, lsz=22)
node(332, 506 + DY, 604, 640 + DY, "시스템 워커", ["ask_center_agent", "→ 조회 도구 3개"], DARK, (255, 255, 255), tsz=28, lsz=22)

# ⑥ RAG, ⑦ MCP
arrow([(172, 640 + DY), (172, 722 + DY)]); badge(140, 690 + DY, 6)
d.text((186, 672 + DY), "RAG 검색", font=f(21), fill=GRAY)
d.rounded_rectangle([24, 722 + DY, 316, 812 + DY], 12, outline=(110, 110, 110), fill="white", width=4)
text_c(170, 734 + DY, "벡터 저장소", f(24, True)); text_c(170, 770 + DY, "maum_guide.pdf 18개 조항", f(21))
arrow([(467, 640 + DY), (467, 722 + DY)]); badge(435, 690 + DY, 7)
d.text((481, 672 + DY), "MCP(stdio)", font=f(21), fill=GRAY)
d.rounded_rectangle([326, 722 + DY, 618, 812 + DY], 12, outline=RED, fill=REDF, width=4)
text_c(472, 734 + DY, "MCP 서버", f(24, True)); text_c(472, 770 + DY, "center_db.json(가상 데이터)", f(21))

# ⑧ research → write, ⑨ 학번 오류 → write (조사 생략)
WY0, WY1 = 420 + DY, 560 + DY
node(662, WY0, 920, WY1, "write", ["facts + style", "(+109 / 학번 확인)"], BLUE, BLUEF, tsz=30, lsz=22)
arrow([(622, 520 + DY), (662, 520 + DY)]); badge(642, 490 + DY, 8)
arrow([(500, 346), (640, 346), (640, 450 + DY), (662, 450 + DY)], PURPLE, w=4); badge(570, 346, 9, PURPLE)
d.text((518, 362), "학번 오류", font=f(21, True), fill=PURPLE)
d.text((518, 388), "(조사 생략)", font=f(19), fill=PURPLE)

# ⑩ 예약 → approve, ⑪ END, ⑫ 승인 생략
arrow([(791, WY1), (791, 620 + DY)], RED); badge(758, 590 + DY, 10, RED)
d.text((808, 576 + DY), "예약", font=f(22, True), fill=RED)
node(662, 620 + DY, 920, 722 + DY, "approve", ["interrupt() 승인"], RED, REDF, tsz=30, lsz=23)
arrow([(791, 722 + DY), (791, 762 + DY)], RED); badge(758, 742 + DY, 11, RED)
term(721, 762 + DY, 861, 812 + DY, "END")
arrow([(920, 490 + DY), (946, 490 + DY), (946, 787 + DY), (861, 787 + DY)], BLUE, w=4); badge(946, 660 + DY, 12, BLUE)
d.text((560, 820 + DY), "⑫ 이야기·정보·학번 오류: 승인 생략", font=f(21, True), fill=BLUE)

# State
SY = 868 + DY
d.line([(18, SY), (942, SY)], fill=(200, 200, 200), width=2)
d.text((22, SY + 32), "State", font=f(28, True), fill=(0, 0, 0))
fields = [("message", 0), ("emotion", 1), ("uncertain", 1), ("risk", 1), ("intent", 1), ("style", 1),
          ("handoff", 1), ("id_error", 2), ("facts", 0), ("reply", 0), ("alert", 0), ("status", 0)]
x0, y0, bw, bh = 130, SY + 16, 128, 52
for i, (name, mark) in enumerate(fields):
    r, c = divmod(i, 6)
    x, y = x0 + c * (bw + 6), y0 + r * (bh + 10)
    color = {1: RED, 2: PURPLE}.get(mark)
    d.rounded_rectangle([x, y, x + bw, y + bh], 10, fill=(214, 220, 238), outline=color, width=4 if color else 0)
    text_c(x + bw / 2, y + 11, name, f(22))
d.text((130, SY + 146), "테두리: 빨강 = analyze가 기록", font=f(19), fill=RED)
d.text((430, SY + 146), "보라 = check_id가 기록", font=f(19), fill=PURPLE)

img.save(sys.argv[1])
