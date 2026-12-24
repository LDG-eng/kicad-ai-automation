"""One-shot auto-routing: DSN export -> FreeRouting 2.5.0 -> SES import + widen + zone refill -> DRC.

Usage (KiCad bundled Python):
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts\\autoroute.py [board.kicad_pcb ...]
      [--min-width 0.25] [--passes 100] [--timeout 1800] [--threads N]

- With no board argument a file-open dialog is shown (used by autoroute.bat double-click).
- Several boards can be given (drag & drop multiple files onto autoroute.bat).
- The input board is never modified. Results for <name>.kicad_pcb:
      <name>_routed.kicad_pcb         routed board (+ .kicad_pro/.kicad_prl written by KiCad)
      <name>_routed.drc.json          DRC report (errors only)
      <name>_autoroute\\              intermediate files: <name>.dsn, <name>.ses, freerouting.log
Exit code: 0 = all boards routed and DRC clean, 2 = DRC issues remain, 1 = a step failed.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from dsn_export import export_dsn
from kicad_common import (FREEROUTING_JAR, FREEROUTING_PRIVACY_OPTS, FREEROUTING_REQUIRED_OPTS,
                          JAVA, ROOT, PipelineError, is_open_in_kicad, log, main_wrapper,
                          print_drc, require_file, run_drc)
from ses_import import apply_ses

RESULT_RE = re.compile(r"\((\d+) unrouted and (\d+) violations\)")
TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d{3}\s+")


def pick_boards() -> list[Path]:
    """Windows file-open dialog via PowerShell (KiCad's Python has no tkinter)."""
    init_dir = str(ROOT).replace("'", "''")
    ps = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$d=New-Object System.Windows.Forms.OpenFileDialog;"
        "$d.Title='Select KiCad board(s) to auto-route';"
        f"$d.InitialDirectory='{init_dir}';"
        "$d.Filter='KiCad PCB (*.kicad_pcb)|*.kicad_pcb';"
        "$d.Multiselect=$true;"
        "if($d.ShowDialog() -eq 'OK'){ $d.FileNames -join \"`n\" }"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps],
                         stdin=subprocess.DEVNULL, capture_output=True,
                         encoding="utf-8", errors="replace").stdout
    return [Path(line.strip()) for line in out.splitlines() if line.strip()]


def run_freerouting(dsn: Path, ses: Path, log_path: Path, passes: int | None,
                    threads: int | None, timeout: int) -> tuple[int | None, int | None]:
    require_file(JAVA, "Portable Java (tools\\jre25)")
    require_file(FREEROUTING_JAR, "FreeRouting JAR")
    if ses.exists():
        ses.unlink()

    cmd = [
        str(JAVA),
        "-Duser.language=en",
        "-Dstdout.encoding=UTF-8",
        "-Dstderr.encoding=UTF-8",
        "-Dfile.encoding=UTF-8",
        "-jar", str(FREEROUTING_JAR),
        "-de", str(dsn),
        "-do", str(ses),
    ]
    if passes:
        cmd += [f"--router.autorouter.max_passes={passes}"]
    if threads:
        cmd += ["-mt", str(threads)]
    cmd += FREEROUTING_PRIVACY_OPTS + FREEROUTING_REQUIRED_OPTS
    log("freerouting", "running: " + " ".join(f'"{c}"' if " " in c else c for c in cmd[5:]))

    result: tuple[int | None, int | None] = (None, None)
    start = time.time()
    timed_out = threading.Event()
    log_markers = ("pass #", "stage completed", "could not be routed", "unrouted connections):",
                   "ERROR", "Exception", "WARN")
    with open(log_path, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        # Watchdog: kills FreeRouting even if it hangs without printing anything.
        watchdog = threading.Timer(timeout, lambda: (timed_out.set(), proc.kill()))
        watchdog.start()
        try:
            for line in proc.stdout:
                lf.write(line)
                m = RESULT_RE.search(line)
                if m:
                    result = (int(m.group(1)), int(m.group(2)))
                if any(k in line for k in log_markers):
                    cleaned = TIMESTAMP_RE.sub("", line.rstrip())
                    print("   " + cleaned, flush=True)
            proc.wait()
        finally:
            watchdog.cancel()
            if proc.poll() is None:
                proc.kill()

    if timed_out.is_set():
        raise PipelineError(f"FreeRouting exceeded --timeout {timeout}s (log: {log_path})")
    if proc.returncode != 0 or not ses.is_file():
        raise PipelineError(f"FreeRouting failed (exit {proc.returncode}). See {log_path}")
    log("freerouting", f"done in {time.time() - start:.1f}s -> {ses.name}"
        + (f" ({result[0]} unrouted, {result[1]} violations)" if result[0] is not None else ""))
    return result


def route_one(board: Path, a) -> int:
    board = board.resolve()
    print("=" * 78)
    log("autoroute", f"board: {board}")
    require_file(board, "Board file")
    if board.stem.endswith("_routed"):
        log("autoroute", "note: input already looks like a routed output; routing it again anyway")
    if is_open_in_kicad(board):
        log("autoroute", "note: board is open in KiCad. Only the SAVED file is routed; it is not modified.")

    work = board.with_name(f"{board.stem}_autoroute")
    work.mkdir(exist_ok=True)
    dsn, ses = work / f"{board.stem}.dsn", work / f"{board.stem}.ses"
    out = board.with_name(f"{board.stem}_routed.kicad_pcb")

    log("autoroute", "[1/4] Specctra DSN export")
    export_dsn(board, dsn)
    log("autoroute", "[2/4] FreeRouting")
    unrouted, _ = run_freerouting(dsn, ses, work / "freerouting.log", a.passes, a.threads, a.timeout)
    log("autoroute", "[3/4] SES import + widen + zone refill")
    apply_ses(board, ses, out, a.min_width)
    log("autoroute", "[4/4] DRC")
    summary = run_drc(out)
    print_drc(summary, "autoroute")
    if unrouted:
        log("autoroute", f"warning: FreeRouting left {unrouted} connection(s) unrouted")
    log("autoroute", f"result: {out}")
    return 0 if summary["passed"] else 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("boards", type=Path, nargs="*")
    ap.add_argument("--min-width", type=float, default=0.0,
                    help="minimum track width in mm (net class / board minimum always apply)")
    ap.add_argument("--passes", type=int, default=None, help="FreeRouting max passes (-mp)")
    ap.add_argument("--threads", type=int, default=None, help="FreeRouting optimizer threads (-mt)")
    ap.add_argument("--timeout", type=int, default=1800, help="FreeRouting timeout in seconds")
    a = ap.parse_args()

    boards = a.boards or pick_boards()
    if not boards:
        log("autoroute", "no board selected")
        return 1

    codes = []
    for b in boards:
        try:
            codes.append(route_one(b, a))
        except PipelineError as exc:
            print(f"\nERROR ({b.name}): {exc}", file=sys.stderr, flush=True)
            codes.append(1)
    print("=" * 78)
    for b, c in zip(boards, codes):
        log("summary", f"{['OK (DRC clean)', 'FAILED', 'ROUTED, DRC issues'][c]:<20} {b.name}")
    return 1 if 1 in codes else max(codes)


if __name__ == "__main__":
    main_wrapper(main)
