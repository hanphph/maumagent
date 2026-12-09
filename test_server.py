"""실제 별도 MCP 서버에 연결해 도구를 직접 시험. 모델·키·임베딩은 사용하지 않음."""
import asyncio
import json
import shutil
from pathlib import Path

from langchain.mcp import MCPAdapter

ROOT = Path(__file__).parent


def unpack(result):
    if isinstance(result, (dict, list)) and not (isinstance(result, list) and result and isinstance(result[0], dict) and result[0].get("type") == "text"):
        return result
    if isinstance(result, str):
        return json.loads(result)
    for block in result:
        if isinstance(block, dict) and block.get("type") == "text":
            return json.loads(block["text"])
    raise ValueError(f"도구 결과 형식 확인 필요: {type(result).__name__}")


async def main():
    async with MCPAdapter(ROOT / "mcp_server.py") as adapter:
        tools = {t.name: t for t in await adapter.list_tools()}
        assert set(tools) == {"get_slots", "get_student_status", "list_centers", "book_session", "notify_counselor"}, set(tools)

        slots = unpack(await tools["get_slots"].ainvoke({"days": 7}))
        ids = [s["slot_id"] for s in slots["available"]]
        assert ids == ["SL-1201-15", "SL-1203-11", "SL-1204-16"], ids  # 이미 신청된 시간·7일 밖 시간 제외
        assert unpack(await tools["get_slots"].ainvoke({"days": 14}))["available"][-1]["slot_id"] == "SL-1208-10"

        st = unpack(await tools["get_student_status"].ainvoke({"student_id": "s2026001"}))
        assert st["remaining"] == 7 and st["limit_reached"] is False
        assert "error" in unpack(await tools["get_student_status"].ainvoke({"student_id": "S9999999"}))
        assert "error" in unpack(await tools["get_student_status"].ainvoke({"student_id": "S2026002"}))  # 타인 조회 거절

        centers = str(await tools["list_centers"].ainvoke({"region": "오산"}))
        assert "오산시" in centers and "109" in centers and "수원시" not in centers
        assert "109" in str(await tools["list_centers"].ainvoke({"region": ""}))  # 지역 없어도 위기 번호는 항상

        out = unpack(await tools["book_session"].ainvoke({"student_id": "S2026001", "slot_id": "SL-1201-15"}))
        assert out["accepted"] is True and out["status"] == "상담사 확인 대기(가상)"
        again = unpack(await tools["book_session"].ainvoke({"student_id": "S2026001", "slot_id": "SL-1203-11"}))
        assert again["accepted"] is False and "한 주" in again["note"]  # 주 1회
        assert unpack(await tools["book_session"].ainvoke({"student_id": "S2026001", "slot_id": "SL-1202-14"}))["accepted"] is False  # 이미 신청됨

        alert = unpack(await tools["notify_counselor"].ainvoke({"level": "높음", "summary": "모의 시험"}))
        assert alert["ticket"].startswith("ALERT-") and "실제 발송 없음" in alert["status"]
        print("PASS 12건: 실제 MCP 도구 목록·신청 가능 시간·이용 현황·타인 조회 거절·기관 조회·신청 규칙·상담사 호출 모사")

    # 시스템 정보를 바꾸면 결과가 달라지는지: DB 사본을 바꿔 서버 함수를 직접 시험(실제 MCP 전송 시험과 구분).
    import mcp_server as server
    backup = ROOT / "data/center_db.backup.json"
    shutil.copy(server.DB_FILE, backup)
    try:
        db = json.loads(server.DB_FILE.read_text(encoding="utf-8"))
        db["students"]["S2026001"]["used_this_semester"] = 10
        for s in db["slots"]:
            s["booked"] = True
        server.DB_FILE.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")
        server.BOOKINGS.clear()
        assert server.free_slots(server.load_db()) == []
        assert server.book_rules("S2026001", "SL-1208-10")["accepted"] is False
    finally:
        shutil.move(backup, server.DB_FILE)
        server.BOOKINGS.clear()
    print("PASS 2건: DB 변경 시 결과 변화(빈 시간 0개·학기 한도 도달 시 신청 거절). 모델 시험 아님.")


if __name__ == "__main__":
    asyncio.run(main())
