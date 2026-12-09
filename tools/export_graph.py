"""실제로 컴파일된 LangGraph에서 노드·엣지를 꺼내 docs/graph_compiled.md(Mermaid)로 저장.
손으로 그린 구조도(docs/graph.png)와 코드가 일치하는지 확인하는 근거. 모델·키 없이 실행됨.
사용: python tools/export_graph.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from project import Log, build_graph  # noqa: E402


async def _noop(*_):
    return ""


def compiled_edges():
    g = build_graph(None, _noop, _noop, _noop, Log(), _noop).get_graph()
    return g, sorted((e.source, e.target, bool(e.conditional)) for e in g.edges)


if __name__ == "__main__":
    g, edges = compiled_edges()
    out = ROOT / "docs/graph_compiled.md"
    out.write_text("# 컴파일된 LangGraph 구조 (자동 생성)\n\n`python tools/export_graph.py`가 `project.build_graph()`를 컴파일한 뒤 "
                   "LangGraph가 직접 출력한 그래프입니다. 점선은 조건부 엣지입니다.\n\n```mermaid\n" + g.draw_mermaid() + "```\n\n"
                   "| 출발 | 도착 | 조건부 |\n|---|---|---|\n" +
                   "\n".join(f"| {a} | {b} | {'예' if c else ''} |" for a, b, c in edges) + "\n", encoding="utf-8")
    print(out)
    for e in edges:
        print(e)
