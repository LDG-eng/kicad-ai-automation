"""Apply a FreeRouting SES to a board, widen necked-down traces, refill zones, then run DRC.

Usage (KiCad bundled Python):
  "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" scripts\\ses_import.py board.kicad_pcb routed.ses
      [--out board_routed.kicad_pcb] [--min-width 0.25] [--no-drc]

- Output defaults to <board>_routed.kicad_pcb. Overwriting the input board is refused
  (AGENTS.md rule 1: never overwrite a board the user may have open in KiCad).
- Required width per track = max(net class track width, board minimum track width, --min-width).
  Only tracks narrower than that are widened; vias are left alone.
- Copper zones are refilled after import so pours clear the new tracks.
- The DRC report (errors only) is written next to the output as <name>.drc.json.
  Exit code: 0 = DRC clean, 2 = DRC violations/unconnected items, 1 = failure.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from kicad_common import (PipelineError, load_board, log, main_wrapper, print_drc,
                          require_file, run_drc)


def _netclass_width(board, track, cache: dict) -> int:
    """Net class track width in IU. Uses NET_SETTINGS because track.GetEffectiveNetClass()
    returns an unwrapped SwigPyObject in the KiCad 10 Python bindings."""
    name = track.GetNetname()
    if name not in cache:
        width = 0
        try:
            nc = board.GetDesignSettings().m_NetSettings.GetEffectiveNetClass(name)
            width = int(nc.GetTrackWidth())
        except Exception:
            pass
        cache[name] = width
    return cache[name]


def widen_tracks(board, min_width_iu: int) -> tuple[int, int]:
    """Widen tracks/arcs narrower than their required width. Returns (changed, total)."""
    import pcbnew

    board_min = int(board.GetDesignSettings().m_TrackMinWidth)
    floor = max(board_min, min_width_iu)
    cache: dict = {}
    changed = total = 0
    for t in board.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        total += 1
        req = max(_netclass_width(board, t, cache), floor)
        if t.GetWidth() < req:
            t.SetWidth(req)
            changed += 1
    return changed, total


def apply_ses(board_path: Path, ses_path: Path, out_path: Path, min_width_mm: float) -> Path:
    import pcbnew

    require_file(ses_path, "SES file")
    if out_path.resolve() == board_path.resolve():
        raise PipelineError("Refusing to overwrite the input board. Use --out with a different file name.")

    board = load_board(board_path)
    before = len(board.GetTracks())
    try:
        ok = pcbnew.ImportSpecctraSES(board, str(ses_path))
    except Exception as exc:
        raise PipelineError(f"SES import failed: {exc}") from exc
    if not ok:
        raise PipelineError("SES import failed (does the SES belong to this board?)")
    log("ses_import", f"applied {ses_path.name}: {before} -> {len(board.GetTracks())} track/via items")

    changed, total = widen_tracks(board, pcbnew.FromMM(min_width_mm))
    log("ses_import", f"widened {changed} of {total} track segment(s) to the required width")

    zones = board.Zones()
    if len(zones):
        pcbnew.ZONE_FILLER(board).Fill(zones)
        log("ses_import", f"refilled {len(zones)} zone(s)")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not pcbnew.SaveBoard(str(out_path), board):
        raise PipelineError(f"Could not save {out_path}")
    log("ses_import", f"saved {out_path}")

    # Propagate companion .kicad_pro (net classes, libraries) and .kicad_dru (custom DRC rules)
    # so headless `kicad-cli pcb drc` and KiCad GUI evaluate `<name>_routed.kicad_pcb` identically.
    copied_sidecars: list[str] = []
    for ext in (".kicad_pro", ".kicad_dru"):
        src_sidecar = board_path.with_suffix(ext)
        dst_sidecar = out_path.with_suffix(ext)
        if src_sidecar.is_file() and src_sidecar.resolve() != dst_sidecar.resolve():
            shutil.copy2(src_sidecar, dst_sidecar)
            copied_sidecars.append(dst_sidecar.name)
    if copied_sidecars:
        log("ses_import", f"synced companion rules/project: {', '.join(copied_sidecars)}")
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("board", type=Path)
    ap.add_argument("ses", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="output board (default: <board>_routed.kicad_pcb)")
    ap.add_argument("--min-width", type=float, default=0.0, help="minimum track width in mm (default: 0)")
    ap.add_argument("--no-drc", action="store_true", help="skip kicad-cli DRC")
    a = ap.parse_args()

    board = a.board.resolve()
    out = (a.out or board.with_name(f"{board.stem}_routed.kicad_pcb")).resolve()
    apply_ses(board, a.ses.resolve(), out, a.min_width)
    if a.no_drc:
        return 0
    summary = run_drc(out)
    print_drc(summary, "ses_import")
    return 0 if summary["passed"] else 2


if __name__ == "__main__":
    main_wrapper(main)
