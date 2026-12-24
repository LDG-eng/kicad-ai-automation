"""Shared paths and helpers for the KiCad auto-routing scripts.

All scripts run with KiCad's bundled Python (it ships the `pcbnew` module):
    "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe"
Every path below can be overridden with the matching environment variable.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

def norm_path(path: Path) -> str:
    """Resolve a path and normalize its Windows drive letter to uppercase."""
    s = str(path.resolve())
    return (s[0].upper() + s[1:]) if len(s) >= 2 and s[1] == ":" else s


ROOT = Path(norm_path(Path(__file__).resolve().parent.parent))

# Guard against third-party tools (e.g. ESTsoft) setting TMPDIR inside Documents,
# which triggers Windows Defender Controlled Folder Access blocks on kicad-cli/Python.
if "Documents" in os.environ.get("TMPDIR", ""):
    os.environ["TMPDIR"] = os.environ.get("TEMP") or os.environ.get("TMP") or str(Path.home() / "AppData" / "Local" / "Temp")
KICAD_BIN = Path(os.environ.get("KICAD_BIN", r"C:\Program Files\KiCad\10.0\bin"))
KICAD_CLI = Path(os.environ.get("KICAD_CLI_PATH", str(KICAD_BIN / "kicad-cli.exe")))
JAVA = Path(os.environ.get("FREEROUTING_JAVA", str(ROOT / "tools" / "jre25" / "bin" / "java.exe")))
FREEROUTING_JAR = Path(os.environ.get("FREEROUTING_JAR", str(ROOT / "tools" / "freerouting-2.5.0.jar")))

# Mandatory FreeRouting 2.5.0 options (see AGENTS.md rule 2).
FREEROUTING_REQUIRED_OPTS = ["--gui.enabled=false", "--router.automatic_neckdown=false"]

# Batch-mode flags that disable background servers and external telemetry/update checks.
FREEROUTING_PRIVACY_OPTS = [
    "--api_server.enabled=false",
    "--mcp_server.enabled=false",
    "--usage_and_diagnostic_data.disable_analytics=true",
    "--profile.allow_telemetry=false",
]


class PipelineError(RuntimeError):
    """A step failed in a way the user can act on (message is shown as-is)."""


def log(tag: str, msg: str) -> None:
    print(f"[{tag}] {msg}", flush=True)


def require_file(path: Path, what: str) -> Path:
    if not path.is_file():
        raise PipelineError(f"{what} not found: {path}")
    return path


def lock_file(board: Path) -> Path:
    """KiCad writes '~<name>.kicad_pcb.lck' next to a board that is open in the GUI."""
    return board.with_name(f"~{board.name}.lck")


def is_open_in_kicad(board: Path) -> bool:
    return lock_file(board).exists()


def load_board(path: Path):
    import pcbnew  # imported lazily so --help works without KiCad Python

    require_file(path, "Board file")
    if path.suffix.lower() != ".kicad_pcb":
        raise PipelineError(f"Not a .kicad_pcb file: {path}")
    try:
        board = pcbnew.LoadBoard(str(path))
    except Exception as exc:  # pcbnew raises IOError on parse failures
        raise PipelineError(f"Could not load board {path}: {exc}") from exc
    if board is None:
        raise PipelineError(f"Could not load board {path}")
    return board


def run_drc(board_path: Path, report_path: Path | None = None) -> dict:
    """Run `kicad-cli pcb drc` (errors only) and return a summary dict."""
    require_file(KICAD_CLI, "kicad-cli")
    report_path = report_path or board_path.with_suffix(".drc.json")
    cmd = [str(KICAD_CLI), "pcb", "drc", "--format", "json", "--severity-error",
           "--exit-code-violations", "-o", str(report_path), str(board_path)]
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if not report_path.is_file():
        combined = f"{proc.stdout}{proc.stderr}"
        if "Documents\\KiCad" in combined:
            raise PipelineError(
                "kicad-cli could not create/access '%USERPROFILE%\\Documents\\KiCad' "
                "(blocked by agent sandbox or Windows Controlled Folder Access).\n" + combined
            )
        raise PipelineError(f"DRC did not produce a report (exit {proc.returncode}):\n{combined}")

    data = json.loads(report_path.read_text(encoding="utf-8"))
    violations = data.get("violations", [])
    unconnected = data.get("unconnected_items", [])
    by_type: dict[str, int] = {}
    for v in violations:
        by_type[v.get("type", "?")] = by_type.get(v.get("type", "?"), 0) + 1
    return {
        "passed": not violations and not unconnected,
        "violations": len(violations),
        "unconnected": len(unconnected),
        "by_type": by_type,
        "report": str(report_path),
        "exit_code": proc.returncode,
    }


def print_drc(summary: dict, tag: str = "drc") -> None:
    state = "PASS" if summary["passed"] else "FAIL"
    log(tag, f"{state}: {summary['violations']} violation(s), {summary['unconnected']} unconnected item(s)")
    for kind, n in sorted(summary["by_type"].items(), key=lambda kv: -kv[1]):
        log(tag, f"   {n:4d} x {kind}")
    log(tag, f"report: {summary['report']}")


def main_wrapper(main) -> None:
    """Turn PipelineError into a clean message + exit code 1."""
    try:
        sys.exit(main())
    except PipelineError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
