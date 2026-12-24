# AGENTS.md: KiCad AI 자동 PCB 설계 규칙

## 환경 (실제 경로)
| 항목 | 경로 |
|---|---|
| 워크스페이스 | `C:\Users\4g030\Downloads\KICAD_TEST` |
| kicad-cli | `C:\Program Files\KiCad\10.0\bin\kicad-cli.exe` (10.0.9) |
| KiCad 내장 Python (pcbnew) | `C:\Program Files\KiCad\10.0\bin\python.exe` (3.11) |
| uvx | `C:\Users\4g030\.local\bin\uvx.exe` (`kicad-mcp-pro`는 `--python 3.13` 필수) |
| 포터블 JRE 25 | `tools\jre25\bin\java.exe` |
| FreeRouting | `tools\freerouting-2.5.0.jar` (네이티브 CLI 빌드 사용 금지: DSN 로드 크래시) |

## 규칙
1. **무간섭 원칙**: KiCad GUI를 띄우거나 조작하지 않는다. 모든 작업은 파일 기반으로,
   `kicad-cli`와 KiCad 내장 Python(`pcbnew`)을 사용해 백그라운드에서 수행한다.
   사용자가 KiCad에서 열어 둔 원본 보드 파일은 절대 덮어쓰지 않고 별도 출력 파일(`*_routed.kicad_pcb`)로 저장한다.
2. **FreeRouting 2.5.0 실행 시** 반드시 다음 옵션을 사용한다:
   `--gui.enabled=false --router.automatic_neckdown=false`
   (배치 실행 시 로케일 독립 파싱을 위해 JVM `-Duser.language=en`을 함께 지정하고, 불필요한 내장 서버·텔레메트리는 비활성화한다.)
3. **SES 임포트 후 후처리**: 넥다운 버그를 완화하기 위해 규정폭(`max(넷클래스 트랙 폭, 보드 최소 트랙 폭, --min-width)`)
   미만인 트레이스를 규정폭으로 widen하고, 구리 영역(zone)을 refill하며, 원본 보드의 `.kicad_pro`(넷클래스)·`.kicad_dru`(커스텀 DRC 규칙)를 `*_routed` 사본에도 동기화한 다음 `kicad-cli pcb drc`로 검증한다.
   (KiCad 10 Python 바인딩에서 `track.GetEffectiveNetClass()`가 미래핑 `SwigPyObject`를 반환하므로
   반드시 `board.GetDesignSettings().m_NetSettings.GetEffectiveNetClass(net_name)`을 사용한다.)
4. **Windows 보안(제어된 폴더 액세스) 충돌 방지**: 서드파티 프로그램이 `TMPDIR`을 `Documents` 하위로 지정한 경우
   `TMPDIR`을 `%LOCALAPPDATA%\Temp`로 덮어써서 실행한다 (`kicad_common.py`, `.bat`, `.vscode\mcp.json`에 기본 반영됨).

## 주요 파일 구성
- `start_claude_kicad.bat`: 단일 통합 런처 (더블클릭 시 3초 후 Claude Desktop 자동 실행 메뉴 / `.kicad_pcb` 드래그 앤 드롭 시 자동배선 / 프로젝트 폴더 드래그 앤 드롭 시 해당 프로젝트로 Claude 실행 / `--autoroute`, `--dashboard`, `--check`, `--sync-only` 지원)
- `AI_PCB_Design_Guide_Prompt.md`: MCU 데이터시트 기반 5단계 AI 대화형 PCB 초안 설계 가이드 및 마스터 프롬프트
- `.vscode\mcp.json`: VS Code / Antigravity / Cursor용 MCP 설정 (`kicad` + `kicad-autoroute`, 런처 실행 시 자동 동기화)
- `scripts\autoroute_mcp.py`: `AGENTS.md` 규칙 리소스·프롬프트 제공 및 헤드리스 자동배선(`autoroute_board`), DRC(`run_board_drc`), 환경 점검(`check_kicad_environment`)을 노출하는 로컬 MCP 서버 (`kicad-autoroute`)
- `scripts\autoroute.py`: DSN 내보내기 → FreeRouting 2.5.0 → SES 임포트/widen/zone refill/규칙 동기화 → DRC 원샷 파이프라인
- `scripts\dsn_export.py`: Specctra DSN 내보내기 (풋프린트·보드 외곽선 사전 검증 포함)
- `scripts\ses_import.py`: SES 적용 + 넷클래스 기반 트레이스 폭 widen + 구리 영역 refill + `.kicad_pro`/`.kicad_dru` 동기화 + DRC 검증
- `scripts\kicad_common.py`: 공통 경로, FreeRouting 배치 옵션, 보드 잠금(`~*.lck`) 감지, DRC 실행 및 예외 처리 유틸리티
- `tools\`: 포터블 JRE 25 (`jre25\`) 및 FreeRouting 2.5.0 (`freerouting-2.5.0.jar`)
- 개별 설계 프로젝트 폴더(`Work\` 등): 자동화 엔진과 완전히 분리된 독립 KiCad 프로젝트 데이터로, 폴더명이나 경로를 자유롭게 변경·이동할 수 있다.

## 자동배선 파이프라인 (CLI)
```powershell
$py  = "C:\Program Files\KiCad\10.0\bin\python.exe"
# 원샷 실행 (권장)
& $py scripts\autoroute.py board.kicad_pcb --min-width 0.25 --passes 50

# 단계별 수동 실행
$jre = ".\tools\jre25\bin\java.exe"
& $py scripts\dsn_export.py board.kicad_pcb board.dsn
& $jre -jar tools\freerouting-2.5.0.jar -de board.dsn -do board.ses --gui.enabled=false --router.automatic_neckdown=false
& $py scripts\ses_import.py board.kicad_pcb board.ses --out board_routed.kicad_pcb --min-width 0.25
```
DRC 리포트는 `<출력보드명>.drc.json`에 저장된다.
