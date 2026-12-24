# KiCad MCP AI 자동화 설계 파이프라인

사용자가 자연어로 회로 설계를 요청하면 AI가 **회로도 작성 → ERC 검사 → PCB 부품 배치 → 자동배선 → DRC 검증 → 설계 가이드 리포트 생성**까지 전 과정을 수행하고, `kicad-mcp-pro` 웹 대시보드 및 시각 검증 렌더로 결과를 확인할 수 있는 자동화 환경입니다.

> [!NOTE]
> `kicad-ai-assistance` 사용 시 Claude API 호출에 따른 추가 비용이 발생하므로, 본 프로젝트는 **`kicad-mcp-pro`와 `kicad-autoroute`를 로컬 MCP 서버로 직접 구동**하는 방식을 채택했습니다.

---

## 핵심 설계 원칙: 무간섭 · 비파괴 (Non-intrusive)

- **백그라운드 실행**: AI의 모든 작업은 파일 기반, `kicad-cli`, KiCad 내장 Python(`pcbnew`)으로 수행됩니다.
- **작업 방해 및 덮어쓰기 없음**: 사용자의 마우스·키보드·화면 포커스를 점유하지 않으며, 자동배선 결과는 원본 보드를 건드리지 않고 항상 `*_routed.kicad_pcb`로 별도 저장합니다.
- **시각 검증 및 대시보드**: 단계별 렌더(`sch_visual_qa` / `pcb_visual_qa`), 내장 웹 대시보드(`http://127.0.0.1:3334/`), KiCad 파일로 결과를 즉시 확인합니다.

### 동작 구조

| 구분 | 동작 방식 | 비고 |
| :--- | :--- | :--- |
| **쓰기 (설계)** | MCP 도구가 `.kicad_sch` / `.kicad_pcb` 파일을 직접 생성·수정 | 열린 KiCad 창에는 `파일 → 되돌리기(Revert)`로 반영 (자동배선은 `*_routed.kicad_pcb`로 분리 저장) |
| **읽기 (상태)** | 파일 파싱 및 KiCad GUI의 IPC API 서버를 통해 문서 상태·네트 조회 | `kicad_common.json`에서 IPC 서버 활성화 필요 |
| **검증 / 대시보드** | `output/` 시각 검증 렌더(SVG/PNG), `*.drc.json`, 웹 대시보드(`:3334`) | `start_claude_kicad.bat --dashboard`로 대시보드 실행 가능 |

---

## 사전 준비 및 빠른 시작

### 방법 A. 이 저장소를 클론해 바로 사용하기 (권장)

저장소의 `tools/` 폴더에 **포터블 OpenJDK JRE 25**와 **FreeRouting 2.5.0 JAR**가 이미 내장되어 있어 별도의 Java·FreeRouting 설치가 필요하지 않습니다.

