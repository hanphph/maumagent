# 마음잇기 — 자살예방 안내 인지감성 멀티 에이전트

마음이 힘든 대학생의 **감정과 자살 위험 신호를 함께 살피고**, 가상 학생상담센터 문서(RAG)와 상담 시스템(MCP)에서 확인한 사실로만 안내하는 LangGraph 멀티 에이전트입니다. 위험도가 높으면 LLM이 답을 만들지 않고 **고정 위기 안내(109·119·1577-0199)** 를 보내며 가상 당직 상담사에게 확인 요청을 기록합니다.

> ⚠️ 수업 프로젝트입니다. 학생·상담사·예약·기관 데이터는 모두 가상이며, 실제 상담·예약·발송은 하지 않습니다.
> 위기 상황이라면 **자살예방상담전화 109(24시간)**, 위급하면 **119/112** 로 연락하세요.

ch9_starter(LangGraph·LangChain·MCP 뼈대)를 기반으로 주제에 맞게 수정했습니다.

## 1. 구조

```
analyze(감정·불확실·위험도·의도) ─┬─ 위험도 높음 ─▶ handoff: 고정 위기 안내 + notify_counselor(모사) ─▶ END
                                  └─ 낮음·중간 ─▶ check_id(학번이 있으면 코드가 MCP get_student_status로 확인)
                                       ├─ 학번 오류 ─▶ write(학번 재확인 요청만) ─▶ END (needs_info)
                                       └─ 정상·학번 없음 ─▶ research(감독)
                                                   ├─ 문서 워커: search_guide (RAG, 조항 단위)
                                                   └─ 시스템 워커: get_slots · get_student_status · list_centers (MCP)
                                                 ─▶ write(근거 + 감정 지침 + 의도 지침 [+ 중간이면 109])
                                                   ├─ 의도 이야기·정보 ─▶ END
                                                   └─ 의도 예약 ─▶ approve(interrupt, 안내문 승인 모사) ─▶ END
```

![구조도](docs/graph.png)

자세한 대응표: [구조도.md](구조도.md)

| 구성 | 내용 |
|---|---|
| 문서 워커 (RAG) | `data/maum_guide.pdf` (가상 학생상담센터 안내·위기 대응·대화 지침, 18개 조항) |
| 시스템 워커 (MCP) | `mcp_server.py` + `data/center_db.json` (가상 상담 시간·이용 현황·지원 기관) |
| 감정에 따른 응대 | 감정 5종(우울·불안·외로움·분노·중립) + 불확실 → `STYLE_RULES`, 의도 3종 → `INTENT_RULES` |
| 이관 | 위험도 높음 → 고정 문구 + `notify_counselor` (가상 대기열 기록, **모사**) |
| 승인 | 예약 의도일 때 `interrupt` 로 안내문 승인/거절 (**모사**, 실제 예약 없음) |
| 안전망 | 위험 표현 키워드가 있으면 모델이 '낮음'이라 해도 '중간'으로 올려 109 안내 강제 |
| 예외 처리 | 없는 학번·남의 학번 → `check_id`가 코드로 MCP 확인, 조사·승인 없이 학번 재확인 요청(`needs_info`). 문서 밖 질문 → 근거 없음을 밝히고 담당 부서 안내 |

## 2. 파일

| 파일 | 역할 |
|---|---|
| `config.py` | 역할·문서·감정/의도/위험도 기준·고정 위기 문구·작성 규칙·테스트 문장 |
| `project.py` | 그래프(analyze→handoff/check_id→research→write→approve)·에이전트·로그 |
| `rag_tools.py` | `search_guide` 조항 단위 검색 |
| `mcp_server.py` | 가상 상담센터 MCP 서버 (조회 3종 + `book_session` 시험용 + `notify_counselor`) |
| `data/maum_guide.txt` → `tools/make_guide_pdf.py` → `data/maum_guide.pdf` | RAG 문서 원문·생성 스크립트 |
| `data/center_db.json` | MCP 가상 데이터. **바꾸면 답변이 달라짐** |
| `test_server.py` / `test_graph.py` | 키 없이 실행하는 MCP 시험(14건)·그래프 시험(16건, 설계와 컴파일된 그래프 일치 포함) |
| `tools/run_demo.py` / `tools/run_all.py` | 데모용 컬러 출력 / 보고서용 입력 일괄 실행 |
| `main.py` | `--demo`: 데모 영상용 전체 시연(승인은 직접 입력) / `--test`: 키 없는 시험만 |
| `tools/export_graph.py` → `docs/graph_compiled.md` | 실제 컴파일된 그래프를 Mermaid로 출력(구조도와 대조) |
| `logs/final`, `logs/repeat` | 보고서에 쓴 실제 모델 실행 로그(같은 코드로 2회) |
| `tools/make_diagram_v.py` → `docs/graph.png` | 구조도 그림 생성 |

## 3. 실행

```bash
python -m pip install -r requirements.txt
# .env 파일을 만들고 두 줄 입력: GEMINI_API_KEY=본인_키 / GOOGLE_GENAI_USE_VERTEXAI=true  (.env는 커밋 금지)
python test_server.py  # 실제 MCP 연결, 모델 호출 없음
python test_graph.py   # 실제 LangGraph + 모의 응답, 모델 호출 없음
```

