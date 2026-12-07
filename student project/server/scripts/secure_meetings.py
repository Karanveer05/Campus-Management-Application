"""Give the video meetings their own private key, instead of the development one that ships with the project.

    secure_meetings.bat            (makes a new random key and secret; does nothing if one already exists)
    secure_meetings.bat --force    (makes a new pair even if one exists: running meetings end, everyone re-joins)

The pair is written to BOTH places that must agree: server/.livekit_keys (read by the app, git-ignored) and tools/livekit/livekit.yaml (read by the meeting server).
Restart start_server.bat and start_meetings.bat afterwards."""
import json
import re
import secrets
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
KEYS = SERVER / ".livekit_keys"
YAML = SERVER.parent / "tools" / "livekit" / "livekit.yaml"


def make_keys(keys_path: Path = KEYS, yaml_path: Path = YAML, force: bool = False) -> tuple[str, str] | None:
    """Make and write the pair; returns (key, secret), or None when a pair already exists and force is off."""
    if keys_path.exists() and not force:
        return None
    key, secret = "c365" + secrets.token_hex(6), secrets.token_urlsafe(48)
    text = yaml_path.read_text(encoding="utf-8")
    block = f'keys:\n  {key}: "{secret}"\n'
    if re.search(r"^keys:\s*\n(?:[ \t]+\S.*\n?)+", text, re.M):
        text = re.sub(r"^keys:\s*\n(?:[ \t]+\S.*\n?)+", block, text, count=1, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n" + block
    text = re.sub(r"^# Development settings.*\n", "# Campus meeting server. The keys below are private (made by secure_meetings.bat); the app reads the same pair from server/.livekit_keys.\n", text, count=1, flags=re.M)
    yaml_path.write_text(text, encoding="utf-8")
    keys_path.write_text(json.dumps({"key": key, "secret": secret}), encoding="utf-8")
    return key, secret


def main() -> int:
    force = "--force" in sys.argv
    if not YAML.exists():
        print(f"The meeting server's settings were not found ({YAML}).")
        return 1
    made = make_keys(force=force)
    if made is None:
        print("The meetings already have their own private key. Use --force to make a new one (running meetings would end).")
        return 0
    print(f"Done. New meeting key: {made[0]} (the secret is saved in server\\.livekit_keys and tools\\livekit\\livekit.yaml, and never shown).")
    print("Restart start_server.bat and start_meetings.bat so both use it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
