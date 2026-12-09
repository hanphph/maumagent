"""실제 모델로 시나리오를 실행하고 project.py의 JSON 이벤트를 보기 좋게 출력 (데모·터미널 캡처용).
사용: python tools/run_demo.py neutral talk crisis      (인자 없으면 전체 사례)
      python tools/run_demo.py neutral:reject              (승인 거절로 실행)
원본 JSONL 로그는 project.py가 results/에 그대로 저장함.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

os.system("")  # Windows 콘솔 ANSI 색 활성화
C = {"start": "96", "analysis": "93", "node": "95", "tool_start": "94", "tool_end": "37", "write": "92",
     "paused": "91", "approval": "91", "finish": "92", "handoff": "91"}
SKIP = {"call_id", "run_id", "mode", "model", "case"}
LAST = None


def short(v, n=220):
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n] + " …"


def show(row):
    ev = row.pop("event")
    col = C.get(ev, "0")
    for k in SKIP:
        row.pop(k, None)
    if ev == "tool_start":
        body = f"{row.get('name')}  {short(row.get('arguments', ''), 160)}"
    elif ev == "tool_end":
        body = f"→ {short(row.get('result', ''))}  ({row.get('seconds')}s)"
    elif ev in ("write", "paused", "finish") and ("reply" in row or "draft" in row):
        text = row.pop("reply", None) or row.pop("draft", "")
        body = "  ".join(f"{k}={short(v, 80)}" for k, v in row.items())
        print(f"\033[{col}m{ev:<11}\033[0m {body}")
        global LAST
        if text == LAST:  # 같은 답변을 반복해서 찍지 않음
            print(f"{'':12}(위와 같은 답변)")
            return
        LAST = text
        for line in str(text).splitlines():
            if line.strip():
                print(f"{'':12}{line}")
        return
    else:
        body = "  ".join(f"{k}={short(v, 120)}" for k, v in row.items())
    print(f"\033[{col}m{ev:<11}\033[0m {body}")


DB = ROOT / "data/center_db.json"


def change_db(kind):
    """시나리오 F: center_db.json만 바꿔 같은 질문 실행 (full=모든 시간 신청 완료, limit=이용 10회)."""
    db = json.loads(DB.read_text(encoding="utf-8"))
    if kind == "full":
        for s in db["slots"]:
            s["booked"] = True
    elif kind == "limit":
        db["students"]["S2026001"]["used_this_semester"] = 10
    DB.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def run(spec, log_file=None):
    spec, _, dbkind = spec.partition("@")
    if dbkind:
        orig = DB.read_bytes()
        try:
            change_db(dbkind)
            return run(f"{spec}#{dbkind}", log_file)
        finally:
            DB.write_bytes(orig)  # 원본 데이터 복구
    spec, _, label = spec.partition("#")
    case, _, decision = spec.partition(":")
    tag = (" / " + decision if decision else "") + (f" / DB 변경: {label}" if label else "")
    print(f"\n\033[1m{'=' * 70}\n 시나리오: {case}{tag}\n{'=' * 70}\033[0m")
    cmd = [sys.executable, "-u", "project.py", "--case", case] + (["--decision", decision] if decision else [])
    if log_file:
        cmd += ["--log-file", str(log_file)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                         text=True, encoding="utf-8", errors="replace")
    for line in p.stdout:
        line = line.rstrip()
        try:
            row = json.loads(line)
        except ValueError:
            noise = ("Warning", "MCPAdapter", "additionalProperties", "INFO", "with transport")
            if line.strip() and not any(n in line for n in noise):
                print(f"\033[90m{line}\033[0m")
            continue
        if isinstance(row, dict) and "event" in row:
            show(row)
    p.wait()


if __name__ == "__main__":
    for spec in sys.argv[1:] or list(config.CASES):
        run(spec)
