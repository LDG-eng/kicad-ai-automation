# KiCad AI 자동 PCB 설계 환경

자연어로 회로 설계를 요청하면 AI가 **회로도 → ERC → PCB 배치 → 자동배선 → DRC → 설계 가이드 리포트**까지 수행하는 로컬 자동화 환경입니다.
`kicad-mcp-pro`와 `kicad-autoroute`(자체 MCP)를 로컬로 직접 구동하므로 별도의 API 비용이 들지 않습니다.

| 목차 | |
| :--- | :--- |
| [1. 한눈에 보기](#1-한눈에-보기) | 구성 요소와 동작 원칙 |
| [2. 빠른 시작](#2-빠른-시작) | 클론 후 3단계로 실행 |
| [3. 사용법](#3-사용법) | 런처 · MCP 도구 · AI 설계 흐름 |
| [4. 저장소 구성](#4-저장소-구성) | 폴더 구조와 제외 항목 |
| [5. 트러블슈팅](#5-트러블슈팅) | 자주 겪은 문제와 해결 |
| [6. 구축 이력](#6-구축-이력-상세) | 단계별 상세 기록 (접이식) |

---

## 1. 한눈에 보기

```text
  Claude Desktop / VS Code
          │  MCP
          ├── kicad            (kicad-mcp-pro: 회로도·PCB 설계 도구 294개)
          └── kicad-autoroute  (자체 MCP: 규칙 조회 · 자동배선 · DRC · 환경 점검)
                    │
                    ▼
   DSN 내보내기 → FreeRouting 2.5.0 → SES 적용 → 선폭 보정 → Zone 리필 → DRC
```

### 핵심 원칙: 무간섭 · 비파괴

- **백그라운드 실행**: 파일 기반, `kicad-cli`, KiCad 내장 Python(`pcbnew`)만 사용하며 화면 포커스를 가져가지 않습니다.
- **원본 보호**: 자동배선 결과는 항상 `*_routed.kicad_pcb`로 별도 저장하고 원본 보드는 수정하지 않습니다.
- **결과 확인**: `output/` 시각 검증 렌더, `*.drc.json`, 웹 대시보드(`http://127.0.0.1:3334/`)로 확인합니다.

| 구분 | 동작 방식 | 비고 |
| :--- | :--- | :--- |
| 쓰기 | MCP 도구가 `.kicad_sch` / `.kicad_pcb`를 직접 수정 | 열린 KiCad 창은 `파일 → 되돌리기`로 반영 |
| 읽기 | 파일 파싱 + KiCad IPC API 서버 | `kicad_common.json`에서 IPC 활성화 필요 |
| 검증 | 시각 렌더, DRC 리포트, 웹 대시보드 | `start_claude_kicad.bat --dashboard` |

---

## 2. 빠른 시작

`tools/`에 **포터블 JRE 25**와 **FreeRouting 2.5.0**이 포함되어 있어 Java나 FreeRouting을 따로 설치할 필요가 없습니다.

### 준비물

| 항목 | 설치 방법 |
| :--- | :--- |
| **KiCad 10** (검증 버전 `10.0.9`) | [공식 다운로드](https://www.kicad.org/download/) → 기본 경로 `C:\Program Files\KiCad\10.0\` |
| **uv** (`uvx`) | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |

### 실행

```powershell
git clone https://github.com/LDG-eng/kicad-ai-automation.git
cd kicad-ai-automation
.\start_claude_kicad.bat --check    # 환경 점검 (선택)
.\start_claude_kicad.bat            # 더블클릭과 동일
```

런처를 실행하면 현재 PC 경로에 맞춰 **Claude Desktop**과 **VS Code(`.vscode/mcp.json`)** 의 MCP 설정이 자동 생성됩니다.

> [!IMPORTANT]
> VS Code에서는 MCP 설정이 처음 생성·수정된 뒤 `Ctrl+Shift+P` → `Developer: Reload Window`를 한 번 실행해야 도구가 인식됩니다.

> [!TIP]
> 빈 폴더에서 처음부터 구축하려면 [초기 세팅 프롬프트](./Save%20Prompt/Prompt%20Execution%20in%20VS%20Code)를 AI 에이전트에 입력하세요.

---

## 3. 사용법

### 3-1. 통합 런처 `start_claude_kicad.bat`

| 실행 방법 | 동작 |
| :--- | :--- |
| 더블클릭 | 메뉴 표시 (`1` Claude · `2` 자동배선 · `3` 대시보드 · `4` 환경 점검), 3초 후 `1` 자동 실행 |
| `.kicad_pcb` 드래그 앤 드롭 | 즉시 자동배선 → `*_routed.kicad_pcb` + `*.drc.json` |
| 프로젝트 폴더 / `.kicad_pro` 드롭 | 해당 프로젝트로 Claude Desktop 실행 |
| `--autoroute <보드> [옵션]` | CLI 자동배선 (`--min-width 0.25 --passes 80` 등) |
| `--dashboard` | 웹 대시보드 `http://127.0.0.1:3334` 실행 |
| `--check` | 5대 구성 요소 환경 점검 |
| `--sync-only` | Claude 재시작 없이 MCP 설정만 갱신 |

### 3-2. `kicad-autoroute` MCP 도구

| 도구 | 설명 |
| :--- | :--- |
| `get_kicad_agent_rules` | `AGENTS.md` 규칙과 워크스페이스 내 보드 목록 조회 |
| `autoroute_board` | 자동배선 전체 파이프라인을 채팅창에서 실행 |
| `run_board_drc` | 보드 단독 헤드리스 DRC |
| `check_kicad_environment` | 5대 구성 요소 상태 점검 |

리소스 `kicad://workspace/AGENTS.md`, `kicad://workspace/design-guide`와 프롬프트 `kicad_pcb_design_rules`도 제공합니다.

### 3-3. AI로 PCB 초안 설계하기

1. MCU/부품의 **데이터시트(PDF/핀맵)** 를 채팅창에 첨부합니다.
2. [AI_PCB_Design_Guide_Prompt.md](./AI_PCB_Design_Guide_Prompt.md)의 마스터 프롬프트에서 `[대괄호]` 부분만 본인 사양으로 바꿔 붙여넣습니다.
3. AI가 단계별로 확인을 받으며 진행합니다. 핀 할당 → 회로도·ERC → 배치 → 자동배선·DRC → 설계 가이드 리포트 순서입니다.

---

## 4. 저장소 구성

```text
.
├── start_claude_kicad.bat          # 통합 런처
├── AGENTS.md                       # AI 에이전트 규칙
├── AI_PCB_Design_Guide_Prompt.md   # 설계 가이드 · 마스터 프롬프트
├── scripts/
│   ├── autoroute.py                # 자동배선 원샷 파이프라인
│   ├── autoroute_mcp.py            # kicad-autoroute MCP 서버 · 설정 동기화
│   ├── dsn_export.py               # Specctra DSN 내보내기
│   ├── ses_import.py               # SES 적용 · 선폭 보정 · Zone 리필 · 규칙 승계
│   └── kicad_common.py             # 공통 경로 · 옵션 · DRC 유틸
├── tools/                          # 포터블 JRE 25 + FreeRouting 2.5.0
└── Save Prompt/                    # 초기 세팅 프롬프트 · 보조 스크립트
```

### Git 제외 항목 ([.gitignore](./.gitignore))

| 제외 항목 | 이유 |
| :--- | :--- |
| `.vscode/` | 로컬 계정명·절대 경로 포함 (런처가 자동 생성) |
| `Work/`, `datasheets/` | 개인 설계 프로젝트와 데이터시트 |
| `.history/`, `~*.lck`, `*-backups/`, `*.bak` | KiCad 로컬 히스토리, 잠금·백업 파일 |
| `*_autoroute/`, `*.dsn`, `*.ses`, `.kicad-mcp-backups/` | 재생성 가능한 중간 파일 |

### 보조 스크립트 (`Save Prompt/`)

- [`fix_kicad_ipc.py`](./Save%20Prompt/fix_kicad_ipc.py): KiCad IPC 서버 활성화 및 GUI 실행
- [`set_mcp_mode.py`](./Save%20Prompt/set_mcp_mode.py): MCP 권한 모드 전환 (`readonly` / `write` / `manufacturing` / `experimental`). 런처를 다시 실행하면 `write`로 재동기화됩니다.

<details>
<summary><b><code>tools/</code> 오류 시 또는 버전을 직접 교체하는 방법</b></summary>

1. [FreeRouting Releases](https://github.com/freerouting/freerouting/releases)에서 `freerouting-2.5.0.jar`를 받아 `tools\freerouting-2.5.0.jar`에 배치합니다.
2. [Adoptium Temurin](https://adoptium.net/)에서 Windows x64 JRE 25 `.zip`을 받아 `tools\jre25\`에 풀어 `tools\jre25\bin\java.exe`가 존재하게 합니다.
3. `start_claude_kicad.bat --sync-only`로 MCP 설정을 다시 생성합니다.

</details>

---

## 5. 트러블슈팅

| 증상 | 원인 | 해결 |
| :--- | :--- | :--- |
| `uvx kicad-mcp-pro` 빌드 오류 (`pynng`) | `uvx`가 Python 3.15를 선택 | 항상 `uvx --python 3.13 kicad-mcp-pro` 사용 (런처에 반영됨) |
| "허용되지 않은 변경이 차단됨" | `TMPDIR`이 제어된 폴더(`Documents` 하위)로 설정됨 (예: ESTsoft 알PDF) | 보안 기능은 유지하고 `TMPDIR`을 `%LOCALAPPDATA%\Temp`로 우회 (런처·스크립트에 반영됨) |
| `kicad-cli`가 `Documents\KiCad` 생성 실패 | 샌드박스 또는 제어된 폴더 액세스 차단 | 일반 PowerShell에서 실행하거나 해당 폴더를 직접 생성 |
| Claude Desktop(Store판)이 MCP를 인식 못함 | 설정 경로가 `%APPDATA%\Claude`가 아님 | `%LOCALAPPDATA%\Claude-Data\claude_*\claude_desktop_config.json`도 함께 등록 (런처가 처리) |
| VS Code `mcp.json`에서 `Send a message first` | 채팅 세션 없이 서버 시작 | Copilot 채팅에 첫 메시지를 보낸 뒤 서버 시작 |
| FreeRouting 실행 시 `en/` 폴더 생성 | `-l en` 옵션 부작용 | JVM `-Duser.language=en` 사용 (반영됨) |
| `track.GetEffectiveNetClass()`가 `SwigPyObject` 반환 | KiCad 10 Python 바인딩 버그 | `board.GetDesignSettings().m_NetSettings.GetEffectiveNetClass(net_name)` 사용 (반영됨) |

---

## 6. 구축 이력 (상세)

<details>
<summary><b>1~4단계: 환경 확인 · uvx · IPC · FreeRouting/JRE</b></summary>

**1단계. 환경 확인**

| 항목 | 경로 / 버전 |
| :--- | :--- |
| OS | Windows 10/11 |
| KiCad CLI | `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe` (`10.0.9`) |
| KiCad 내장 Python | `C:\Program Files\KiCad\10.0\bin\python.exe` (`3.11.18`, `import pcbnew` 정상) |
| 시스템 Python | `3.12.10` (변경하지 않음) |
| KiCad 설정 폴더 | `%APPDATA%\kicad\10.0` |

**2단계. `uvx` / `kicad-mcp-pro`**
- `uv 0.14.0`, `kicad-mcp-pro v4.37.1`을 `--python 3.13`으로 고정해 설치하고 `health`에서 `kicad-cli` 탐지(`Status: ok`)를 확인했습니다.

**3단계. IPC API · 라이브러리 테이블**
- `%APPDATA%\kicad\10.0\kicad_common.json`의 `"api": { "enable_server": true }` 활성화를 확인했고, `sym-lib-table`·`fp-lib-table`은 기본 템플릿을 그대로 유지했습니다.

**4단계. FreeRouting 2.5.0 + 포터블 JRE 25**
- DSN 크래시 버그가 있는 네이티브 CLI 대신 `tools\freerouting-2.5.0.jar`를 사용합니다.
- Adoptium Temurin JRE 25(`25.0.5.1`)를 `tools\jre25\`에 두어 시스템 Java와 충돌하지 않게 했습니다.

</details>

<details>
<summary><b>5단계: 자동배선 · 후처리 · DRC 파이프라인</b></summary>

- **`kicad_common.py`**: 경로 정규화, FreeRouting 배치 옵션, 잠금파일(`~*.lck`) 감지, `kicad-cli pcb drc` 실행·요약
- **`dsn_export.py`**: 풋프린트와 `Edge.Cuts` 외곽선을 사전 검증한 뒤 DSN 내보내기
- **`ses_import.py`**
  - 원본을 덮어쓰지 않고 `*_routed.kicad_pcb`로 저장
  - `m_NetSettings.GetEffectiveNetClass(net_name)`으로 넷클래스 규정폭을 읽어 넥다운된 트레이스를 widen
  - `ZONE_FILLER`로 구리 영역 리필
  - 원본의 `.kicad_pro`(넷클래스)와 `.kicad_dru`(커스텀 DRC 규칙)를 `*_routed` 사본에 동기화해 헤드리스 DRC와 GUI 기준을 일치
- **`autoroute.py`**: DSN → FreeRouting(워치독 타임아웃, `-Duser.language=en`, 내장 서버·텔레메트리 비활성화, 미배선 넷 원인 출력) → SES 적용·보정 → DRC
- **검증 결과**: KiCad 데모 보드에서 배선 59개를 삭제 후 재배선하고, 0.01mm로 줄인 33개 배선을 규정폭(0.8mm)으로 복원하는 테스트에서 **DRC 위반 0건, 미연결 0건**을 확인했습니다.

</details>

<details>
<summary><b>6단계: Windows 보안 차단 해결</b></summary>

- **원인**: Windows 보안 이벤트(ID 1123) 분석 결과, 알PDF(ESTsoft)가 `TMPDIR`을 보호 폴더(`C:\Users\Public\Documents\ESTsoft\CreatorTemp`)로 설정해 `python.exe`와 `kicad-cli.exe`의 임시 파일 생성이 차단되었습니다.
- **해결**: 제어된 폴더 액세스를 끄지 않고, 런처·스크립트·MCP 환경에서 `TMPDIR`을 `%LOCALAPPDATA%\Temp`로 덮어쓰도록 해 차단 경고 0건을 확인했습니다.

</details>

<details>
<summary><b>7단계: VS Code · Claude Desktop MCP 연동</b></summary>

- **VS Code**: `kicad`(`--profile full --mode write`)와 `kicad-autoroute`를 `.vscode/mcp.json`에 등록했습니다.
- **Claude Desktop**: Store판과 일반판 경로 모두에 서버를 등록했고, `kicad_get_server_info`, `kicad_get_project_info`, `pcb_get_board_summary`, `pcb_get_layers`, `autoroute_board`의 정상 응답을 확인했습니다.

</details>

<details>
<summary><b>8단계: 통합 런처 · <code>kicad-autoroute</code> MCP 서버</b></summary>

- 기존의 여러 `.bat`(자동배선, 대시보드, 환경 점검, Claude 실행)을 `start_claude_kicad.bat` 하나로 통합했습니다.
- 런처는 포터블 JRE 경로(`KICAD_MCP_JAVA_EXECUTABLE`)와 워크스페이스 루트를 자동 설정하며, 워크스페이스 밖 프로젝트를 드롭해도 `workspace_root`를 확장해 호환됩니다.
- `scripts/autoroute_mcp.py`는 KiCad 내장 Python의 표준 라이브러리만으로 동작하는 MCP 서버이며, `--sync-config`로 Claude Desktop과 `.vscode/mcp.json`에 자동 등록됩니다.

</details>

---

## 참고 자료 (출처)

- [Wellcoms KiCad AI 자동화 가이드](https://www.wellcoms.co.kr/info/145/#doc-sec-1)
