# MCU 데이터시트 기반 AI 대화형 PCB 초안 설계 가이드 & 프롬프트

이 문서는 AI 에이전트 채팅창(Claude Desktop, VS Code Copilot Agent, Claude Code, Cursor, Antigravity 등 `kicad` 및 `kicad-autoroute` MCP 서버가 연결된 채팅창)에 **MCU 데이터시트(PDF/핀맵)** 와 **간단한 사양**만 입력해 대략적인 KiCad 회로도·PCB 기판 초안을 뽑아내는 실전 가이드입니다.

---

## 1. 시작 전 준비 (딱 3가지)

1. **실행하기**:
   - **Claude Desktop 사용 시**: `start_claude_kicad.bat`을 더블클릭합니다(3초 후 자동 실행). `kicad`(`kicad-mcp-pro` 294개 도구)와 `kicad-autoroute`(`AGENTS.md` 규칙 및 헤드리스 자동배선 도구) MCP 서버가 자동으로 연결됩니다.
   - **VS Code / Antigravity / Cursor 사용 시**: `C:\Users\4g030\Downloads\KICAD_TEST` 폴더를 워크스페이스로 엽니다. 폴더 안의 `AGENTS.md`와 `.vscode\mcp.json`을 AI가 자동으로 읽습니다.
