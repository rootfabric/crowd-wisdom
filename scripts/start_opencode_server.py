from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = PROJECT_ROOT / ".env"
EXAMPLE_ENV_PATH = PROJECT_ROOT / ".env.example"


def load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values = dotenv_values(path)
    return {str(key): str(value) for key, value in values.items() if key and value is not None}


def build_env() -> dict[str, str]:
    env = os.environ.copy()

    # .env.example provides defaults, .env overrides them.
    for key, value in load_env_file(EXAMPLE_ENV_PATH).items():
        env.setdefault(key, value)
    for key, value in load_env_file(ENV_PATH).items():
        env[key] = value

    required = [
        "OPENCODE_LLM_PROXY_BASE_URL",
        "OPENCODE_LLM_PROXY_API_KEY",
        "OPENCODE_MODEL",
        "OPENCODE_SMALL_MODEL",
        "OPENCODE_SERVER_USERNAME",
        "OPENCODE_SERVER_PASSWORD",
    ]
    missing = [key for key in required if not env.get(key)]
    if missing:
        raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")

    return env


def main() -> int:
    if not ENV_PATH.exists():
        print("No .env found. Copy .env.example to .env first.", file=sys.stderr)
        return 1

    env = build_env()
    os.environ.update(env)
    sys.path.insert(0, str(PROJECT_ROOT))

    from backend.settings import load_settings
    from backend.opencode_project import ensure_opencode_project

    settings = load_settings()
    opencode_project_dir = ensure_opencode_project(settings, settings.opencode_model)
    generated_config = opencode_project_dir / "opencode.json"

    opencode_bin = env.get("OPENCODE_BIN", "opencode")
    host = env.get("OPENCODE_SERVER_HOST", "0.0.0.0")
    port = env.get("OPENCODE_SERVER_PORT", "4096")
    mode = env.get("OPENCODE_SERVER_MODE", "web").strip().lower()
    if mode not in {"web", "serve"}:
        raise SystemExit("OPENCODE_SERVER_MODE must be web or serve")

    # Force OpenCode to see the rendered config with literal baseURL/apiKey.
    # The working directory is also the rendered project, so project config has highest precedence.
    env["OPENCODE_CONFIG"] = str(generated_config)
    env["OPENCODE_CONFIG_DIR"] = str(opencode_project_dir / ".opencode")

    print(f"Starting OpenCode {mode}")
    print(f"  cwd:      {opencode_project_dir}")
    print(f"  config:   {generated_config}")
    print(f"  binary:   {opencode_bin}")
    print(f"  listen:   {host}:{port}")
    print(f"  baseURL:  {settings.opencode_llm_proxy_base_url}")
    print(f"  model:    {settings.opencode_model}")
    print(f"  small:    {settings.opencode_small_model}")

    command = [opencode_bin, mode, "--hostname", host, "--port", str(port)]
    try:
        return subprocess.call(command, cwd=str(opencode_project_dir), env=env)
    except FileNotFoundError:
        print(f"OpenCode executable was not found: {opencode_bin}", file=sys.stderr)
        print("Set OPENCODE_BIN in .env, for example C:\\Users\\root\\AppData\\Roaming\\npm\\opencode.cmd", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
