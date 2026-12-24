"""MCP stdio bridge + unified CLI helper for KiCad AGENTS.md rules & headless FreeRouting.

Runs on KiCad's bundled Python 3.11 (stdlib only, zero extra packages required):
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" -u scripts\\autoroute_mcp.py           # MCP stdio server
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts\\autoroute_mcp.py --check-env  # Environment check
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts\\autoroute_mcp.py --sync-config --project <dir>
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from kicad_common import (
    FREEROUTING_JAR,
    FREEROUTING_REQUIRED_OPTS,
    JAVA,
    KICAD_BIN,
    KICAD_CLI,
    ROOT,
    is_open_in_kicad,
    norm_path,
    run_drc,
)

SERVER_NAME = "kicad-autoroute"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")

KICAD_PYTHON = KICAD_BIN / "python.exe"
UVX_EXE = Path(os.environ.get("UVX_PATH", str(Path.home() / ".local" / "bin" / "uvx.exe")))
SAFE_TMPDIR = str(Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Temp")

AGENTS_MD_PATH = ROOT / "AGENTS.md"
GUIDE_MD_CANDIDATES = (
    ROOT / "AI_PCB_Design_Guide_Prompt.md",
    ROOT / "AI_PCB_설계가이드_프롬프트.md",
)


def _guide_md_path() -> Path | None:
    for p in GUIDE_MD_CANDIDATES:
        if p.is_file():
            return p
    return None

FALLBACK_RULES = f"""# KiCad AI 자동 PCB 설계 핵심 규칙 (내장 폴백)
1. 무간섭·비파괴 원칙: KiCad GUI를 띄우지 않고 백그라운드(kicad-cli / pcbnew)로 작업하며,
   원본 보드(*.kicad_pcb)는 절대 덮어쓰지 않고 반드시 `*_routed.kicad_pcb`로 저장한다.
2. FreeRouting 2.5.0 필수 옵션: `{" ".join(FREEROUTING_REQUIRED_OPTS)}` (네이티브 CLI 빌드 사용 금지).
3. SES 임포트 후처리: 넷클래스/보드 최소폭/--min-width 기준으로 넥다운 트레이스를 widen하고,
   구리 영역(Zone)을 refill한 뒤 `kicad-cli pcb drc`로 검증한다.
