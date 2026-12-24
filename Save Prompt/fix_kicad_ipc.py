import json, os, subprocess
from pathlib import Path

# 1. kicad_common.json에서 IPC API 활성화
cfg_path = Path(os.environ["APPDATA"]) / "kicad" / "10.0" / "kicad_common.json"
cfg_path.parent.mkdir(parents=True, exist_ok=True)
data = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
data.setdefault("api", {})["enable_server"] = True
cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
print(f"[OK] IPC 활성화 완료: {cfg_path}")

# 2. KiCad 10 실행 (IPC 연결 유지용)
candidates = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/bin/kicad.exe",
    Path("C:/Program Files/KiCad/10.0/bin/kicad.exe"),
]
kicad_exe = next((p for p in candidates if p.exists()), None)

if kicad_exe:
    subprocess.Popen([str(kicad_exe)], creationflags=subprocess.DETACHED_PROCESS)
    print(f"[OK] KiCad 실행됨: {kicad_exe}")
else:
    print("[!] kicad.exe를 찾지 못했습니다. KiCad 10을 직접 실행해 주세요.")