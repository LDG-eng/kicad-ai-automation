import json, sys
from pathlib import Path

# 사용법: python set_mcp_mode.py experimental (또는 manufacturing)
target_mode = sys.argv[1] if len(sys.argv) > 1 else "experimental"
mcp_path = Path(".vscode/mcp.json")

if not mcp_path.exists():
    sys.exit(f"[!] 파일을 찾을 수 없습니다: {mcp_path}")

data = json.loads(mcp_path.read_text(encoding="utf-8"))

# servers 또는 mcp.servers 구조 대응
servers = data.get("servers") or data.get("mcp", {}).get("servers", {})
kicad_srv = servers.get("kicad")

if not kicad_srv or "args" not in kicad_srv:
    sys.exit("[!] 'kicad' MCP 서버 설정을 찾을 수 없습니다.")

args = kicad_srv["args"]
if "--mode" in args:
    args[args.index("--mode") + 1] = target_mode
else:
    args.extend(["--mode", target_mode])

mcp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"[OK] MCP 모드 변경 완료: --mode {target_mode}")
print("-> VS Code에서 'Reload Window'를 실행해 MCP 서버를 재시작하세요.")