# 컴파일된 LangGraph 구조 (자동 생성)

`python tools/export_graph.py`가 `project.build_graph()`를 컴파일한 뒤 LangGraph가 직접 출력한 그래프입니다. 점선은 조건부 엣지입니다.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	analyze(analyze)
	handoff(handoff)
	check_id(check_id)
	research(research)
	write(write)
	approve(approve)
	__end__([<p>__end__</p>]):::last
	__start__ --> analyze;
	analyze -.-> check_id;
	analyze -.-> handoff;
	check_id -.-> research;
	check_id -.-> write;
	research --> write;
	write -.-> __end__;
	write -.-> approve;
	approve --> __end__;
	handoff --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

| 출발 | 도착 | 조건부 |
|---|---|---|
| __start__ | analyze |  |
| analyze | check_id | 예 |
| analyze | handoff | 예 |
| approve | __end__ |  |
| check_id | research | 예 |
| check_id | write | 예 |
| handoff | __end__ |  |
| research | write |  |
| write | __end__ | 예 |
| write | approve | 예 |
