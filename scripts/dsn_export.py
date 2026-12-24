"""Export a KiCad board to Specctra DSN (headless, no KiCad GUI).

Usage (KiCad bundled Python):
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts\\dsn_export.py board.kicad_pcb [out.dsn]

The default output is <board>.dsn next to the board. The board file itself is never modified.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from kicad_common import PipelineError, load_board, log, main_wrapper


def export_dsn(board_path: Path, dsn_path: Path) -> Path:
    import pcbnew

    board = load_board(board_path)
    if len(board.GetFootprints()) == 0:
        raise PipelineError("Board has no footprints. Update the PCB from the schematic first (F8 in KiCad).")
    if board.GetBoardEdgesBoundingBox().GetWidth() == 0:
        raise PipelineError("Board has no outline on Edge.Cuts. FreeRouting needs a closed board outline.")

    dsn_path.parent.mkdir(parents=True, exist_ok=True)
    if dsn_path.exists():
        dsn_path.unlink()
    try:
        ok = pcbnew.ExportSpecctraDSN(board, str(dsn_path))
    except Exception as exc:  # e.g. a footprint with an invalid pad shape
        raise PipelineError(f"Specctra DSN export failed: {exc}") from exc
    if not ok or not dsn_path.is_file() or dsn_path.stat().st_size == 0:
        raise PipelineError("Specctra DSN export failed (check that every footprint has valid pads and the outline is closed).")

    nets = max(board.GetNetCount() - 1, 0)  # net 0 is the unconnected placeholder
    log("dsn_export", f"OK: {dsn_path} ({dsn_path.stat().st_size:,} bytes, "
                      f"{len(board.GetFootprints())} footprints, {nets} nets)")
    return dsn_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("board", type=Path)
    ap.add_argument("dsn", type=Path, nargs="?")
    a = ap.parse_args()
    board = a.board.resolve()
    export_dsn(board, (a.dsn or board.with_suffix(".dsn")).resolve())
    return 0


if __name__ == "__main__":
    main_wrapper(main)
