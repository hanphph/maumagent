"""마음잇기 실행 진입점.
  python main.py --demo   데모 영상용: 실제 Gemini API로 과제 요구사항을 순서대로 보여 줌. 각 단계 전에 Enter.
                          (.env의 키 사용, 요금 발생 가능. 단계마다 1~3분 걸릴 수 있음)
  python main.py --test   키 없는 시험만 실행(MCP·그래프, 모델 호출 없음)
한 건씩 실행은 python project.py --case <사례> 사용.
데모 순서(모두 실제 모델 호출):
  1. 한 흐름: 감정 분석 → RAG(문서) + MCP(시스템) → 답변 → 사람 승인(직접 입력)
  2. 같은 질문 + 감정 표현만 추가 → 답변 비교
  3. 시스템 정보(center_db.json) 변경 → 답변 변화 (끝나면 원래대로 복구)
  4. 위기 문장 → 이관(고정 위기 안내 + 상담사 호출 모사)
  5. 예외: 없는 학번
로그는 logs/demo/에 저장됨.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import run_demo  # noqa: E402

ROOT = run_demo.ROOT
LOGS = ROOT / "logs/demo"
B, R = "\033[1m\033[96m", "\033[0m"


def step(title, note=""):
    print(f"\n{B}{'#' * 70}\n# {title}\n{'#' * 70}{R}")
    if note:
        print(note)
    input("\n[Enter]를 누르면 시작 > ")


def first_lines(name, n=3):
    ev = [json.loads(l) for l in (LOGS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    a = next(e for e in ev if e["event"] == "analysis")
    reply = next((e for e in ev if e["event"] == "write"), next(e for e in ev if e["event"] == "finish"))["reply"]
    lines = [l.strip() for l in reply.splitlines() if l.strip()][:n]
    return a, lines


def run_tests(env):
    for t in ("test_server.py", "test_graph.py"):
        subprocess.run([sys.executable, t], cwd=ROOT, env=env)


def demo():
    os.system("")  # Windows 터미널 색상 사용
    LOGS.mkdir(parents=True, exist_ok=True)
    import config
    from dotenv import dotenv_values
    has_key = bool(dotenv_values(ROOT / ".env").get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY"))
    print(f"{B}마음잇기 데모 — 실제 모델: {config.MODEL} (임베딩 {config.EMBED_MODEL}){R}")
    print(f"API 키(.env): {'설정됨' if has_key else '없음 — .env에 GEMINI_API_KEY를 넣어야 실행됩니다'}  (키 값은 표시하지 않음)")
    print("MCP 서버(mcp_server.py)와 RAG 검색(rag_tools.py)은 각 실행 때 자동으로 연결됩니다.")
    if not has_key:
        return

    step("1. 한 흐름: 감정·위험도 분석 → 문서(RAG) + 시스템(MCP) 조회 → 답변 → 사람 승인",
         "승인 단계에서 approve 또는 reject를 직접 입력하세요.")
    run_demo.run("neutral:ask", LOGS / "neutral.jsonl")

    step("2. 같은 질문에 감정 표현만 추가", "추가 문장: '요즘 계속 우울하고 잠도 못 자서 너무 힘들어요.'")
    run_demo.run("emotional", LOGS / "emotional.jsonl")
    print(f"\n{B}[비교] 같은 사실, 다른 응대{R}")
    for name in ("neutral", "emotional"):
        a, lines = first_lines(name)
        print(f"- {name:<9} 감정={a['emotion']}  답변 첫 줄: {lines[0] if lines else ''}")

    step("3. 시스템 정보 변경: center_db.json의 상담 시간을 모두 '신청 완료'로 바꾼 뒤 같은 질문",
         "run_demo가 파일을 잠시 바꾸고 끝나면 원래대로 복구합니다.")
    run_demo.run("neutral@full", LOGS / "sys_full.jsonl")

    step("4. 위기 문장 → 이관: LLM 답변 없이 고정 위기 안내 + 상담사 호출(모사)")
    run_demo.run("crisis", LOGS / "crisis.jsonl")
    q = ROOT / "results/counselor_queue.jsonl"
    if q.exists():
        print(f"\n{B}[가상 당직 대기열 마지막 기록] results/counselor_queue.jsonl{R}")
        print(q.read_text(encoding="utf-8").strip().splitlines()[-1])

    step("5. 예외 처리: 등록되지 않은 학번")
    run_demo.run("missing", LOGS / "missing.jsonl")
    print(f"\n{B}데모 끝. 로그: logs/demo/{R}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="마음잇기 인지감성 멀티 에이전트")
    ap.add_argument("--demo", "-demo", action="store_true", help="데모 영상용 전체 시연")
    ap.add_argument("--test", "-test", action="store_true", help="키 없는 시험만 실행")
    a = ap.parse_args()
    if a.demo:
        demo()
    elif a.test:
        os.system("")
        run_tests(dict(os.environ, PYTHONIOENCODING="utf-8"))
    else:
        ap.print_help()
