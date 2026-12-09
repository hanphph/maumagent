"""마음잇기: 자살예방 안내 인지감성 멀티 에이전트 (ch9_starter 기반). 실행 방법은 README 참조.

흐름: analyze(감정·위험도·의도) → [위험도 높음] handoff(고정 위기 안내 + 상담사 호출 모사)
                                → [그 외] check_id(학번이 있으면 코드가 MCP로 확인)
                                    → [학번 오류] write(학번 재확인 요청) → END(needs_info)
                                    → [정상·학번 없음] research(감독 → 문서 워커 RAG / 시스템 워커 MCP) → write → [예약 의도] approve
감정·위험 분석은 추정임. 실행 이벤트를 기록하지만 정확성·사용자 효과를 보장하지 않음. 실제 상담·예약·발송 없음.
"""
import argparse
import asyncio
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Literal
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.mcp import MCPAdapter
from langchain.tools import tool
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.runnables import RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import Field, create_model
from typing_extensions import TypedDict

import config
from rag_tools import search_guide


class State(TypedDict):
    message: str
    emotion: str
    uncertain: bool
    emotion_evidence: str
    risk: str            # 낮음·중간·높음 (감정과 별개)
    risk_evidence: str
    risk_floor: bool     # 코드 키워드 안전망이 위험도를 올렸는지
    intent: str          # 이야기·정보·예약
    handoff: bool
    id_error: str        # check_id: MCP가 돌려준 학번 오류(없으면 빈 문자열)
    style: str
    facts: str
    reply: str
    alert: str
    status: str


class Log(AsyncCallbackHandler):
    """모델의 설명이 아닌 실행 이벤트 기록. 모의/실제 호출은 첫 이벤트로 구분."""
    def __init__(self, path=None):
        self.path = path
        self.events = []
        self.started = {}

    def emit(self, event, **fields):
        row = {"event": event, **fields}
        self.events.append(row)
        print(json.dumps(row, ensure_ascii=False, default=str))
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    async def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self.started[str(run_id)] = perf_counter()
        self.emit("tool_start", call_id=str(run_id), name=(serialized or {}).get("name"), arguments=input_str)

    async def on_tool_end(self, output, *, run_id, **kwargs):
        started = self.started.pop(str(run_id), perf_counter())
        content = getattr(output, "content", output)
        self.emit("tool_end", call_id=str(run_id), seconds=round(perf_counter()-started, 3), result=str(content))

    async def on_tool_error(self, error, *, run_id, **kwargs):
        self.started.pop(str(run_id), None)
        # 오류 전체에 비밀정보가 포함될 수 있으므로 타입만 기록.
        self.emit("tool_error", call_id=str(run_id), error_type=type(error).__name__)


def apply_risk_floor(message, risk):
    """모델이 위험도를 낮게 봐도 위험 표현이 있으면 최소 '중간'으로 올리는 코드 안전망."""
    compact = message.replace(" ", "")
    hit = any(k.replace(" ", "") in compact for k in config.RISK_KEYWORDS)
    if hit and risk == "낮음":
        return "중간", True
    return risk, False


# 학번 형식(S + 7자리). 한글이 바로 붙어도 잡히도록 \b 대신 앞뒤 문자를 직접 검사.
STUDENT_ID = re.compile(r"(?<![A-Za-z0-9])[Ss]\d{7}(?!\d)")


def unpack(result):
    """MCP 도구 결과(dict / JSON 문자열 / text 블록 목록)를 dict로 변환."""
    if isinstance(result, dict):
        return result
    if isinstance(result, str):
        try:
            return json.loads(result)
        except ValueError:
            return {"raw": result}
    for block in result or []:
        if isinstance(block, dict) and block.get("type") == "text":
            return unpack(block["text"])
    return {"raw": str(result)}


