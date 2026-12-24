# KiCad MCP AI 자동화 설계 파이프라인

사용자가 자연어로 회로 설계를 요청하면 AI가 **회로도 작성 → ERC 검사 → PCB 부품 배치 → 자동배선 → DRC 검증 → 제조 파일 생성**까지 전 과정을 수행하고, 진행 상황을 웹 모니터 페이지로 실시간 확인할 수 있는 자동화 환경입니다.

> [!NOTE]
> `kicad-ai-assistance` 사용 시 Claude API 호출에 따른 추가 비용이 발생하므로, 본 프로젝트는 **`kicad-mcp-pro`를 로컬 MCP 서버로 직접 구동**하는 방식을 채택했습니다.

---

## 핵심 설계 원칙: 무간섭 (Non-intrusive)

- **백그라운드 실행**: AI의 모든 작업은 파일 기반 및 CLI로 수행됩니다.
- **작업 방해 없음**: 사용자의 마우스·키보드·화면 포커스를 점유하지 않습니다.
- **실시간 확인**: 설계 결과는 자동 갱신되는 웹 모니터와 KiCad 파일로 확인합니다.

### 동작 구조

| 구분 | 동작 방식 | 비고 |
| :--- | :--- | :--- |
| **쓰기 (설계)** | MCP 도구가 `.kicad_sch` / `.kicad_pcb` 파일을 직접 수정 | 열린 KiCad 창에는 `파일 → 되돌리기(Revert)`로 반영 |
| **읽기 (상태)** | KiCad GUI의 IPC API 서버를 통해 열린 문서의 선택 상태·네트 조회 | `kicad_common.json`에서 IPC 서버 활성화 필요 |
| **시청 (모니터)** | 단계 완료 시 `monitor/frames/`에 SVG/PNG 렌더 저장 | 웹 모니터가 2초마다 자동 폴링하여 화면 갱신 |

---

## 사전 준비 및 빠른 시작

1. **작업 폴더 생성**
   - 임의의 경로에 워크스페이스 폴더를 생성합니다. (예: `C:\Users\<USER>\Downloads\KICAD_TEST`)