2. **데이터시트 파일 준비**: 사용할 MCU(및 주요 센서/전원 IC)의 데이터시트 PDF를 워크스페이스 안(예: `datasheets\` 폴더)에 넣거나, 채팅창에 직접 첨부합니다.
   - *팁*: 수백 페이지짜리 전체 레퍼런스 매뉴얼보다 **Pinout(핀 배치), Package(패키지 치수), Typical Application / Power Supply(권장 전원·디커플링 회로)** 가 들어 있는 **Datasheet PDF**가 가장 정확합니다.
3. **내가 정해줄 최소 정보 5가지**:
   - **MCU 정확한 파트명 & 패키지** (예: `STM32G030F6P6, TSSOP-20` 또는 `ESP32-C3-WROOM-02`)
   - **입력 전원 & 동작 전압** (예: `USB-C 5V 입력 -> LDO로 3.3V 변환`)
   - **연결할 인터페이스 / 주변장치** (예: `SWD 디버그 4핀 헤더, UART 4핀 헤더, I2C 센서 커넥터 1개, 상태 LED 1개, 리셋 버튼`)
   - **희망 보드 크기 & 층수** (예: `50 x 35 mm, 2층 기판, M3 마운팅 홀 4개`)
   - **제조사 기준 (선택)** (예: `JLCPCB 기본 2층 공정`)

---

## 2. AI가 내부에서 수행하는 5단계 자동 설계 흐름

프롬프트를 입력하면 AI가 아래 도구들을 순서대로 호출해 기판을 만듭니다.

```
[사용자: 데이터시트 PDF + 5줄 사양 입력]
        │
        ▼
① 설계 기획 & 핀맵 확정 (AI + 데이터시트 분석)
   - 전원/디커플링, 리셋/부트, 클럭, 디버그 포트, 통신 핀 할당표 작성 후 사용자 확인
        │
        ▼
② 프로젝트 & 회로도(.kicad_sch) 생성  [kicad-mcp-pro]
   - kicad_create_new_project / project_set_design_intent
   - 내장 심볼 검색(lib_search_symbols) 또는 핀 테이블로 심볼 생성(lib_generate_symbol_from_pintable)
   - 블록별 배선 회로도 작성(sch_get_pin_positions -> sch_build_circuit)
   - 전기 규칙/주변회로 누락 검사(run_erc, schematic_design_rule_check, sch_visual_qa)
        │
        ▼
③ PCB 보드 외곽선 & 부품 자동 배치(.kicad_pcb)  [kicad-mcp-pro]
   - 보드 테두리 생성(pcb_set_board_outline) + 회로도 동기화(pcb_sync_from_schematic)
   - 기능별 자동 배치(pcb_auto_place_force_directed) + 디커플링 캡 밀착 배치(pcb_place_decoupling_caps)
   - GND 구리 영역 추가(pcb_add_zone) + 실크 겹침 정리(pcb_visual_qa / pcb_fix_readability)
        │
        ▼
④ 헤드리스 자동배선 & 후처리(*_routed.kicad_pcb)  [autoroute_board MCP / scripts\autoroute.py]
   - DSN 내보내기 -> FreeRouting 2.5.0 자동배선 -> SES 임포트 -> 트레이스 폭 보정 -> GND 리필 -> .kicad_pro/.kicad_dru 규칙 동기화 -> DRC
        │
        ▼
⑤ 설계 가이드 리포트 출력
   - 핀 할당표 + 주변회로 요약 + 회로도/PCB 미리보기 + DRC 결과 + 사람이 다듬을 체크리스트
```

---

## 3. 복사해서 바로 쓰는 마스터 프롬프트 (단계별 대화형 — 가장 추천)

아래 블록을 통째로 복사해 채팅창에 붙여넣고, **`[대괄호]` 부분만 본인 사양으로 바꾼 뒤 데이터시트 PDF를 첨부**해 보내세요.

```markdown
첨부한 MCU 데이터시트와 이 워크스페이스의 `AGENTS.md` 규칙(`get_kicad_agent_rules`), `kicad` MCP 도구, 그리고 `autoroute_board` MCP 도구(또는 `scripts\autoroute.py`)를 사용해서 초안용 KiCad PCB 프로젝트를 단계별 가이드 형태로 설계해 줘.

### [내 설계 요구사항]
- 프로젝트 폴더명: `[예: Work/my_mcu_board]`
- 메인 MCU (정확한 패키지 포함): `[예: STM32F103C8T6 (LQFP-48)]`
- 전원 구성: `[예: USB Type-C(전원 전용 5V, CC핀 5.1k 풀다운 포함) -> AMS1117-3.3 LDO -> +3V3]`
- 필수 포함 회로 및 커넥터:
  1. `[예: 데이터시트 권장 VDD/VDDA 핀별 100nF 디커플링 커패시터 + 벌크 10uF]`
  2. `[예: NRST 리셋 스위치(10k 풀업 + 100nF), BOOT0 점퍼 헤더]`
  3. `[예: SWD 디버그용 1x4 2.54mm 핀헤더 (3V3, SWDIO, SWCLK, GND)]`
  4. `[예: UART1(1x4 핀헤더), I2C1 센서용 1x4 핀헤더(4.7k 풀업 저항 포함)]`
  5. `[예: 전원 표시 LED 1개, GPIO 제어용 상태 LED 1개]`
- 보드 물리 사양: `[예: 가로 50mm x 세로 40mm, 2층 기판(F.Cu / B.Cu), 모서리 M3 마운팅 홀 4개]`
- 배선/제조 기준: `[예: 일반 신호선 최소 0.25mm, 전원선(5V/3V3/GND) 0.5mm, 양면 GND 구리 영역(Zone) 적용]`

### [진행 방식 — 반드시 각 단계마다 나에게 요약해주고 확인받은 뒤 다음 단계로 넘어갈 것]

**Step 1. 데이터시트 분석 & 회로 기획 가이드 제시 (파일 생성 전)**
- 첨부한 데이터시트에서 패키지 핀 번호, 전원 핀(VDD/VSS/VDDA 등), 부트/리셋 조건, 크리스탈/디버그 핀을 정확히 확인해 줘.
- ① 전체 블록 구성, ② MCU 핀 할당표(핀 번호 / 핀 이름 / 연결 신호 / 비고), ③ 선정할 KiCad 심볼 및 풋프린트 목록(내장 라이브러리에 없으면 `lib_generate_symbol_from_pintable` / `lib_generate_footprint_ipc7351` 생성 계획 포함)을 표로 깔끔하게 정리해서 보여줘. 내가 승인하면 Step 2로 넘어가.

**Step 2. 회로도(`.kicad_sch`) 생성 및 ERC 검증**
- `kicad_create_new_project`와 `project_set_design_intent`로 프로젝트를 초기화해 줘.
- 블록별로 읽기 쉬운 배선형 회로도를 구성(`sch_get_pin_positions` -> `sch_analyze_net_compilation` -> 단일 `sch_build_circuit` 패스)하고, 전원 레일마다 `PWR_FLAG`를 추가해 줘.
- `run_erc`, `schematic_design_rule_check`, `sch_visual_qa`를 실행해서 전기적 오류와 텍스트 겹침을 해결하고 회로도 요약(및 렌더링 이미지)을 보여줘.

**Step 3. 보드 외곽선 & 부품 대략 배치(`.kicad_pcb`)**
- `pcb_set_board_outline`으로 보드 테두리를 그리고 `pcb_sync_from_schematic`으로 풋프린트를 불러와 줘.
- 커넥터/스위치는 보드 가장자리에, MCU는 중앙에, 디커플링 커패시터는 `pcb_place_decoupling_caps`로 MCU 전원 핀 가까이에 배치하고 앞/뒷면 GND 구리 영역(`pcb_add_zone`)을 설정해 줘.
- `pcb_visual_qa`로 배치 상태를 점검하고 부품 배치 좌표/요약을 알려줘.

**Step 4. 헤드리스 자동배선 & 최종 설계 가이드 리포트**
- `AGENTS.md` 규칙에 따라 `kicad-autoroute` MCP의 `autoroute_board` 도구(`min_width_mm: 0.25`, `passes: 80`)를 호출하거나, 터미널에서 아래 명령을 실행해 자동배선과 트레이스 폭 보정, Zone 리필, DRC를 한 번에 수행해 줘:
  `"C:\Program Files\KiCad\10.0\bin\python.exe" scripts\autoroute.py "<보드경로>.kicad_pcb" --min-width 0.25 --passes 80`
- 최종 완료 후 아래 내용을 포함한 **`설계가이드.md`** 파일을 프로젝트 폴더 안에 만들어 줘:
  1. 생성된 파일 경로 (`*.kicad_sch`, `*_routed.kicad_pcb`, `*.drc.json`)
  2. 확정된 핀맵 & BOM(부품 목록) 표
  3. DRC 결과 요약 및 남은 주의사항
  4. 내가 KiCad에서 `*_routed.kicad_pcb`를 열어 수동으로 다듬어야 할 핵심 체크포인트(전원 루프, 크리스탈/USB 차동선, 커넥터 방향 등)
```

---

## 4. 더 짧게 쓰고 싶을 때 (5줄 요약형 프롬프트)

복잡한 지정 없이 **초안만 빠르게** 보고 싶을 때는 데이터시트 PDF만 첨부하고 아래처럼 보내셔도 됩니다.

```markdown
첨부한 데이터시트의 `[MCU 모델명, 패키지]`로 동작하는 최소 동작 개발보드(브레이크아웃 보드)를 KiCad로 설계해 줘.
- 전원: `[예: 5V 핀헤더 입력 -> 3.3V LDO]`
- 기능: `[예: 필수 디커플링/리셋 회로, 디버그 헤더, 남는 GPIO는 양옆 2.54mm 핀헤더로 인출, 전원/상태 LED]`
- 기판: `[예: 50x30mm 2층 기판, 양면 GND Zone, 최소 선폭 0.25mm]`

먼저 데이터시트 기준으로 **핀 할당표와 필수 주변회로 가이드**를 표로 정리해서 나한테 확인받고, 승인하면 `kicad` MCP 도구로 `Work/[폴더명]`에 회로도와 부품 배치까지 만든 다음 `autoroute_board` MCP 도구(또는 `scripts\autoroute.py`)로 자동배선(`*_routed.kicad_pcb`)과 DRC까지 돌려서 `설계가이드.md`로 정리해 줘.
```

---

## 5. 초안 기판을 뽑은 뒤 사람이 KiCad에서 확인할 5가지 (실무 팁)

AI + FreeRouting이 뽑아준 `*_routed.kicad_pcb`는 **"핀 연결·주변회로·대략적인 부품 배치·1차 배선이 끝난 70~80% 초안 가이드"** 로 활용하실 때 가장 강력합니다. 발주(Gerber 출력) 전 아래 5가지만 KiCad에서 눈으로 점검하세요.

1. **데이터시트 핀 번호 대조**: 특히 같은 MCU라도 패키지(QFN vs LQFP vs TSSOP)마다 전원/핀 번호가 다르므로 MCU 핀 번호만 1분 정도 대조합니다.
2. **커넥터/스위치 위치와 방향**: USB 포트나 핀헤더가 보드 바깥쪽을 향하고 있는지, 케이블을 꽂을 때 다른 부품과 간섭이 없는지 위치만 살짝 옮겨 줍니다. (위치를 옮긴 뒤 `start_claude_kicad.bat`에 `.kicad_pcb` 파일을 드래그 앤 드롭하면 10초 만에 재배선됩니다!)
3. **디커플링 커패시터 & 크리스탈**: 100nF 커패시터와 크리스탈이 MCU 핀 바로 옆에 붙어 있는지 확인합니다.
4. **전원 트랙 굵기**: 대전류가 흐르는 입력 전원선(5V, 모터/히터 전원 등)은 더 두껍게 조정하거나 구리 영역(Zone)으로 연결합니다.
5. **최종 DRC 확인**: KiCad PCB 편집기에서 `검증 -> 설계 규칙 검사기(DRC)`를 한 번 돌려 경고(실크스크린 잘림 등)까지 마무리한 뒤 거버(Gerber)를 출력합니다.