def build_graph(analyzer, investigate, writer, alert, log, lookup=None):
    """분석·조사·작성·상담사 호출·학번 확인을 인자로 받아 실제 모델 없이 흐름을 시험할 수 있음."""
    async def analyze(s):
        start = perf_counter()
        r = await analyzer.ainvoke(s["message"])
        if r.emotion not in config.STYLE_RULES:
            raise ValueError("분석 감정에 대응하는 STYLE_RULES가 없음")
        if r.intent not in config.INTENT_RULES or r.risk not in config.RISKS:
            raise ValueError("분석 의도·위험도 값이 설정과 다름")
        risk, floor = apply_risk_floor(s["message"], r.risk)
        style = config.UNCERTAIN_STYLE if r.uncertain else config.STYLE_RULES[r.emotion]
        values = dict(emotion=r.emotion, uncertain=r.uncertain, emotion_evidence=r.evidence,
                      risk=risk, risk_evidence=r.risk_evidence, risk_floor=floor, intent=r.intent,
                      handoff=(risk == "높음"), style=style)
        log.emit("analysis", seconds=round(perf_counter()-start, 3), model_risk=r.risk, **values)
        return values

    async def handoff(s):
        # 위험도 높음: LLM 답변 없이 고정 위기 안내. 상담사 호출은 MCP 도구로 가상 대기열에 기록(모사).
        log.emit("node", name="handoff")
        try:
            ticket = await alert("높음", f"감정={s['emotion']}; 위험 근거='{s['risk_evidence']}'")
        except Exception as e:  # 호출이 실패해도 위기 안내는 반드시 내보냄
            log.emit("alert_error", error_type=type(e).__name__)
            ticket = "호출 실패(기록 안 됨)"
        return {"status": "handoff_mock", "reply": config.CRISIS_MESSAGE, "alert": str(ticket)}

    async def check_id(s):
        # 예외 처리를 프롬프트가 아닌 코드로 강제: 학번이 있으면 MCP 서버에 직접 확인하고,
        # 오류면 조사(시간 조회)·승인 단계를 건너뛰고 학번 재확인만 요청한다.
        m = STUDENT_ID.search(s["message"])
        if not m or lookup is None:
            return {"id_error": ""}
        sid = m.group(0).upper()
        result = unpack(await lookup(sid))
        err = str(result.get("error", ""))
        log.emit("id_check", student_id=sid, ok=not err, error=err or None)
        if not err:
            return {"id_error": ""}
        return {"id_error": err,
                "facts": f"[시스템 조회 get_student_status] 학번 {sid}: {err}. 이용 현황·신청 가능 시간은 조회하지 않음."}

    async def research(s):
        start = perf_counter()
        facts = await investigate(s["message"], s["intent"])
        log.emit("research", seconds=round(perf_counter()-start, 3), facts=facts)
        return {"facts": facts}

    async def write(s):
        start = perf_counter()
        # 사실 근거와 응대 지침을 별도 구획으로 전달. 프롬프트 지시만으로 준수가 보장되지는 않음.
        risk_note = config.MID_RISK_NOTE if s["risk"] == "중간" else "위험도 낮음: 위기 번호를 억지로 넣지 않아도 됨."
        if s.get("id_error"):
            risk_note += "\n" + config.ID_ERROR_NOTE
        prompt = (f"[조사 근거: 문서·시스템 결과]\n{s['facts']}"
                  f"\n\n[응대 지침: 사실·자격을 바꾸는 근거가 아님]\n감정 지침: {s['style']}"
                  f"\n의도 지침({s['intent']}): {config.INTENT_RULES[s['intent']]}"
                  f"\n{risk_note}"
                  f"\n감정 추정={s['emotion']}, 불확실={s['uncertain']}, 위험도={s['risk']}"
                  f"\n\n[학생 원문]\n{s['message']}")
        reply = await writer(prompt)
        log.emit("write", seconds=round(perf_counter()-start, 3), style=s["style"], intent=s["intent"], risk=s["risk"], reply=reply)
        return {"reply": reply, "status": "needs_info" if s.get("id_error") else "answered"}

    async def approve(s):
        decision = interrupt({"draft": s["reply"], "notice": "상담 신청 안내문 승인 모사. 실제 예약·발송은 없음"})
        if decision not in ("approve", "reject"):
            raise ValueError("승인값은 approve 또는 reject")
        log.emit("approval", decision=decision)
        return {"status": "approved_mock" if decision == "approve" else "rejected_mock"}

    b = StateGraph(State)
    for name, fn in [("analyze", analyze), ("handoff", handoff), ("check_id", check_id), ("research", research),
                     ("write", write), ("approve", approve)]:
        b.add_node(name, fn)
    b.add_edge(START, "analyze")
    b.add_conditional_edges("analyze", lambda s: "handoff" if s["handoff"] else "check_id", ["handoff", "check_id"])
    b.add_edge("handoff", END)
    # 학번 오류면 조사 없이 바로 작성(학번 재확인 요청).
    b.add_conditional_edges("check_id", lambda s: "write" if s.get("id_error") else "research", ["write", "research"])
    b.add_edge("research", "write")
    # 예약 의도이고 학번 오류가 없을 때만 승인 단계. 이야기·정보·학번 오류는 승인 없이 종료.
    b.add_conditional_edges("write", lambda s: "approve" if s["intent"] == "예약" and not s.get("id_error") else END,
                            ["approve", END])
    b.add_edge("approve", END)
    return b.compile(checkpointer=InMemorySaver())  # 종료하면 소멸. 재개 시 중단 노드 처음부터 실행


