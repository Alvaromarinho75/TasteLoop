"""Run the project's offline checks with its locked Python environment."""

import argparse
import ipaddress
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "artifacts" / "private"


def loopback_only(event, args):
    if event in {"socket.connect", "socket.bind", "socket.sendto"}:
        address = args[1]
        if not isinstance(address, tuple):
            return
        host = address[0]
    elif event in {"socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"}:
        host = args[0]
    else:
        return
    if host is None or host in ("localhost", b"localhost"):
        return
    try:
        if ipaddress.ip_address(
            host.decode("ascii") if isinstance(host, bytes) else host
        ).is_loopback:
            return
    except ValueError:
        pass
    raise PermissionError("Offline pytest permits only loopback networking")


def run_checks():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("quick", "full", "ui"))
    parser.add_argument("tests", nargs="*", help="Test files or node IDs for quick mode")
    args = parser.parse_args()
    if bool(args.tests) != (args.mode == "quick"):
        parser.error("quick requires explicit tests; full and ui always run the complete suite")

    env = os.environ.copy()
    venv = ROOT / ".venv"
    env.update(
        UV_CACHE_DIR=str(PRIVATE / "uv-cache"),
        UV_PROJECT_ENVIRONMENT=str(venv),
        UV_PYTHON_DOWNLOADS="never",
    )
    env.pop("OPENAI_API_KEY", None)
    if args.mode == "ui":
        firefox = env.get("TASTELOOP_TEST_FIREFOX")
        if not firefox or not Path(firefox).is_file():
            print("BLOCKED: set TASTELOOP_TEST_FIREFOX to the installed Firefox executable.")
            return 2
    else:
        env.pop("TASTELOOP_TEST_FIREFOX", None)

    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def check(label, command):
        print(f"Running {label}", flush=True)
        subprocess.run(command, cwd=ROOT, env=env, check=True)

    try:
        check("locked offline environment", ["uv", "sync", "--locked", "--offline"])
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"BLOCKED: could not prepare the locked offline environment ({exc}).")
        return 2
    try:
        if args.mode != "quick":
            check("Ruff", [python, "-m", "ruff", "check", ".", "scripts/check.py"])
            check("format", [python, "-m", "ruff", "format", "--check", ".", "scripts/check.py"])
            check("plan", [python, "scripts/validate_plan.py"])
            check("working tree whitespace", ["git", "diff", "--check"])
            check("staged whitespace", ["git", "diff", "--cached", "--check"])
            if args.mode == "ui":
                for script in sorted((ROOT / "src/tasteloop/demo").rglob("*.js")):
                    check(f"JavaScript {script.name}", ["node", "--check", script])
            if os.name == "nt":
                try:
                    subprocess.run(
                        [python, "-c", "import asyncio; asyncio.new_event_loop().close()"],
                        cwd=ROOT,
                        env=env,
                        timeout=12,
                        check=True,
                    )
                except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
                    print(
                        "BLOCKED: Windows asyncio loopback probe failed. Full pytest did not run."
                    )
                    return 2
        PRIVATE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="check-", dir=PRIVATE) as work:
            check(
                "pytest",
                [
                    python,
                    __file__,
                    "_pytest",
                    "-q",
                    "--basetemp",
                    str(Path(work) / "pytest"),
                    *args.tests,
                ],
            )
    except FileNotFoundError as exc:
        print(f"BLOCKED: required executable or path unavailable ({exc}).")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"FAILED: {exc.cmd} returned {exc.returncode}.")
        return 1
    print(f"PASS: {args.mode}")
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["_pytest"]:
        sys.addaudithook(loopback_only)
        import pytest

        sys.exit(pytest.main(sys.argv[2:]))
    sys.exit(run_checks())
