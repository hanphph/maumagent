"""마음잇기 가상 상담센터 MCP 서버.
직접 실행하지 않음. project.py 또는 test_server.py가 실제 MCP(stdio) 연결로 띄움.
- 조회 도구(get_slots, get_student_status, list_centers): 시스템 담당 에이전트에게 제공.
- notify_counselor: 에이전트가 아닌 그래프의 handoff 노드(코드)가 직접 호출. 실제 발송 없음(모사).
- book_session: 서버 규칙 시험용. 에이전트 팀에 노출하지 않음. 실제 예약 없음(모사).
데이터는 data/center_db.json을 호출마다 읽음 → 파일을 바꾸면 조회 결과가 바로 달라짐.
"""
import json
from datetime import date, datetime, timezone
from pathlib import Path

from fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent
DB_FILE = ROOT / "data/center_db.json"
QUEUE_FILE = ROOT / "results/counselor_queue.jsonl"  # 가상 당직 상담사 대기열(로컬 파일)
mcp = FastMCP("maum-center")
BOOKINGS = []  # 프로세스 종료 시 소멸하는 가상 신청 기록
ALERTS = []


def load_db():
    return json.loads(DB_FILE.read_text(encoding="utf-8"))


def today(db):
    return date.fromisoformat(db["today"])


def check_student(db, student_id):
    """서버가 정한 가상 로그인 학생만 조회 가능. 모델 인자로 다른 학생 정보를 볼 수 없음."""
    sid = student_id.strip().upper()
    if sid not in db["students"]:
        return sid, {"error": "등록되지 않은 학번", "student_id": sid}
    if sid != db["session_student"]:
        return sid, {"error": "본인 학번만 조회할 수 있음", "student_id": sid}
    return sid, None


def free_slots(db, days=7):
    t = today(db)
    rows = []
    for s in db["slots"]:
        d = date.fromisoformat(s["date"])
        if not s["booked"] and 0 < (d - t).days <= days:
            rows.append({"slot_id": s["slot_id"], "date": s["date"], "weekday": "월화수목금토일"[d.weekday()],
                         "time": s["time"], "counselor": db["counselors"].get(s["counselor"], s["counselor"])})
    return rows


@mcp.tool
def get_slots(days: int = 7) -> dict:
    """오늘(서버 기준 가상 날짜) 다음 날부터 days일 안의 신청 가능한 상담 시간을 조회한다. 날짜 계산은 서버가 한다."""
    db = load_db()
    days = max(1, min(int(days), 14))
    slots = free_slots(db, days)
    return {"today": db["today"], "days": days, "available": slots,
            "note": "신청 가능한 시간일 뿐 예약 확정이 아님" if slots else "기간 안에 신청 가능한 시간이 없음"}


@mcp.tool
def get_student_status(student_id: str) -> dict:
    """학번으로 이번 학기 상담 이용 횟수·남은 횟수·신청 내역을 조회한다. 본인(가상 로그인 학생)만 조회된다."""
    db = load_db()
    sid, err = check_student(db, student_id)
    if err:
        return err
    st = db["students"][sid]
    limit = db["semester_limit"]
    used = st["used_this_semester"]
    reached = used >= limit
    # 서버가 판단의 의미까지 돌려줌 → 작성 단계가 한도 도달인데 시간을 안내하는 실수를 줄임(개선 1)
    next_step = ("학기 한도 도달: 이번 학기 신규 상담 신청 불가. 신청 가능 시간을 안내하지 말고, 상담사와 외부 기관 연계를 협의하도록 안내(문서 1.4조). 위기 상담은 제한 없음(1.5조)."
                 if reached else "신청 가능: 가능한 시간 중 선택해 신청하면 상담사 확인 후 확정(문서 1.3조).")
    return {"student_id": sid, "used_this_semester": used, "semester_limit": limit,
            "remaining": max(0, limit - used), "limit_reached": reached, "next_step": next_step,
            "bookings": st["bookings"] + [b for b in BOOKINGS if b["student_id"] == sid]}


@mcp.tool
def list_centers(region: str = "") -> list[dict]:
    """지역명으로 정신건강 지원 기관을 조회한다. 전국 24시간 위기 상담 번호는 항상 함께 반환한다."""
    db = load_db()
    region = region.strip()
    return [c for c in db["centers"] if c["region"] == "전국" or (region and region in c["region"])]


def book_rules(student_id: str, slot_id: str) -> dict:
    """서버의 신청 규칙: 본인·빈 시간·미래 날짜·학기 한도·주 1회. 모델 없이 시험 가능하도록 분리."""
    db = load_db()
    sid, err = check_student(db, student_id)
    if err:
        return {"accepted": False, **err}
    slot = next((s for s in db["slots"] if s["slot_id"] == slot_id.strip().upper()), None)
    if slot is None:
        return {"accepted": False, "note": "없는 상담 시간"}
    if slot["booked"] or any(b["slot_id"] == slot["slot_id"] for b in BOOKINGS):
        return {"accepted": False, "note": "이미 신청된 시간"}
    d = date.fromisoformat(slot["date"])
    if (d - today(db)).days <= 0:
        return {"accepted": False, "note": "지난 시간이거나 오늘 시간은 신청할 수 없음"}
    st = db["students"][sid]
    if st["used_this_semester"] + sum(b["student_id"] == sid for b in BOOKINGS) >= db["semester_limit"]:
        return {"accepted": False, "note": "학기 이용 한도 초과 → 상담사와 외부 기관 연계 협의"}
    week = d.isocalendar()[:2]
    if any(b["student_id"] == sid and date.fromisoformat(b["date"]).isocalendar()[:2] == week for b in BOOKINGS):
        return {"accepted": False, "note": "한 주에 1회까지만 신청 가능"}
    rec = {"request_id": f"BK-{len(BOOKINGS)+1:04d}", "student_id": sid, "slot_id": slot["slot_id"], "date": slot["date"]}
    BOOKINGS.append(rec)
    return {"accepted": True, **rec, "status": "상담사 확인 대기(가상)"}


@mcp.tool
def book_session(student_id: str, slot_id: str) -> dict:
    """가상 상담 신청을 상담사 확인 대기로 기록한다. 서버가 규칙을 검사하며 실제 예약은 하지 않는다. (에이전트 비노출)"""
    return book_rules(student_id, slot_id)


@mcp.tool
def notify_counselor(level: str, summary: str) -> dict:
    """가상 당직 상담사 대기열에 긴급 확인 요청을 기록한다. 실제 문자·전화·메일 발송은 하지 않는다(모사)."""
    ticket = f"ALERT-{len(ALERTS)+1:04d}"
    rec = {"ticket": ticket, "level": level, "summary": summary[:200],
           "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "delivery": "none(mock)"}
    ALERTS.append(rec)
    QUEUE_FILE.parent.mkdir(exist_ok=True)
    with QUEUE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ticket": ticket, "status": "당직 상담사 확인 요청 기록(모사, 실제 발송 없음)"}


if __name__ == "__main__":
    mcp.run(show_banner=False)