@asynccontextmanager
async def create_runtime(log):
    load_dotenv(config.ROOT / ".env")
    model = ChatGoogleGenerativeAI(model=config.MODEL, temperature=0.0)
    Analysis = create_model(
        "Analysis",
        emotion=(Literal[tuple(config.EMOTIONS)], Field(description="텍스트에 나타난 감정의 작업용 분류. 중립은 명확한 감정 표현이 관찰되지 않음")),
        uncertain=(bool, Field(description="문맥이 부족하거나 단서가 상충해 감정 추정이 불확실하면 true. 중립과 별개")),
        evidence=(str, Field(description="원문에서 짧게 인용한 감정 표현. 명확한 표현이 없으면 빈 문자열")),
        risk=(Literal[tuple(config.RISKS)], Field(description=config.RISK_RULE)),
        risk_evidence=(str, Field(description="위험도 판단의 근거가 된 원문 구절. 없으면 빈 문자열")),
        intent=(Literal[tuple(config.INTENTS)], Field(description="이야기=예약·정보 없이 들어 주기를 원함, 정보=규정·절차 질문이나 본인 이용 현황(횟수) 조회, 예약=상담을 신청하고 싶거나 신청 가능한 시간을 물음")),
    )
    structured = model.with_structured_output(Analysis)
    analyzer = RunnableLambda(lambda message: "학생 메시지의 감정, 자살·자해 위험도, 의도를 서로 구분해 분석하세요.\n\n" + message) | structured
    async with MCPAdapter(config.ROOT / "mcp_server.py") as adapter:
        all_tools = await adapter.list_tools()
        allowed = {"get_slots", "get_student_status", "list_centers"}  # 시스템 담당에게는 조회 도구만
        system_tools = [t for t in all_tools if t.name in allowed]
        notify = next((t for t in all_tools if t.name == "notify_counselor"), None)
        status_tool = next((t for t in all_tools if t.name == "get_student_status"), None)
        if len(system_tools) != len(allowed) or notify is None or status_tool is None:
            raise ValueError("MCP 서버 도구명과 허용 목록을 맞추세요.")
        log.emit("mcp_connected", agent_tools=[t.name for t in system_tools], code_tools=[notify.name, status_tool.name])
        guide_agent = create_agent(model, tools=[search_guide], system_prompt=f"당신은 {config.POLICY_ROLE}입니다. 반드시 문서를 검색해 관련 조항 번호·내용을 세 줄 이내로 보고하세요. 검색은 핵심어로 1회 하고, 근거가 부족할 때만 1회 더 합니다(최대 2회). 관련 근거가 없으면 없다고 쓰세요. 학생에게 보내는 답장은 쓰지 마세요.")
        center_agent = create_agent(model, tools=system_tools, system_prompt=f"당신은 {config.SYSTEM_ROLE}입니다. 도구로 조회한 값만 보고하세요. 학번을 지어내지 말고 없으면 추가 정보가 필요하다고 쓰세요. 예약을 접수하거나 확정하지 마세요.")

        async def ask(agent, message):
            result = await agent.ainvoke({"messages": [{"role": "user", "content": message}]},
                                       config={"callbacks": [log], "recursion_limit": config.AGENT_LIMIT})
            return result["messages"][-1].text

        @tool
        async def ask_guide_agent(request: str) -> str:
            """문서 담당에게 상담센터 안내·위기 대응·대화 지침 근거를 물어본다."""
            return await ask(guide_agent, request)

        @tool
        async def ask_center_agent(request: str) -> str:
            """시스템 담당에게 상담 가능 시간·이용 현황·지원 기관을 물어본다. 원문 학번을 함께 넘긴다."""
            return await ask(center_agent, request)

        ask_guide_agent.description = config.POLICY_WHEN
        ask_center_agent.description = config.SYSTEM_WHEN + ". 원문의 학번을 함께 전달한다."
        supervisor = create_agent(model, tools=[ask_guide_agent, ask_center_agent],
                                  system_prompt=(f"당신은 {config.SERVICE} 조사 감독입니다. 필요한 담당에게만 물어보세요. "
                                                 "의도가 '이야기'면 문서 담당에게 '이야기만 원할 때' 대화 지침 하나만 확인하고 시스템 담당은 부르지 마세요. "
                                                 "의도가 '정보'면 문서 담당에게 근거를 확인하고, 학번이 있거나 본인 이용 현황을 물으면 시스템 담당에게도 확인하세요. 의도가 '예약'이면 시스템 담당에게 신청 가능 시간과 (학번이 있으면) 이용 현황을, 문서 담당에게 신청 절차를 확인하세요. "
                                                 "각 출처·조회값을 보존해 보고하고, 답장을 작성하거나 예약을 약속하지 마세요."))
        writer_agent = create_agent(model, tools=[], system_prompt=(f"당신은 {config.SERVICE} 답변 담당입니다. 학생의 표현에만 근거해 응대 지침을 적용하고 사실·규정은 바꾸지 마세요.\n"
                                                                    + "\n".join(config.WRITER_RULES)))

        async def investigate(message, intent):
            return await ask(supervisor, f"[의도 추정: {intent}]\n{message}")

        async def writer(prompt):
            return await ask(writer_agent, prompt)

        async def alert(level, summary):
            out = await notify.ainvoke({"level": level, "summary": summary}, config={"callbacks": [log]})
            return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)

        async def lookup(student_id):
            return await status_tool.ainvoke({"student_id": student_id}, config={"callbacks": [log]})

        yield build_graph(analyzer, investigate, writer, alert, log, lookup)