2. **KiCad 설치**
   - [KiCad 공식 다운로드 페이지](https://www.kicad.org/download/)에서 설치합니다. (본 환경 기준 `10.0.9`)
3. **VS Code 환경에서 초기 세팅 프롬프트 실행**
   - [VS Code 초기 세팅 프롬프트](https://github.com/LDG-eng/kicad-ai-automation/blob/main/Save%20Prompt/Prompt%20Execution%20in%20VS%20Code)
   > [!IMPORTANT]
   > MCP 설정 완료 후 VS Code가 `kicad-mcp-pro` 도구를 인식하도록 창을 한 번 새로고침(`Ctrl+Shift+P` → `Reload Window`)해야 합니다.

---

## 환경 구축 및 트러블슈팅 내역

### 1단계: PC 환경 및 KiCad 10.0.9 경로 확인
| 항목 | 경로 / 버전 | 상태 |
| :--- | :--- | :--- |
| **OS / 워크스페이스** | Windows 10 Pro / `C:\Users\<USER>\Downloads\KICAD_TEST` | 확인 완료 |
| **KiCad CLI** | `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe` (`10.0.9`) | 정상 동작 |
| **KiCad 내장 Python** | `C:\Program Files\KiCad\10.0\bin\python.exe` (`Python 3.11.18`) | `import pcbnew` 정상 |
| **시스템 Python** | `%LOCALAPPDATA%\Programs\Python\Python312\python.exe` (`3.12.10`) | 확인 완료 |
| **KiCad 설정 폴더** | `%APPDATA%\kicad\10.0` | 확인 완료 |

### 2단계: `uvx` 및 `kicad-mcp-pro` 설치 · 호환성 해결
- **환경**: `%USERPROFILE%\.local\bin\uvx.exe` (`uv 0.14.0`)
- **원인**: `kicad-mcp-pro`는 Python 3.13 이상이 필요하나, 버전을 지정하지 않으면 `uvx`가 Python 3.15를 선택해 `pynng` C 컴파일러 빌드 오류가 발생함.
- **해결**: 시스템 Python 3.12는 건드리지 않고 `uvx --python 3.13 kicad-mcp-pro`로 버전을 고정해 프리빌드 패키지(`v4.37.1`)를 설치하고, `health` 검사에서 `kicad-cli` 정상 탐지(`Status: ok`)를 검증함.

### 3단계: KiCad IPC API 서버 및 라이브러리 테이블 점검
- `%APPDATA%\kicad\10.0\kicad_common.json` 내 `"api": { "enable_server": true }` 활성화 확인.
- 동일 경로의 `sym-lib-table`, `fp-lib-table`이 KiCad 10 기본 템플릿을 정상 참조하므로 기존 설정 유지.

### 4단계: FreeRouting 2.5.0 + 포터블 JRE 25 설치 (`tools\`)
시스템 Java 설치 및 버전 충돌을 피하기 위해 워크스페이스 내부 `tools\` 폴더에 독립 실행 환경을 구성했습니다.
- **FreeRouting**: DSN 크래시 버그가 있는 네이티브 CLI 대신 안정적인 `tools\freerouting-2.5.0.jar` 사용.
- **포터블 Java**: Adoptium Temurin OpenJDK JRE 25 (`25.0.5.1`)를 `tools\jre25\bin\java.exe`에 배치하고 `--help` 실행 검증 완료.

### 5단계: 백그라운드 자동배선 · 후처리 · DRC 파이프라인 구축
KiCad GUI를 건드리지 않고 파일 기반으로 자동배선과 검증을 수행하는 스크립트 및 에이전트 규칙을 구축했습니다.

- **`AGENTS.md`**: AI 에이전트 무간섭 원칙, FreeRouting 필수 옵션(`--gui.enabled=false --router.automatic_neckdown=false`), 후처리 규칙 정의
- **`kicad_common.py`**: 공통 경로 관리, KiCad 열림 잠금파일(`~*.lck`) 감지, `kicad-cli pcb drc` 실행 및 JSON 결과 요약
- **`dsn_export.py`**: 풋프린트 유무 및 `Edge.Cuts` 보드 외곽선 사전 검증 후 Specctra `.dsn` 내보내기
- **`ses_import.py`**:
  - 원본 덮어쓰기 방지 (`*_routed.kicad_pcb`로 별도 저장)
  - **KiCad 10 바인딩 버그 우회**: `track.GetEffectiveNetClass()`가 미매핑 객체를 반환하는 문제를 `m_NetSettings.GetEffectiveNetClass(net_name)`으로 대체해 넷클래스 규정폭을 정확히 읽고 넥다운된 배선을 자동 보정(widen)
  - **구리 영역(Zone) 자동 리필**: 새 배선과 기존 GND pour 간 클리어런스 위반 방지를 위해 `ZONE_FILLER` 리필 후 DRC 수행
- **`autoroute.py`**: `DSN 내보내기 → FreeRouting(워치독 타임아웃 포함) → SES 적용/선폭 보정/Zone 리필 → DRC` 4단계 통합 실행
- **실제 보드 검증 결과**: KiCad 데모 보드에서 배선 59개 삭제 후 자동배선 + 인위적으로 0.01mm로 축소한 33개 배선의 규정폭(0.8mm) 복원 테스트 모두 **DRC 위반 0건, 미연결 0건(PASS)** 확인.

### 6단계: Windows 보안 "허용되지 않은 변경이 차단됨" 해결
- **원인**: Windows 보안 이벤트 로그(ID 1123) 분석 결과, 알PDF(ESTsoft)가 사용자 환경변수 `TMPDIR`을 랜섬웨어 보호 폴더 내부(`C:\Users\Public\Documents\ESTsoft\CreatorTemp`)로 설정해 `python.exe`와 `kicad-cli.exe`의 임시 파일 생성이 차단됨.
- **해결**: 제어된 폴더 액세스 기능을 끄지 않고, 모든 `.bat` 파일·Python 스크립트·MCP 실행 환경에서 `TMPDIR`을 표준 임시 폴더(`%LOCALAPPDATA%\Temp`)로 자동 우회하도록 패치해 차단 경고 0건 확인.

### 7단계: VS Code 및 Claude Desktop MCP 연동
- **VS Code (`mcp.json`)**:
  - `kicad-mcp-pro` 294개 전체 도구(`--profile full --mode write`) 연결 완료.
  - `mcp.json`에서 바로 `Start` 클릭 시 발생하는 `Send a message first` 오류는 Copilot 채팅 세션에 첫 메시지를 먼저 보낸 뒤 서버를 시작해 해결.
- **Claude Desktop**:
  - Microsoft Store 버전의 경우 `%APPDATA%\Claude`가 아닌 `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`을 읽는 경로 특성을 확인해 두 경로 모두에 `kicad` MCP 서버(`full` 프로필, `write` 모드) 등록.
  - `kicad_get_server_info`, `kicad_get_project_info`, `pcb_get_board_summary`, `pcb_get_layers` 도구 정상 응답 검증 완료.

### 8단계: 단일 통합 런처 및 `kicad-autoroute` MCP 서버 구축

실행 자동화, 자동배선 MCP 연동, 설계 가이드 문서를 하나로 통합해 구성했습니다.

- **`start_claude_kicad.bat` (단일 통합 런처)**
  - Claude Desktop 실행, 자동배선, 웹 대시보드, 환경 점검 기능을 하나의 배치 파일로 통합 제공합니다.
  - 실행 시 포터블 JRE 25 경로(`KICAD_MCP_JAVA_EXECUTABLE`)와 워크스페이스 기본 루트 설정을 자동으로 구성합니다.
- **`autoroute_mcp.py` (`kicad-autoroute` 로컬 MCP 서버)**
  - KiCad 내장 Python 표준 라이브러리만으로 동작하며, Claude Desktop 및 `.vscode/mcp.json`에 자동 등록됩니다.
  - **제공 도구**
    - `get_kicad_agent_rules`: `AGENTS.md` 설계 규칙 및 워크스페이스 내 보드 목록 조회
    - `autoroute_board`: `autoroute.py` 파이프라인(`--gui.enabled=false --router.automatic_neckdown=false` → 트레이스 폭 보정(widen) → Zone 리필 → `*_routed.kicad_pcb` 비파괴 저장 → DRC)을 Claude 채팅창에서 직접 실행
    - `run_board_drc`: 보드 단독 헤드리스 DRC 실행
    - `check_kicad_environment`: 5대 핵심 구성 요소 상태 점검
  - **제공 리소스 / 프롬프트**: `kicad://workspace/AGENTS.md`, `kicad://workspace/design-guide`, `kicad_pcb_design_rules`
- **설계 가이드 문서**
  - 통합 런처 및 MCP 도구 워크플로에 맞춘 `AGENTS.md` 및 `AI_PCB_설계가이드_프롬프트.md`를 함께 구성했습니다.

#### `start_claude_kicad.bat` 사용 방법

| 실행 방법 | 동작 |
| :--- | :--- |
| **그냥 더블클릭** | 통합 메뉴(`[1] Claude`, `[2] 자동배선`, `[3] 웹 대시보드`, `[4] 환경 점검`) 표시 후 3초 뒤 `[1] Claude Desktop` 자동 실행 |
| **`.kicad_pcb` 파일 드래그 앤 드롭** | 메뉴 대기 없이 즉시 자동배선 실행 (`*_routed.kicad_pcb` + `*.drc.json` 생성) |
| **프로젝트 폴더 / `.kicad_pro` 드래그 앤 드롭** | 해당 프로젝트를 활성 폴더로 지정해 즉시 Claude Desktop 실행 |
| `start_claude_kicad.bat --autoroute ...` | CLI에서 자동배선 실행 (`--min-width 0.25 --passes 80` 등 옵션 전달 가능) |
| `start_claude_kicad.bat --dashboard` | `kicad-mcp-pro` 웹 대시보드(`http://127.0.0.1:3334`) 실행 |
| `start_claude_kicad.bat --check` | 5개 핵심 구성 요소 환경 점검 실행 |
| `start_claude_kicad.bat --sync-only` | Claude 재시작 없이 MCP 설정 파일만 갱신 |

---

## 실행 방법

1. 설계하고자 하는 회로의 **Schematic / Datasheet** 파일을 준비해 첨부합니다.
2. 아래 예시 프롬프트를 작업 환경과 설계 의도에 맞게 수정한 뒤 Claude 대화창에 붙여넣어 실행합니다.
   - [AI_PCB_설계가이드](https://github.com/LDG-eng/kicad-ai-automation/blob/main/Example/AI_PCB_Design_Guide_Prompt.md)

---

## 저장소 제외 항목 및 클론 후 준비 (tools 폴더 관련 오류 시)

용량 제한과 개인 환경 보호를 위해 아래 항목은 GitHub 저장소에서 제외되어 있습니다.

| 제외 항목 | 제외 이유 |
| :--- | :--- |
| `.vscode/mcp.json` | 로컬 사용자 이름 및 절대 경로 포함 (`start_claude_kicad.bat` 실행 시 자동 생성) |
| `tools/jre25/` (179 MB), `tools/freerouting-2.5.0.jar` (61.6 MB) | GitHub 파일 용량 제한 |
| `Work/` 전체 | 개인 설계 프로젝트 |

> [!IMPORTANT]
> 저장소를 클론한 직후에는 `tools\` 폴더가 비어 있어 자동배선이 동작하지 않습니다. 아래 두 파일을 직접 받아 지정된 경로에 배치한 뒤 런처를 실행하세요.

1. **FreeRouting 2.5.0 JAR 다운로드**
   - [FreeRouting Releases](https://github.com/freerouting/freerouting/releases)에서 `freerouting-2.5.0.jar`를 다운로드해 `tools\freerouting-2.5.0.jar`에 배치합니다.
2. **포터블 JRE 25 다운로드**
   - [Adoptium Temurin OpenJDK](https://adoptium.net/)에서 Windows x64용 JRE 25 (`.zip`)를 다운로드해 `tools\jre25\` 경로에 압축 해제합니다. (`tools\jre25\bin\java.exe`가 존재하도록 구성)
3. **MCP 설정 자동 생성**
   - `start_claude_kicad.bat --sync-only` 또는 런처를 실행하면 현재 PC 경로에 맞춰 `.vscode/mcp.json`과 Claude Desktop 설정이 자동 생성됩니다.

---

## 추가 보완 스크립트

실행 중 IPC 연결이 끊기거나 MCP 권한 모드(`read`/`write`)를 전환해야 할 때 사용할 수 있는 유틸리티입니다.

- [KiCad GUI 활성화 및 IPC 서버 연결 (`fix_kicad_ipc.py`)](https://github.com/LDG-eng/kicad-ai-automation/blob/main/Save%20Prompt/fix_kicad_ipc.py)
- [MCP 실행 모드 변경 (`set_mcp_mode.py`)](https://github.com/LDG-eng/kicad-ai-automation/blob/main/Save%20Prompt/set_mcp_mode.py)

---

## 참고 자료 (출처)

- [Wellcoms KiCad AI 자동화 가이드](https://www.wellcoms.co.kr/info/145/#doc-sec-1)