1. **필수 프로그램 2가지 설치**
   - **KiCad 10**: [KiCad 공식 다운로드 페이지](https://www.kicad.org/download/)에서 설치 (본 환경 기준 `10.0.9`, 기본 경로 `C:\Program Files\KiCad\10.0\`)
   - **`uv` (`uvx`)**: PowerShell에서 `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"` 또는 `pip install --user uv`로 설치 (`%USERPROFILE%\.local\bin\uvx.exe`)
2. **저장소 클론**
   ```powershell
   git clone https://github.com/LDG-eng/kicad-ai-automation.git
   cd kicad-ai-automation
   ```
3. **통합 런처 실행**
   - `start_claude_kicad.bat`을 더블클릭합니다. 현재 PC의 사용자 경로에 맞춰 **Claude Desktop**과 **VS Code(`.vscode/mcp.json`)** 의 MCP 설정이 자동 생성됩니다.
   - 환경이 정상 준비되었는지 먼저 확인하려면 `start_claude_kicad.bat --check`를 실행하세요.

### 방법 B. 빈 폴더에서 프롬프트로 처음부터 구축하기

- 빈 워크스페이스 폴더를 열고 [VS Code 초기 세팅 프롬프트](./Save%20Prompt/Prompt%20Execution%20in%20VS%20Code)를 AI 에이전트에 입력해 1단계부터 순차 구축할 수도 있습니다.
  > [!IMPORTANT]
  > VS Code에서 MCP 설정을 처음 생성·수정한 뒤에는 `kicad` 및 `kicad-autoroute` 도구를 인식하도록 창을 한 번 새로고침(`Ctrl+Shift+P` → `Developer: Reload Window`)해야 합니다.

---

## 환경 구축 및 트러블슈팅 내역

### 1단계: PC 환경 및 KiCad 10.0.9 경로 확인
| 항목 | 경로 / 버전 | 상태 |
| :--- | :--- | :--- |
| **OS / 워크스페이스** | Windows 10/11 / 저장소 루트 폴더 (`<repo_root>`) | 확인 완료 |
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

### 4단계: FreeRouting 2.5.0 + 포터블 JRE 25 내장 (`tools\`)
시스템 Java 설치 및 버전 충돌을 피하기 위해 워크스페이스 내부 `tools\` 폴더에 독립 실행 환경을 구성했습니다.
- **FreeRouting**: DSN 크래시 버그가 있는 네이티브 CLI 대신 안정적인 `tools\freerouting-2.5.0.jar` 사용.
- **포터블 Java**: Adoptium Temurin OpenJDK JRE 25 (`25.0.5.1`)를 `tools\jre25\bin\java.exe`에 배치하고 배치 실행 옵션 검증 완료.

### 5단계: 백그라운드 자동배선 · 후처리 · DRC 파이프라인 구축
KiCad GUI를 건드리지 않고 파일 기반으로 자동배선과 검증을 수행하는 스크립트(`scripts\`) 및 에이전트 규칙을 구축했습니다.

- **`AGENTS.md`**: AI 에이전트 무간섭·비파괴 원칙, FreeRouting 필수 옵션(`--gui.enabled=false --router.automatic_neckdown=false`), 후처리 및 규칙 동기화 정의
- **`kicad_common.py`**: 공통 경로 정규화, FreeRouting 배치 최적화 옵션, KiCad 열림 잠금파일(`~*.lck`) 감지, `kicad-cli pcb drc` 실행 및 JSON 결과 요약
- **`dsn_export.py`**: 풋프린트 유무 및 `Edge.Cuts` 보드 외곽선 사전 검증 후 Specctra `.dsn` 내보내기
- **`ses_import.py`**:
  - 원본 덮어쓰기 방지 (`*_routed.kicad_pcb`로 별도 저장)
  - **KiCad 10 바인딩 버그 우회**: `track.GetEffectiveNetClass()`가 미매핑 객체를 반환하는 문제를 `m_NetSettings.GetEffectiveNetClass(net_name)`으로 대체해 넷클래스 규정폭을 정확히 읽고 넥다운된 배선을 자동 보정(widen)
  - **구리 영역(Zone) 자동 리필**: 새 배선과 기존 GND pour 간 클리어런스 위반 방지를 위해 `ZONE_FILLER` 리필 수행
  - **설계 규칙 자동 승계**: 원본 보드의 `.kicad_pro`(넷클래스·라이브러리)와 `.kicad_dru`(고전압 이격 등 커스텀 DRC 규칙)를 `*_routed` 사본에도 자동 동기화해 헤드리스 DRC와 KiCad GUI 검증 기준을 일치시킴
- **`autoroute.py`**: `DSN 내보내기 → FreeRouting(워치독 타임아웃, JVM -Duser.language=en 로케일 고정, 내장 서버·텔레메트리 비활성화, 미배선 넷 원인 출력) → SES 적용/선폭 보정/Zone 리필/규칙 동기화 → DRC` 원샷 파이프라인
- **실제 보드 검증 결과**: KiCad 데모 보드에서 배선 59개 삭제 후 자동배선 + 인위적으로 0.01mm로 축소한 33개 배선의 규정폭(0.8mm) 복원 테스트 모두 **DRC 위반 0건, 미연결 0건(PASS)** 확인.

### 6단계: Windows 보안 "허용되지 않은 변경이 차단됨" 해결
- **원인**: Windows 보안 이벤트 로그(ID 1123) 분석 결과, 알PDF(ESTsoft)가 사용자 환경변수 `TMPDIR`을 랜섬웨어 보호 폴더 내부(`C:\Users\Public\Documents\ESTsoft\CreatorTemp`)로 설정해 `python.exe`와 `kicad-cli.exe`의 임시 파일 생성이 차단됨.
- **해결**: 제어된 폴더 액세스 기능을 끄지 않고, 통합 런처·Python 스크립트·MCP 실행 환경에서 `TMPDIR`을 표준 임시 폴더(`%LOCALAPPDATA%\Temp`)로 자동 우회하도록 패치해 차단 경고 0건 확인.

### 7단계: VS Code 및 Claude Desktop MCP 연동
- **VS Code (`.vscode/mcp.json`)**:
  - `kicad`(`kicad-mcp-pro` 294개 전체 도구, `--profile full --mode write`) 및 `kicad-autoroute` 연결 완료.
  - `mcp.json`에서 바로 `Start` 클릭 시 발생하는 `Send a message first` 오류는 Copilot 채팅 세션에 첫 메시지를 먼저 보낸 뒤 서버를 시작해 해결.
- **Claude Desktop**:
  - Microsoft Store 버전의 경우 `%APPDATA%\Claude`가 아닌 `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`을 읽는 경로 특성을 확인해 두 경로 모두에 MCP 서버를 자동 등록.
  - `kicad_get_server_info`, `kicad_get_project_info`, `pcb_get_board_summary`, `pcb_get_layers` 및 `autoroute_board` 도구 정상 응답 검증 완료.

### 8단계: 단일 통합 런처 및 `kicad-autoroute` MCP 서버 구축

실행 자동화, 자동배선 MCP 연동, 설계 가이드 문서를 하나로 통합해 구성했습니다.

- **`start_claude_kicad.bat` (단일 통합 런처)**
  - Claude Desktop 실행, 자동배선, 웹 대시보드, 환경 점검 기능을 하나의 배치 파일로 통합 제공합니다.
  - 실행 시 포터블 JRE 25 경로(`KICAD_MCP_JAVA_EXECUTABLE`)와 워크스페이스 루트 설정을 자동으로 구성합니다(외부 폴더의 프로젝트를 드래그 앤 드롭해도 `workspace_root`가 자동 확장되어 호환됨).
- **`scripts/autoroute_mcp.py` (`kicad-autoroute` 로컬 MCP 서버)**
  - KiCad 내장 Python 표준 라이브러리만으로 동작하며, Claude Desktop 및 `.vscode/mcp.json`에 자동 등록됩니다.
  - **제공 도구**
    - `get_kicad_agent_rules`: `AGENTS.md` 설계 규칙 및 워크스페이스 내 보드 목록 조회
    - `autoroute_board`: `autoroute.py` 파이프라인(`--gui.enabled=false --router.automatic_neckdown=false` → 트레이스 폭 보정(widen) → Zone 리필 → 규칙 동기화 → `*_routed.kicad_pcb` 비파괴 저장 → DRC)을 채팅창에서 직접 실행
    - `run_board_drc`: 보드 단독 헤드리스 DRC 실행
    - `check_kicad_environment`: 5대 핵심 구성 요소 상태 점검
  - **제공 리소스 / 프롬프트**: `kicad://workspace/AGENTS.md`, `kicad://workspace/design-guide`, `kicad_pcb_design_rules`
- **설계 가이드 문서**
  - 통합 런처 및 MCP 도구 워크플로에 맞춘 [AGENTS.md](./AGENTS.md) 및 [AI_PCB_Design_Guide_Prompt.md](./AI_PCB_Design_Guide_Prompt.md)를 함께 구성했습니다.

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

## AI PCB 초안 설계 실행 방법

1. 설계하고자 하는 MCU/부품의 **Datasheet (PDF/핀맵)** 파일을 준비해 채팅창에 첨부합니다.
2. [AI_PCB_Design_Guide_Prompt.md](./AI_PCB_Design_Guide_Prompt.md)의 마스터 프롬프트를 복사해 `[대괄호]` 사양만 본인 보드에 맞게 수정한 뒤, Claude Desktop 또는 VS Code / Antigravity 채팅창에 붙여넣어 단계별로 실행합니다.

---

## 저장소 포함 · 제외 정책 및 `tools/` 수동 복구 안내

- **기본 포함 (`tools/`)**: 클론 직후 별도 다운로드 없이 바로 사용할 수 있도록 포터블 JRE 25 (`tools/jre25/`)와 FreeRouting 2.5.0 (`tools/freerouting-2.5.0.jar`)이 저장소에 기본 포함되어 있습니다.
- **저장소 제외 항목**: 개인 경로 보호 및 임시 파일 정리를 위해 아래 항목은 [.gitignore](./.gitignore)로 제외되어 있습니다.

| 제외 항목 | 제외 이유 |
| :--- | :--- |
| `.vscode/` (`mcp.json`) | 로컬 PC 계정명 및 절대 경로 포함 (`start_claude_kicad.bat` 실행 시 현재 PC 경로로 자동 생성) |
| `Work/`, `datasheets/` | 개인 설계 작업 프로젝트 및 데이터시트 폴더 (자동화 엔진과 분리된 독립 공간) |
| `.history/`, `~*.lck`, `*-backups/`, `*.bak` | KiCad 로컬 저장 히스토리(내부 중첩 `.git`) 및 잠금·백업 파일 |
| `*_autoroute/`, `*.dsn`, `*.ses`, `.kicad-mcp-backups/` | 언제든 재생성 가능한 자동배선 중간 파일 및 MCP 편집 스냅샷 |

<details>
<summary><b>참고: <code>tools/</code> 폴더 관련 오류 발생 시 또는 버전 수동 교체 방법</b></summary>

1. **FreeRouting 2.5.0 JAR 다운로드**
   - [FreeRouting Releases](https://github.com/freerouting/freerouting/releases)에서 `freerouting-2.5.0.jar`를 받아 `tools\freerouting-2.5.0.jar`에 배치합니다.
2. **포터블 JRE 25 다운로드**
   - [Adoptium Temurin OpenJDK](https://adoptium.net/)에서 Windows x64용 JRE 25 (`.zip`)를 받아 `tools\jre25\` 경로에 압축 해제합니다. (`tools\jre25\bin\java.exe`가 존재하도록 구성)
3. **MCP 설정 재생성**
   - `start_claude_kicad.bat --sync-only` 또는 런처를 실행하면 현재 PC 경로에 맞춰 `.vscode/mcp.json`과 Claude Desktop 설정이 자동 생성됩니다.

</details>

---

## 추가 보완 스크립트 (`Save Prompt/`)

실행 중 KiCad GUI IPC 연결을 재활성화하거나 VS Code의 MCP 권한 모드(`readonly` / `write` / `manufacturing` / `experimental`)를 임시 전환할 때 사용할 수 있는 보조 스크립트입니다.

- [KiCad GUI 활성화 및 IPC 서버 연결 (`fix_kicad_ipc.py`)](./Save%20Prompt/fix_kicad_ipc.py)
- [VS Code MCP 실행 모드 변경 (`set_mcp_mode.py`)](./Save%20Prompt/set_mcp_mode.py) *(참고: `start_claude_kicad.bat`을 다시 실행하면 기본값인 `write` 모드로 재동기화됩니다.)*

---

## 참고 자료 (출처)

- [Wellcoms KiCad AI 자동화 가이드](https://www.wellcoms.co.kr/info/145/#doc-sec-1)
