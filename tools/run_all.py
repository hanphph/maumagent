"""보고서용 전체 실험: 12개 입력을 실제 모델로 1회씩 실행하고 로그를 logs/<태그>/<사례>.jsonl로 저장.
사용: python tools/run_all.py run1            (전체)
      python tools/run_all.py run1 missing    (일부 사례만)
시나리오 F(sys_full·sys_limit)는 run_demo가 center_db.json을 잠시 바꿨다가 원래대로 복구함. 요금이 발생할 수 있음.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_demo  # noqa: E402

SPECS = [("neutral", "neutral"), ("neutral_reject", "neutral:reject"), ("emotional", "emotional"), ("talk", "talk"),
         ("crisis", "crisis"), ("risk_mid", "risk_mid"), ("hyperbole", "hyperbole"), ("policy", "policy"),
         ("sys_full", "neutral@full"), ("sys_limit", "neutral@limit"), ("missing", "missing"), ("unknown", "unknown"),
         ("other_id", "other_id"), ("nodoc", "nodoc")]  # 뒤 2개는 예외 추가 확인: python tools/run_all.py extra other_id nodoc → logs/extra

if __name__ == "__main__":
    tag, only = sys.argv[1], set(sys.argv[2:])
    out = run_demo.ROOT / "logs" / tag
    for name, spec in SPECS:
        if not only or name in only:
            run_demo.run(spec, out / f"{name}.jsonl")