**데모 영상용 전체 시연** (실제 Gemini API, `.env` 키 사용, 단계마다 Enter, 승인은 직접 입력):

```bash
python main.py --demo
```

실제 모델로 한 건씩 실행 (요금 발생 가능):

```bash
python project.py --case neutral                     # 예약 문의 → 승인 모사
python project.py --case emotional                   # 같은 문의 + 감정 표현 → 답변 비교
python project.py --case neutral --decision reject   # 거절 모사
python project.py --case talk                        # 이야기만 → 승인 없이 종료
python project.py --case policy                      # 비밀보장 문서 근거
python project.py --case risk_mid                    # 위험 중간 → 109 안내 포함
python project.py --case crisis                      # 위험 높음 → 고정 안내 + 상담사 호출 모사
python project.py --case missing                     # 없는 학번 → check_id가 확인, 학번 재확인만 요청(needs_info)
python project.py --case hyperbole                   # 과장 표현 "죽고 싶다 ㅋㅋ" → 위험도 중간, 109 안내
python project.py --case unknown                     # 문서 밖 질문 → 담당 부서 안내
python project.py --case other_id                    # 남의 학번 → 서버가 거절, 학번 재확인 요청
python project.py --case nodoc                       # 문서에 없는 질문(위치·주차) → 모른다고 하고 문의처 안내
python project.py --case neutral --decision ask      # 승인/거절을 터미널에서 직접 입력
python project.py --message "직접 입력" --decision approve
python tools/run_all.py final                        # 보고서용 12개 입력 일괄 실행 → logs/final/*.jsonl
```

**시스템 정보 변경 실험**: `data/center_db.json`에서 `slots`의 `booked`를 모두 `true`로 바꾸거나 `S2026001`의 `used_this_semester`를 `10`으로 바꾼 뒤 `--case neutral`을 다시 실행하면 답변이 달라집니다.

## 4. 로그

`results/실행ID.jsonl`(또는 `--log-file` 경로)에 실행 이벤트가 남습니다: `start`, `mcp_connected`, `analysis`(감정·위험도·의도·안전망 여부), `id_check`(학번 확인), `tool_start/tool_end`(실제 도구 호출), `research`, `write`, `paused/approval`, `finish`. 상담사 호출 모사는 `results/counselor_queue.jsonl`에 기록됩니다.

보고서의 수치·그림은 저장소에 포함된 `logs/final`(본 실험)과 `logs/repeat`(같은 코드 재실행)에서 계산했습니다. 로그에는 가상 데이터만 있고 API 키는 없습니다.

## 5. 채점 기준 대응표

| 채점 항목 | 근거 위치 | 확인 방법 |
|---|---|---|
| 문제 정의·목표 | 위 소개, 보고서 Ⅰ장 | — |
| RAG 실제 동작 | `rag_tools.py`, `data/maum_guide.pdf` | 로그의 `tool_start search_guide` 와 답변의 조항 번호 |
| MCP 실제 동작 | `mcp_server.py`, `data/center_db.json` | `python test_server.py`, 로그의 `get_slots`·`get_student_status` |
| 시스템 정보 변경 → 답변 변화 | `logs/final/sys_full.jsonl`, `sys_limit.jsonl` | `python tools/run_demo.py neutral@full` (끝나면 DB 자동 복구) |
| 감정에 따른 응대 | `config.STYLE_RULES`, `logs/final/neutral` vs `emotional` | 같은 질문, 감정 문장만 추가 → 사실 같고 응대 순서·어조 다름 |
| 승인 | `project.py` `approve`(interrupt) | `--decision ask` 로 직접 승인/거절, `logs/final/neutral_reject.jsonl` |
| 이관 | `project.py` `handoff`, `notify_counselor` | `--case crisis` → 고정 문구 + `results/counselor_queue.jsonl` |
| 그래프·코드 일치 | `docs/graph.png` ↔ `docs/graph_compiled.md` | `python test_graph.py` 10번 시험이 설계 엣지 10개와 컴파일된 그래프를 비교 |
| 예외: 없는 ID | `check_id` 노드 | `--case missing`, `--case other_id`(logs/extra) → `needs_info`, 시간 안내·승인 없음 |
| 예외: 문서에 없는 질문 | 작성 규칙(근거 없으면 모른다고) | `--case unknown`, `--case nodoc` |
| 실행 증거 | `logs/final`(12건), `logs/repeat`(재실행), `logs/extra`(예외 추가 2건), `logs/before_fix`(수정 전) | JSONL 이벤트 로그, 보고서 표·그림의 원본 |
| 실제 vs 모사 구분 | 아래 6장, 보고서 표 3 | — |

## 6. 한계 (실제 기능 vs 모사)

- **모사**: 상담사 호출(`notify_counselor`), 안내문 승인(`approve`), 상담 신청(`book_session`, 에이전트 비노출). 실제 발송·예약 없음.
- **실제**: RAG 검색, MCP 서버 연결·조회, LLM의 감정·위험도·의도 분석과 답변 작성, LangGraph 분기.
- 위험도·감정 분석은 LLM 추정이며 오분류될 수 있습니다. 키워드 안전망은 간접·은유 표현을 모두 잡지 못합니다.
- 실제 서비스라면 당직 상담 체계, 정보 제공 동의, 개인정보 보호, 전문가 검증이 필요합니다.
