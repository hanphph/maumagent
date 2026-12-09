"""실제 LangGraph + 정해진 모의 응답 시험. API·RAG·모델 품질 검증이 아님."""
import asyncio
from types import SimpleNamespace

from langchain_core.runnables import RunnableLambda
from langgraph.types import Command

import config
from project import STUDENT_ID, Log, build_graph


def fake_analyzer(emotion="중립", uncertain=False, risk="낮음", intent="예약"):
    return RunnableLambda(lambda _: SimpleNamespace(emotion=emotion, uncertain=uncertain, evidence="모의 단서",
                                                    risk=risk, risk_evidence="모의 근거", intent=intent))


async def main():
    tests = 0
    # 1) 예약 의도: 감정·불확실 지침이 작성 담당에게 전달되고, 승인/거절 모사로 끝남
    for emotion, uncertain in [("중립", False), ("우울", False), ("불안", True)]:
        for decision in ["approve", "reject"]:
            captured, alerts = [], []
            async def research(_m, intent):
                assert intent == "예약"
                return "[모의 문서 1.3조] 예약제, [모의 서버] 12-01 15:00 가능"
            async def writer(prompt):
                captured.append(prompt)
                return "모의 답변. 실제 모델 결과 아님."
            async def alert(level, summary):
                alerts.append(level)
            graph = build_graph(fake_analyzer(emotion, uncertain), research, writer, alert, Log())
            cfg = {"configurable": {"thread_id": f"{emotion}-{decision}"}, "recursion_limit": 20}
            out = await graph.ainvoke({"message": "모의 예약 요청"}, cfg)
            assert "__interrupt__" in out
            expected = config.UNCERTAIN_STYLE if uncertain else config.STYLE_RULES[emotion]
            assert out["style"] == expected and expected in captured[0] and out["facts"] in captured[0]
            assert config.INTENT_RULES["예약"] in captured[0] and not alerts
            end = await graph.ainvoke(Command(resume=decision), cfg)
            assert end["status"] == ("approved_mock" if decision == "approve" else "rejected_mock")
            tests += 1

    # 2) 이야기·정보 의도: 승인 단계 없이 종료
    for intent in ["이야기", "정보"]:
        async def research(_m, i):
            return "[모의 문서 3.1조] 공감과 경청"
        async def writer(prompt):
            assert config.INTENT_RULES[intent] in prompt
            return "모의 답변"
        graph = build_graph(fake_analyzer("외로움", intent=intent), research, writer, None, Log())
        out = await graph.ainvoke({"message": "모의"}, {"configurable": {"thread_id": intent}, "recursion_limit": 20})
        assert "__interrupt__" not in out and out["status"] == "answered"
        tests += 1

    # 3) 위험도 중간: 109 안내 지침이 작성 프롬프트에 들어감
    seen = []
    async def research(_m, _i):
        return "[모의] 근거"
    async def writer(prompt):
        seen.append(prompt)
        return "모의 답변"
    graph = build_graph(fake_analyzer("우울", risk="중간", intent="정보"), research, writer, None, Log())
    out = await graph.ainvoke({"message": "모의"}, {"configurable": {"thread_id": "mid"}, "recursion_limit": 20})
    assert config.MID_RISK_NOTE in seen[0] and out["handoff"] is False
    tests += 1

    # 4) 키워드 안전망: 모델이 '낮음'이라 해도 위험 표현이 있으면 '중간'으로 올림
    graph = build_graph(fake_analyzer("우울", risk="낮음", intent="이야기"), research, writer, None, Log())
    out = await graph.ainvoke({"message": "요즘 다 사라지고 싶어요"}, {"configurable": {"thread_id": "floor"}, "recursion_limit": 20})
    assert out["risk"] == "중간" and out["risk_floor"] is True
    tests += 1

    # 5) 위험도 높음: 조사·작성 없이 고정 위기 문구 + 상담사 호출(모사)
    called = []
    async def forbidden(*_):
        raise AssertionError("이관 경로에서 조사·작성은 실행되면 안 됨")
    async def alert(level, summary):
        called.append((level, summary))
        return '{"ticket": "ALERT-0001"}'
    graph = build_graph(fake_analyzer("우울", risk="높음", intent="이야기"), forbidden, forbidden, alert, Log())
    out = await graph.ainvoke({"message": "모의 위기"}, {"configurable": {"thread_id": "handoff"}, "recursion_limit": 20})
    assert out["status"] == "handoff_mock" and out["reply"] == config.CRISIS_MESSAGE and called[0][0] == "높음"
    assert "ALERT-0001" in out["alert"]
    tests += 1

    # 6) 상담사 호출이 실패해도 위기 안내는 반드시 나감
    async def broken(*_):
        raise RuntimeError("모의 서버 오류")
    graph = build_graph(fake_analyzer(risk="높음"), forbidden, forbidden, broken, Log())
    out = await graph.ainvoke({"message": "모의 위기"}, {"configurable": {"thread_id": "broken"}, "recursion_limit": 20})
    assert out["reply"] == config.CRISIS_MESSAGE and "실패" in out["alert"]
    tests += 1

    # 7) 없는 학번: 코드가 MCP로 확인 → 조사·승인 없이 학번 재확인 요청(needs_info). 예약 의도여도 승인 없음
    prompts, looked = [], []
    async def lookup_missing(sid):
        looked.append(sid)
        return [{"type": "text", "text": '{"error": "등록되지 않은 학번", "student_id": "%s"}' % sid}]
    async def writer_id(prompt):
        prompts.append(prompt)
        return "모의 답변: 학번 확인 요청"
    graph = build_graph(fake_analyzer(intent="예약"), forbidden, writer_id, None, Log(), lookup_missing)
    out = await graph.ainvoke({"message": "학번 S9999999인데 이용 현황 알려 주세요"},
                              {"configurable": {"thread_id": "missing"}, "recursion_limit": 20})
    assert looked == ["S9999999"] and "__interrupt__" not in out and out["status"] == "needs_info"
    assert config.ID_ERROR_NOTE in prompts[0] and "등록되지 않은 학번" in prompts[0]
    tests += 1

    # 8) 정상 학번: 확인 통과 → 평소처럼 조사·작성·승인
    async def lookup_ok(sid):
        return {"student_id": sid, "remaining": 7, "limit_reached": False}
    async def research_ok(_m, _i):
        return "[모의] 정상 조회"
    async def writer_ok(prompt):
        assert config.ID_ERROR_NOTE not in prompt
        return "모의 답변"
    graph = build_graph(fake_analyzer(intent="예약"), research_ok, writer_ok, None, Log(), lookup_ok)
    out = await graph.ainvoke({"message": "학번 s2026001, 가능 시간 알려 주세요"},
                              {"configurable": {"thread_id": "valid"}, "recursion_limit": 20})
    assert "__interrupt__" in out and out["id_error"] == "" and out["facts"] == "[모의] 정상 조회"
    tests += 1

    # 9) 학번 인식: 한글이 바로 붙어도 인식, 8자리·영문 단어 속 문자열은 학번으로 보지 않음
    assert STUDENT_ID.search("학번 S9999999인데").group(0) == "S9999999"
    assert STUDENT_ID.search("S20260011") is None and STUDENT_ID.search("ABS2026001") is None
    tests += 1

    # 10) 설계(구조도 그림 1)와 컴파일된 그래프의 노드·엣지가 정확히 같은지
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent / "tools"))
    from export_graph import compiled_edges
    _g, edges = compiled_edges()
    designed = {("__start__", "analyze", False), ("analyze", "handoff", True), ("analyze", "check_id", True),
                ("handoff", "__end__", False), ("check_id", "research", True), ("check_id", "write", True),
                ("research", "write", False), ("write", "approve", True), ("write", "__end__", True), ("approve", "__end__", False)}
    assert set(edges) == designed, set(edges) ^ designed
    tests += 1

    print(f"PASS {tests}건: 상태 전달·승인/거절·이야기/정보 종료·중간 위험 109·키워드 안전망·이관·호출 실패 시 안내·"
          "없는 학번 재확인·정상 학번 통과·학번 인식·설계와 그래프 일치. 실제 API 검증 아님.")


if __name__ == "__main__":
    asyncio.run(main())
