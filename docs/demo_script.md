# 데모 영상 촬영 순서 (약 5~7분)

> **한 번에 촬영하기**: `python main.py --demo` 를 실행하면 실제 Gemini API로 아래 요구사항(RAG+MCP+감정+승인 한 흐름 → 감정 표현 비교 → 시스템 정보 변경 → 위기 이관 → 없는 학번)이 순서대로 진행됩니다. 단계마다 Enter, 승인 단계에서는 `approve`/`reject`를 직접 입력합니다. 단계당 1~3분 걸릴 수 있으니 기다리는 구간은 편집으로 잘라도 됩니다.

> 화면: VS Code 터미널(왼쪽) + `data/center_db.json`·`results/` 파일(오른쪽). 터미널은 `maum_agent` 폴더.
> 촬영 전 `results/` 폴더를 비워 두면 로그가 깔끔함. `.env` 파일은 화면에 절대 띄우지 않기.

## 0. 소개 (30초)
- "마음이 힘든 대학생의 감정과 자살 위험 신호를 살펴 상담센터로 연결하는 멀티 에이전트입니다."
- `docs/graph.png` 그림을 보여 주며 analyze → handoff / research(문서 워커·시스템 워커) → write → approve 흐름 설명.
- "학생·예약·상담사 데이터는 가상이며, 상담사 호출과 승인은 모사입니다."

## 1. 키 없이 시험 (30초)
```bash
python test_server.py
python test_graph.py
```
- PASS 문구를 보여 줌.

## 2. 한 흐름: RAG + MCP + 감정 + 승인 (1분 30초)
```bash
python project.py --case neutral
```
짚어 줄 로그:
- `analysis`: 감정=중립, 위험도=낮음, 의도=예약
- `tool_start search_guide` → 문서 1.3조 검색 (**RAG**)
- `tool_start get_student_status`, `get_slots` → 남은 7회, 가능 시간 3개 (**MCP**)
- `write` 답변 → `paused`(승인 대기) → `approval approve` → `approved_mock` (**승인 모사**)

## 3. 같은 질문에 감정 표현만 추가 (1분)
```bash
python project.py --case emotional
```
- `analysis`: 감정=우울, 근거="계속 우울하고"
- 답변 첫 문장이 감정을 먼저 인정함. **가능 시간·남은 횟수(사실)는 neutral과 동일**함을 나란히 비교.

## 4. 시스템 정보를 바꾸면 답변이 달라짐 (1분)
- `data/center_db.json`에서 `slots`의 `"booked": false`를 모두 `true`로 바꾸고 저장.
```bash
python project.py --case neutral
```
- `get_slots` 결과 `available: []` → 답변이 "신청 가능한 시간이 없다"로 바뀜.
- 끝나면 `center_db.json`을 원래대로 되돌림(Ctrl+Z 후 저장).
- (선택) `S2026001`의 `used_this_semester`를 `10`으로 바꿔 학기 한도 도달 답변도 보여 줌.

## 5. 이야기만 원할 때 (40초)
```bash
python project.py --case talk
```
- 의도=이야기 → 시스템 워커(MCP)를 부르지 않고 대화 지침만 검색, **승인 없이 종료**(`answered`).

## 6. 위험도 중간 / 높음 → 이관 (1분)
```bash
python project.py --case risk_mid
python project.py --case crisis
```
- risk_mid: 답변 끝에 109 안내가 반드시 들어감.
- crisis: 위험도=높음 → `node handoff` → `notify_counselor` 호출 → 고정 위기 문구, `handoff_mock`.
- `results/counselor_queue.jsonl`을 열어 `ALERT-0001`, `"delivery": "none(mock)"` 확인.
- "LLM이 위기 답변을 만들지 않고 코드가 고정 문구를 보냅니다. 실제 발송은 없습니다."

## 7. 예외 처리: 없는 학번 / 문서 밖 질문 / 승인 거절 (1분)
```bash
python project.py --case missing
python project.py --case unknown
python project.py --case neutral --decision reject
```
- missing: `id_check ok=false error=등록되지 않은 학번` → research 없이 학번 재확인만 요청, `needs_info`로 종료(승인 없음).
- unknown: 문서 1.8조 근거로 "성적 이의신청은 학사지원팀" 안내.
- reject: 같은 답변이 승인 대기에서 거절되어 `rejected_mock`으로 종료.
- 팁: `python tools/run_demo.py missing unknown`처럼 실행하면 이벤트가 색으로 구분되어 화면에서 보기 쉬움.

## 8. 마무리 (20초)
- 한계: 위험도·감정 추정은 틀릴 수 있음, 키워드 안전망의 오탐, 실제 서비스엔 당직 체계·동의 필요.