4. Windows 제어된 폴더 액세스 충돌 방지: `TMPDIR`은 항상 `{SAFE_TMPDIR}`를 사용한다.
"""

SERVER_INSTRUCTIONS = (
    "KiCad AI 자동배선 및 워크스페이스 규칙(AGENTS.md) 전용 MCP 서버입니다.\n"
    "1. 원본 .kicad_pcb 파일은 절대 덮어쓰지 마세요. 자동배선 결과는 항상 <name>_routed.kicad_pcb로 생성됩니다.\n"
    "2. FreeRouting 자동배선이 필요할 때는 기본 route_autoroute_freerouting 대신 반드시 이 서버의 "
    "`autoroute_board` 도구를 사용하세요. (FreeRouting 2.5.0 필수 옵션 `--gui.enabled=false "
    "--router.automatic_neckdown=false`, KiCad 10 넷클래스 트레이스 폭 widen, 구리 Zone refill, "
    "kicad-cli DRC 검증까지 한 번에 안전하게 수행합니다.)\n"
    "3. 설계 시작 전 세부 규칙이 필요하면 `get_kicad_agent_rules` 도구 또는 `kicad://workspace/AGENTS.md` 리소스를 읽으세요."
)


def _active_project_dir() -> Path:
    raw = os.environ.get("KICAD_MCP_PROJECT_DIR") or str(ROOT)
    p = Path(raw)
    return p.resolve() if p.exists() else ROOT


def _read_agents_md() -> str:
    if AGENTS_MD_PATH.is_file():
        return AGENTS_MD_PATH.read_text(encoding="utf-8", errors="replace")
    return FALLBACK_RULES


def _find_boards(*bases: Path) -> list[str]:
    seen: set[Path] = set()
    boards: list[str] = []
    for base in bases:
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.kicad_pcb")):
            rp = p.resolve()
            if rp in seen:
                continue
            if any(part.startswith(".") or part.endswith("_autoroute") for part in rp.parts):
                continue
            seen.add(rp)
            try:
                boards.append(str(rp.relative_to(ROOT)))
            except ValueError:
                boards.append(norm_path(rp))
    return boards[:50]


def _resolve_board_path(raw_path: str) -> Path:
    candidate = Path(raw_path.strip().strip('"'))
    if candidate.is_absolute():
        return candidate.resolve()
    proj = _active_project_dir()
    for base in (proj, ROOT):
        p = (base / candidate).resolve()
        if p.is_file():
            return p
    return (proj / candidate).resolve()


# ---------------------------------------------------------------------------
# Environment check & config sync (replaces check_env.bat & inline bat Python)
# ---------------------------------------------------------------------------


def collect_env_status(run_mcp_health: bool = True) -> tuple[bool, list[dict[str, Any]]]:
    env = os.environ.copy()
    env["TMPDIR"] = SAFE_TMPDIR
    env["KICAD_MCP_KICAD_CLI"] = str(KICAD_CLI)
    checks: list[dict[str, Any]] = []

    # 1. kicad-cli
    if KICAD_CLI.is_file():
        p = subprocess.run([str(KICAD_CLI), "--version"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        detail = (p.stdout or p.stderr).strip() or str(KICAD_CLI)
        if p.returncode != 0 and "Documents\\KiCad" in detail:
            detail = (
                f"Binary exists ({KICAD_CLI}), but kicad-cli could not create '%USERPROFILE%\\Documents\\KiCad' "
                "(blocked by agent sandbox or Windows Controlled Folder Access)."
            )
        checks.append({"step": "[1/5] kicad-cli", "ok": p.returncode == 0, "detail": detail})
    else:
        checks.append({"step": "[1/5] kicad-cli", "ok": False, "detail": f"MISSING: {KICAD_CLI}"})

    # 2. KiCad Python + pcbnew
    py = KICAD_PYTHON if KICAD_PYTHON.is_file() else Path(sys.executable)
    if py.is_file():
        p = subprocess.run(
            [str(py), "-c", "import sys,pcbnew; print(f'python {sys.version.split()[0]} / pcbnew {pcbnew.Version()}')"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
        )
        checks.append({"step": "[2/5] KiCad Python + pcbnew", "ok": p.returncode == 0,
                       "detail": (p.stdout or p.stderr).strip()})
    else:
        checks.append({"step": "[2/5] KiCad Python + pcbnew", "ok": False, "detail": f"MISSING: {py}"})

    # 3. uvx + kicad-mcp-pro
    if UVX_EXE.is_file():
        if run_mcp_health:
            p = subprocess.run([str(UVX_EXE), "--python", "3.13", "kicad-mcp-pro", "health"],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env, timeout=120)
            detail = (p.stdout or p.stderr).strip()
            checks.append({"step": "[3/5] uvx + kicad-mcp-pro", "ok": p.returncode == 0, "detail": detail})
        else:
            checks.append({"step": "[3/5] uvx + kicad-mcp-pro", "ok": True, "detail": f"OK: {UVX_EXE}"})
    else:
        checks.append({"step": "[3/5] uvx + kicad-mcp-pro", "ok": False, "detail": f"MISSING: {UVX_EXE}"})

    # 4. Portable Java 25
    if JAVA.is_file():
        p = subprocess.run([str(JAVA), "-version"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        first_line = ((p.stderr or "") + "\n" + (p.stdout or "")).strip().splitlines()[0]
        checks.append({"step": "[4/5] Portable Java 25", "ok": p.returncode == 0, "detail": first_line})
    else:
        checks.append({"step": "[4/5] Portable Java 25", "ok": False, "detail": f"MISSING: {JAVA}"})

    # 5. FreeRouting 2.5.0 JAR
    if FREEROUTING_JAR.is_file():
        size_mb = FREEROUTING_JAR.stat().st_size / (1024 * 1024)
        checks.append({"step": "[5/5] FreeRouting 2.5.0 JAR", "ok": True,
                       "detail": f"OK: {FREEROUTING_JAR} ({size_mb:.1f} MB)"})
    else:
        checks.append({"step": "[5/5] FreeRouting 2.5.0 JAR", "ok": False,
                       "detail": f"MISSING: {FREEROUTING_JAR}"})

    all_ok = all(item["ok"] for item in checks)
    return all_ok, checks


def cli_check_env() -> int:
    all_ok, checks = collect_env_status(run_mcp_health=True)
    for item in checks:
        print(item["step"])
        for line in item["detail"].splitlines():
            print(f"   {line}")
    print()
    if all_ok:
        print("==> All components found and healthy.")
        return 0
    print("==> Some components are missing or unhealthy. See above.")
    return 1


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def sync_mcp_configs(project_dir: Path, sync_vscode: bool = True) -> list[Path]:
    proj_resolved = project_dir.resolve()
    # kicad-mcp-pro requires project_dir to stay within workspace_root. If the user drops an
    # external project folder outside ROOT, widen kicad-mcp-pro's workspace_root to that folder.
    ws_for_kicad = norm_path(ROOT if proj_resolved.is_relative_to(ROOT) else proj_resolved)
    ws_home = norm_path(ROOT)
    proj = norm_path(proj_resolved)
    py_exe = norm_path(KICAD_PYTHON if KICAD_PYTHON.is_file() else Path(sys.executable))
    script_path = norm_path(ROOT / "scripts" / "autoroute_mcp.py")

    kicad_env = {
        "KICAD_MCP_KICAD_CLI": norm_path(KICAD_CLI),
        "KICAD_CLI_PATH": norm_path(KICAD_CLI),
        "KICAD_MCP_WORKSPACE_ROOT": ws_for_kicad,
        "KICAD_MCP_PROJECT_DIR": proj,
        "KICAD_MCP_FREEROUTING_JAR": norm_path(FREEROUTING_JAR),
        "KICAD_MCP_JAVA_EXECUTABLE": norm_path(JAVA),
        "TMPDIR": SAFE_TMPDIR,
    }
    kicad_args = [
        "--python", "3.13",
        "kicad-mcp-pro",
        "--transport", "stdio",
        "--profile", "full",
        "--mode", "write",
        "--project-dir", proj,
    ]
    autoroute_env = {
        "KICAD_MCP_WORKSPACE_ROOT": ws_home,
        "KICAD_MCP_PROJECT_DIR": proj,
        "KICAD_BIN": norm_path(KICAD_BIN),
        "KICAD_CLI_PATH": norm_path(KICAD_CLI),
        "FREEROUTING_JAVA": norm_path(JAVA),
        "FREEROUTING_JAR": norm_path(FREEROUTING_JAR),
        "TMPDIR": SAFE_TMPDIR,
    }

    claude_kicad_cfg = {"command": norm_path(UVX_EXE), "args": kicad_args, "env": kicad_env}
    claude_autoroute_cfg = {"command": py_exe, "args": ["-u", script_path], "env": autoroute_env}

    local_appdata = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    roaming_appdata = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))

    claude_targets: list[Path] = [roaming_appdata / "Claude" / "claude_desktop_config.json"]
    store_root = local_appdata / "Claude-Data"
    if store_root.is_dir():
        store_dirs = sorted(store_root.glob("claude_*"))
        for d in store_dirs:
            if d.is_dir():
                claude_targets.insert(0, d / "claude_desktop_config.json")
    else:
        store_default = store_root / "claude_pzs8sxrjxfjjc" / "claude_desktop_config.json"
        if store_default.parent.is_dir():
            claude_targets.insert(0, store_default)

    written: list[Path] = []
    for target in claude_targets:
        data: dict[str, Any] = {}
        if target.is_file():
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                backup = target.with_suffix(".json.bak")
                os.replace(target, backup)
                data = {}
        servers = data.setdefault("mcpServers", {})
        servers["kicad"] = claude_kicad_cfg
        servers[SERVER_NAME] = claude_autoroute_cfg
        _atomic_write_json(target, data)
        written.append(target)

    if sync_vscode:
        vscode_mcp = ROOT / ".vscode" / "mcp.json"
        vs_data: dict[str, Any] = {}
        if vscode_mcp.is_file():
            try:
                vs_data = json.loads(vscode_mcp.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                vs_data = {}
        vs_servers = vs_data.setdefault("servers", {})
        vs_servers["kicad"] = {"type": "stdio", **claude_kicad_cfg}
        vs_servers[SERVER_NAME] = {"type": "stdio", **claude_autoroute_cfg}
        _atomic_write_json(vscode_mcp, vs_data)
        written.append(vscode_mcp)

    return written


# ---------------------------------------------------------------------------
# MCP Tool / Resource / Prompt definitions and handlers
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_kicad_agent_rules",
        "description": (
            "이 워크스페이스의 KiCad PCB 자동 설계·자동배선 필수 규칙(AGENTS.md)과 "
            "현재 활성 프로젝트 경로 및 보드(.kicad_pcb) 목록을 반환합니다. "
            "PCB 설계나 자동배선을 수행하기 전에 호출하세요."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_design_guide": {
                    "type": "boolean",
                    "description": "True이면 AI_PCB_Design_Guide_Prompt.md의 5단계 설계 가이드도 함께 반환합니다.",
                    "default": False,
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "autoroute_board",
        "description": (
            "AGENTS.md 규칙에 따라 KiCad 보드(.kicad_pcb)를 헤드리스 자동배선합니다. "
            "Specctra DSN 내보내기 -> FreeRouting 2.5.0 (--gui.enabled=false --router.automatic_neckdown=false) -> "
            "SES 임포트 + KiCad 10 넷클래스 규정폭 트레이스 widen + 구리 영역(Zone) refill -> kicad-cli DRC 검증을 "
            "원샷으로 수행하며, 원본 보드는 절대 덮어쓰지 않고 <name>_routed.kicad_pcb 및 <name>_routed.drc.json으로 저장합니다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "board_path": {
                    "type": "string",
                    "description": "자동배선할 원본 .kicad_pcb 파일 경로 (절대 경로 또는 워크스페이스/프로젝트 기준 상대 경로).",
                },
                "min_width_mm": {
                    "type": "number",
                    "description": "최소 트랙 폭(mm). 넷클래스 폭, 보드 최소 트랙 폭과 비교해 가장 큰 값을 적용합니다 (기본값: 0.25).",
                    "default": 0.25,
                },
                "passes": {
                    "type": "integer",
                    "description": "FreeRouting 최대 자동배선 패스 수 (기본값: 80).",
                    "default": 80,
                },
                "threads": {
                    "type": "integer",
                    "description": "FreeRouting 최적화 스레드 수 (생략 시 FreeRouting 기본값 사용).",
                },
                "timeout_sec": {
                    "type": "integer",
                    "description": "FreeRouting 최대 대기 시간(초, 기본값: 900).",
                    "default": 900,
                },
            },
            "required": ["board_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_board_drc",
        "description": (
            "지정한 .kicad_pcb 보드에 대해 헤드리스 `kicad-cli pcb drc` (error 기준)를 실행하고 "
            "위반 건수, 미연결 넷 건수, 위반 유형 요약 및 .drc.json 리포트 경로를 반환합니다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "board_path": {
                    "type": "string",
                    "description": "DRC를 실행할 .kicad_pcb 파일 경로.",
                }
            },
            "required": ["board_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_kicad_environment",
        "description": (
            "KiCad AI 설계 환경의 5대 구성 요소(kicad-cli, KiCad Python/pcbnew, uvx/kicad-mcp-pro, "
            "포터블 JRE 25, FreeRouting 2.5.0 JAR) 상태를 점검합니다."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "run_mcp_health": {
                    "type": "boolean",
                    "description": "uvx kicad-mcp-pro health 실행 여부 (기본값: False — 이미 MCP가 실행 중일 때 빠른 점검).",
                    "default": False,
                }
            },
            "additionalProperties": False,
        },
    },
]


def _tool_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "get_kicad_agent_rules":
        proj = _active_project_dir()
        boards = _find_boards(ROOT, proj)
        parts = [
            f"Workspace Root : {ROOT}",
            f"Active Project : {proj}",
            f"Boards Found   : {', '.join(boards) if boards else '(none yet)'}",
            "",
            _read_agents_md(),
        ]
        guide_path = _guide_md_path()
        if arguments.get("include_design_guide") and guide_path is not None:
            parts += ["", "---", "", guide_path.read_text(encoding="utf-8", errors="replace")]
        return _tool_result("\n".join(parts))

    if name == "autoroute_board":
        raw_board = str(arguments.get("board_path", "")).strip()
        if not raw_board:
            return _tool_result("Error: `board_path` is required.", is_error=True)
        board = _resolve_board_path(raw_board)
        if not board.is_file():
            return _tool_result(f"Error: Board file not found: {board}", is_error=True)
        if board.suffix.lower() != ".kicad_pcb":
            return _tool_result(f"Error: Not a .kicad_pcb file: {board}", is_error=True)

        min_width = float(arguments.get("min_width_mm", 0.25))
        passes = arguments.get("passes", 80)
        threads = arguments.get("threads")
        timeout_sec = int(arguments.get("timeout_sec", 900))

        py = KICAD_PYTHON if KICAD_PYTHON.is_file() else Path(sys.executable)
        cmd = [
            str(py),
            str(ROOT / "scripts" / "autoroute.py"),
            str(board),
            "--min-width", str(min_width),
            "--timeout", str(timeout_sec),
        ]
        if passes is not None:
            cmd += ["--passes", str(int(passes))]
        if threads is not None:
            cmd += ["--threads", str(int(threads))]

        env = os.environ.copy()
        env["TMPDIR"] = SAFE_TMPDIR
        opened_warning = is_open_in_kicad(board)

        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout_sec + 120,
        )

        routed_board = board.with_name(f"{board.stem}_routed.kicad_pcb")
        drc_report = routed_board.with_suffix(".drc.json")
        summary: dict[str, Any] = {
            "input_board": str(board),
            "open_in_kicad_gui": opened_warning,
            "routed_board": str(routed_board) if routed_board.is_file() else None,
            "drc_report": str(drc_report) if drc_report.is_file() else None,
            "exit_code": proc.returncode,
            "status": {0: "OK_DRC_CLEAN", 2: "ROUTED_WITH_DRC_ISSUES"}.get(proc.returncode, "FAILED"),
        }
        if drc_report.is_file():
            try:
                drc_data = json.loads(drc_report.read_text(encoding="utf-8"))
                violations = drc_data.get("violations", [])
                unconnected = drc_data.get("unconnected_items", [])
                by_type: dict[str, int] = {}
                for v in violations:
                    k = v.get("type", "?")
                    by_type[k] = by_type.get(k, 0) + 1
                summary["drc"] = {
                    "passed": not violations and not unconnected,
                    "violations": len(violations),
                    "unconnected": len(unconnected),
                    "by_type": by_type,
                }
            except Exception as exc:
                summary["drc_parse_error"] = str(exc)

        log_output = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
        text = json.dumps(summary, indent=2, ensure_ascii=False) + "\n\n--- Pipeline Output ---\n" + log_output
        return _tool_result(text, is_error=(proc.returncode not in (0, 2)))

    if name == "run_board_drc":
        raw_board = str(arguments.get("board_path", "")).strip()
        if not raw_board:
            return _tool_result("Error: `board_path` is required.", is_error=True)
        board = _resolve_board_path(raw_board)
        summary = run_drc(board)
        return _tool_result(json.dumps(summary, indent=2, ensure_ascii=False))

    if name == "check_kicad_environment":
        run_health = bool(arguments.get("run_mcp_health", False))
        all_ok, checks = collect_env_status(run_mcp_health=run_health)
        payload = {"healthy": all_ok, "workspace": str(ROOT), "checks": checks}
        return _tool_result(json.dumps(payload, indent=2, ensure_ascii=False), is_error=not all_ok)

    raise KeyError(f"Unknown tool: {name}")


def _list_resources() -> list[dict[str, Any]]:
    resources = [
        {
            "uri": "kicad://workspace/AGENTS.md",
            "name": "KiCad AI 자동 PCB 설계 규칙 (AGENTS.md)",
            "description": "무간섭·비파괴 원칙, FreeRouting 2.5.0 필수 옵션, SES 후처리 및 DRC 검증 규칙",
            "mimeType": "text/markdown",
        }
    ]
    if _guide_md_path() is not None:
        resources.append(
            {
                "uri": "kicad://workspace/design-guide",
                "name": "MCU 데이터시트 기반 AI 대화형 PCB 초안 설계 가이드 (AI_PCB_Design_Guide_Prompt.md)",
                "description": "5단계 자동 설계 흐름 및 마스터 프롬프트 가이드",
                "mimeType": "text/markdown",
            }
        )
    return resources


def _read_resource(uri: str) -> list[dict[str, Any]]:
    if uri == "kicad://workspace/AGENTS.md":
        return [{"uri": uri, "mimeType": "text/markdown", "text": _read_agents_md()}]
    guide_path = _guide_md_path()
    if uri == "kicad://workspace/design-guide" and guide_path is not None:
        return [{"uri": uri, "mimeType": "text/markdown",
                 "text": guide_path.read_text(encoding="utf-8", errors="replace")}]
    raise KeyError(f"Resource not found: {uri}")


def _handle_request(method: str, params: dict[str, Any]) -> dict[str, Any]:
    if method == "initialize":
        requested = str(params.get("protocolVersion", "2024-11-05"))
        negotiated = requested if requested in SUPPORTED_PROTOCOLS else "2024-11-05"
        return {
            "protocolVersion": negotiated,
            "capabilities": {
                "tools": {},
                "resources": {},
                "prompts": {},
            },
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": SERVER_INSTRUCTIONS,
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        tool_args = params.get("arguments") or {}
        try:
            return _handle_tool_call(tool_name, tool_args)
        except KeyError as exc:
            raise ValueError(str(exc)) from exc
        except Exception as exc:
            return _tool_result(f"Tool execution failed: {exc}", is_error=True)
    if method == "resources/list":
        return {"resources": _list_resources()}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        uri = str(params.get("uri", ""))
        return {"contents": _read_resource(uri)}
    if method == "prompts/list":
        return {
            "prompts": [
                {
                    "name": "kicad_pcb_design_rules",
                    "description": "이 워크스페이스의 AGENTS.md 자동배선 규칙과 보드 현황을 대화에 불러옵니다.",
                }
            ]
        }
    if method == "prompts/get":
        prompt_name = str(params.get("name", ""))
        if prompt_name != "kicad_pcb_design_rules":
            raise ValueError(f"Unknown prompt: {prompt_name}")
        return {
            "description": "KiCad AI 자동 PCB 설계 및 FreeRouting 규칙 (AGENTS.md)",
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": (
                            "다음 KiCad 워크스페이스 규칙(AGENTS.md)을 준수하여 PCB 설계 및 자동배선을 진행해 주세요. "
                            "자동배선 시에는 반드시 `autoroute_board` MCP 도구를 사용해 원본 보드를 보호하고 "
                            "`*_routed.kicad_pcb`와 DRC 리포트를 생성해 주세요.\n\n" + _read_agents_md()
                        ),
                    },
                }
            ],
        }
    if method == "logging/setLevel":
        return {}
    raise NotImplementedError(f"Method not found: {method}")


def serve_mcp_stdio() -> int:
    """Serve JSON-RPC 2.0 over binary UTF-8 stdio (newline-delimited + Content-Length fallback)."""
    in_buf = sys.stdin.buffer
    out_buf = sys.stdout.buffer
    # Redirect Python-level sys.stdout to stderr so stray print() calls never corrupt the MCP wire.
    sys.stdout = sys.stderr

    def send(payload: dict[str, Any], use_headers: bool) -> None:
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if use_headers:
            header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
            out_buf.write(header + raw)
        else:
            out_buf.write(raw + b"\n")
        out_buf.flush()

    while True:
        first_line = in_buf.readline()
        if not first_line:
            break
        stripped = first_line.strip()
        if not stripped:
            continue

        use_headers = False
        if stripped.lower().startswith(b"content-length:"):
            use_headers = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = in_buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = in_buf.read(length)
        else:
            body = stripped

        try:
            msg = json.loads(body.decode("utf-8", errors="replace"))
        except json.JSONDecodeError as exc:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
                 use_headers)
            continue

        if not isinstance(msg, dict):
            continue

        # Notifications (e.g. notifications/initialized) do not carry an "id" and must not receive a reply.
        if "id" not in msg:
            continue

        req_id = msg.get("id")
        method = str(msg.get("method", ""))
        params = msg.get("params") or {}
        try:
            result = _handle_request(method, params)
            send({"jsonrpc": "2.0", "id": req_id, "result": result}, use_headers)
        except NotImplementedError as exc:
            send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": str(exc)}}, use_headers)
        except (ValueError, KeyError) as exc:
            send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}, use_headers)
        except Exception as exc:
            send({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": f"Internal error: {exc}"}},
                 use_headers)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check-env", action="store_true", help="Run 5-step KiCad AI environment check")
    ap.add_argument("--sync-config", action="store_true",
                    help="Sync Claude Desktop & VS Code MCP configs with kicad + kicad-autoroute")
    ap.add_argument("--project", type=Path, default=None, help="Active KiCad project directory for --sync-config")
    ap.add_argument("--no-vscode", action="store_true", help="Do not touch .vscode/mcp.json during --sync-config")
    args = ap.parse_args()

    if args.check_env:
        return cli_check_env()
    if args.sync_config:
        proj = (args.project or ROOT).resolve()
        if not proj.exists():
            proj = ROOT
        written = sync_mcp_configs(proj, sync_vscode=not args.no_vscode)
        for p in written:
            print(f"   OK -> {p}")
        return 0
    return serve_mcp_stdio()


if __name__ == "__main__":
    sys.exit(main())
