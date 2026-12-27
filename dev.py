"""Starts everything for local development: python dev.py  (stop with Ctrl+C)

Database, queue, API, one worker and the website. Docker must be running. The first start also builds the C++ compiler image.
"""

import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
VENV = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
SECRET_FILE = ROOT / ".env"


def jwt_secret() -> str:
    """Keep one secret in .env (ignored by Git), so restarts do not log you out."""
    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(f"JWT_SECRET={secrets.token_hex(32)}\n")
    values = dict(
        line.split("=", 1) for line in SECRET_FILE.read_text().splitlines() if "=" in line
    )
    return values["JWT_SECRET"]


def main() -> None:
    python = str(VENV)
    npm = shutil.which("npm") or sys.exit("npm was not found. Install Node.js first.")
    env = {**os.environ, "JWT_SECRET": jwt_secret()}

    def run(*command: str) -> None:
        subprocess.run(command, cwd=ROOT, env=env, check=True)

    with open(ROOT / "images" / "cpp.Dockerfile") as dockerfile:  # quick after the first time
        command = ["docker", "build", "--quiet", "--tag", "code-judge-cpp", "-"]
        subprocess.run(command, stdin=dockerfile, check=True)
    run("docker", "compose", "up", "-d", "--wait")
    run(python, "-m", "alembic", "upgrade", "head")
    run(python, "-m", "api.seed")

    processes = [
        subprocess.Popen([python, "-m", "uvicorn", "api.main:app", "--port", "8010"], cwd=ROOT, env=env),
        subprocess.Popen([python, "-m", "worker.main"], cwd=ROOT, env=env),
        subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "web"),
    ]
    print("\nOpen http://127.0.0.1:5173  (press Ctrl+C to stop)\n", flush=True)
    try:
        while all(process.poll() is None for process in processes):
            time.sleep(1)
        print("One part stopped, so the rest is stopping too.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            process.wait()


if __name__ == "__main__":
    main()