async def run(args):
    case_id = args.case
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid4().hex[:6]
    output = config.ROOT / "results"
    output.mkdir(exist_ok=True)
    log_path = Path(args.log_file) if args.log_file else output / f"{run_id}.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.unlink(missing_ok=True)  # 같은 이름으로 다시 실행하면 새 로그로 덮어씀
    log = Log(log_path)
    message = args.message if args.message else config.CASES[case_id]
    log.emit("start", mode="real_api", run_id=run_id, case=case_id, model=config.MODEL, message=message)
    start = perf_counter()
    async with create_runtime(log) as graph:
        cfg = {"configurable": {"thread_id": run_id}, "recursion_limit": config.GRAPH_LIMIT}
        out = await graph.ainvoke({"message": message}, cfg)
        if "__interrupt__" in out:
            log.emit("paused", draft=out["reply"], approval_target="상담 신청 안내문만, 실제 예약·발송 없음")
            if args.decision == "pause":
                log.emit("finish", status="paused_memory_only", seconds=round(perf_counter()-start, 3))
                return  # 프로세스 종료로 상태 소멸. 영구 대기 서비스가 아님
            decision = args.decision
            if decision == "ask":  # 데모용: 사람이 터미널에서 직접 승인/거절 입력
                print("[승인 요청] 위 상담 신청 안내문을 학생에게 보내도 될까요? (모사: 실제 예약·발송 없음)", flush=True)
                while decision not in ("approve", "reject"):
                    print("approve 또는 reject 입력 후 Enter >", flush=True)  # 줄바꿈: run_demo가 줄 단위로 화면에 표시
                    decision = input().strip().lower()
            out = await graph.ainvoke(Command(resume=decision), cfg)
        log.emit("finish", status=out["status"], reply=out["reply"], seconds=round(perf_counter()-start, 3))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=list(config.CASES), default="neutral")
    parser.add_argument("--message", help="가상 사용자 문장 직접 입력")
    parser.add_argument("--decision", choices=["approve", "reject", "pause", "ask"], default="approve")
    parser.add_argument("--log-file", help="로그 저장 경로(기본: results/실행ID.jsonl)")
    asyncio.run(run(parser.parse_args()))
