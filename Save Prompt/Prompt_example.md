첨부한 STDRIVEG600 데이터시트(`.md`), 원본 스키메틱, BOM(`.md`)과 이 워크스페이스의 `AGENTS.md`, `kicad` MCP 도구, 그리고 `scripts\autoroute.py`를 사용해서 초안용 KiCad PCB 프로젝트를 단계별 가이드 형태로 설계해 줘.

### [내 설계 요구사항]
- 작업 디렉토리: `C:\Users\4g030\Downloads\KICAD_TEST\MCP_TEST`
- 설계 대상: STDRIVEG600 기반 600V 하프브리지 게이트 드라이버 보드
- 기준 파일 우선순위: 회로 연결 및 부품 구성은 **첨부한 원본 스키메틱**을 최우선 기준으로 삼고, 전기적 제약과 레이아웃 규칙은 **`DS_stdriveg600.md`**를 따를 것. (BOM과 스키메틱 간 불일치 부품이 있으면 Step 1에서 보고하고 내 확인을 받을 것)

### [진행 방식 — 반드시 각 단계마다 나에게 요약해주고 확인받은 뒤 다음 단계로 넘어갈 것]

**Step 1. 데이터시트 & 스키메틱 분석 및 회로 기획 가이드 제시 (파일 생성 전)**
- `DS_stdriveg600.md`와 원본 스키메틱에서 STDRIVEG600(SO-16)의 핀 번호, 전원/접지 분리 구조(`VCC`, `PVCC`, `BOOT`, `OUT`, `SGND`, `PGND`, `HV`), 로직 입력(`LIN`, `HIN`, `SD/OD`) 및 게이트 구동 핀(`HON/HOFF`, `LON/LOFF`)을 정확히 확인해 줘.
- ① 전체 블록 구성(로직/전원부, 게이트 드라이버부, 하프브리지 파워 스테이지), ② STDRIVEG600 핀 할당표(핀 번호 / 핀 이름 / 연결 신호 / 비고), ③ 선정할 KiCad 심볼 및 풋프린트 목록(내장 라이브러리에 없으면 `lib_generate_symbol_from_pintable` / `lib_generate_footprint_ipc7351` 생성 계획 포함), ④ 스키메틱과 BOM 간 불일치 항목을 표로 정리해서 보여줘. 내가 승인하면 Step 2로 넘어가.

**Step 2. 회로도(`.kicad_sch`) 생성 및 ERC 검증**
- `kicad_create_new_project`와 `project_set_design_intent`로 프로젝트를 초기화해 줘.
- 블록별로 읽기 쉬운 배선형 회로도를 구성(`sch_get_pin_positions` -> `sch_analyze_net_compilation` -> 단일 `sch_build_circuit` 패스)하고, `VCC`, `HV`, `SGND`, `PGND` 등 필요한 전원 레일에 `PWR_FLAG`를 추가해 줘.
- `run_erc`, `schematic_design_rule_check`, `sch_visual_qa`를 실행해서 전기적 오류와 텍스트 겹침을 해결하고 회로도 요약(및 렌더링 이미지)을 보여줘.

**Step 3. 보드 외곽선 & 고전압/게이트 루프 고려 부품 배치(`.kicad_pcb`)**
- `pcb_set_board_outline`으로 보드 테두리를 그리고 `pcb_sync_from_schematic`으로 풋프린트를 불러와 줘.
- **배치 규칙(`DS_stdriveg600.md` 준수):**
  - 제어 커넥터(`J2`, `J3`, `J6`)는 로직 측 가장자리, 고전압 입출력 커넥터(`J1`)는 반대편 파워 측 가장자리에 배치해 고전압과 저전압 영역을 분리할 것.
  - 파워 스위치(`Q1/Q2`)는 `STDRIVEG600` 바로 옆에 밀착 배치해 게이트 루프 인덕턴스를 최소화할 것.
  - 바이패스 커패시터(`C13`, `C16`, `C17` 등)는 `pcb_place_decoupling_caps` 등을 활용해 `VCC-SGND`, `PVCC-PGND`, `BOOT-OUT` 핀 바로 옆에 배치할 것.
  - GND 구리 영역(`pcb_add_zone`)은 **로직 영역(`SGND`)에만 제한**하고, 고전압 노드(`HV`, `OUT`, `BOOT`) 주변에는 충분한 이격 거리를 확보해 구리를 덮지 말 것.
- `pcb_visual_qa`로 배치 상태를 점검하고 부품 배치 좌표/요약을 알려줘.

**Step 4. 헤드리스 자동배선 & 최종 설계 가이드 리포트**
- `AGENTS.md` 규칙에 따라 KiCad 내장 Python으로 아래 명령을 실행해 자동배선과 트레이스 폭 보정, Zone 리필, DRC를 한 번에 수행해 줘:
  `"C:\Program Files\KiCad\10.0\bin\python.exe" scripts\autoroute.py "<보드경로>.kicad_pcb" --min-width 0.25 --passes 80`
- 최종 완료 후 아래 내용을 포함한 **`설계가이드.md`** 파일을 프로젝트 폴더 안에 만들어 줘:
  1. 생성된 파일 경로 (`*.kicad_sch`, `*_routed.kicad_pcb`, `*.drc.json`)
  2. 확정된 핀맵 & BOM(부품 목록) 표
  3. DRC 결과 요약 및 남은 주의사항
  4. 내가 KiCad에서 `*_routed.kicad_pcb`를 열어 수동으로 다듬어야 할 핵심 체크포인트 (게이트 구동 루프 폭/길이, 켈빈 소스 `PGND`/`OUT` 리턴 경로 분리, `HV`/`OUT` 고전압 이격 거리(Clearance/Creepage), 파워 루프 폴리곤 보강)