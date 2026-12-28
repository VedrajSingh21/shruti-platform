"""First-time Shruti setup for Windows, macOS and Linux; no provider secrets needed."""
from __future__ import annotations
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

REPO = "https://github.com/VedrajSingh21/shruti-platform.git"
HERE = Path(__file__).resolve().parent


def run(args: list[str], cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=cwd, check=True)


def tool(name: str, *alternatives: str) -> str:
    for candidate in (name, *alternatives):
        executable = shutil.which(candidate)
        if executable:
            return executable
    raise RuntimeError(f"Missing {name}. Install it from its official website and retry.")


def verify_prerequisites(needs_git: bool) -> tuple[str, str | None]:
    if sys.version_info < (3, 11):
        raise RuntimeError("Python 3.11 or newer is required; Python 3.12 is recommended.")
    node = tool("node")
    npm = tool("npm.cmd", "npm") if sys.platform == "win32" else tool("npm")
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if int(version.lstrip("v").split(".")[0]) < 24:
        raise RuntimeError(f"Node.js 24 or newer is required; found {version}.")
    for name in ("ffmpeg", "ffprobe"):
        subprocess.run([tool(name), "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    subprocess.run([npm, "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    git = tool("git") if needs_git else None
    if git:
        subprocess.run([git, "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    print(f"Prerequisites ready: Python {sys.version.split()[0]}, Node {version}, npm, FFmpeg/FFprobe.")
    return npm, git


def is_checkout(path: Path) -> bool:
    return all((path / name).is_file() for name in (
        "backend/launch.py", "backend/requirements.txt", "frontend/package-lock.json"
    ))


def install(args: argparse.Namespace) -> int:
    extracted = is_checkout(HERE)
    project = HERE if extracted else HERE / "shruti-platform"
    if not extracted and project.exists():
        raise RuntimeError(f"{project} already exists. Use a new folder or follow the existing-clone guide.")
    if (project / "private/shruti.sqlite3").exists() or (project / ".env").exists():
        raise RuntimeError("An existing workspace or .env was found. Back up and follow the existing-clone guide; first-time setup will not modify it.")
    npm, git = verify_prerequisites(not extracted)
    if args.check_only:
        print("Check only: no download, install, or launch was performed.")
        return 0
    print(f"Install location: {project}")
    print("Downloads public project code and dependencies, creates a local virtual environment, and starts Shruti on localhost only. No API key is requested. No administrator access or paid service is required.")
    if not args.yes and input("Type SETUP to continue: ").strip() != "SETUP":
        print("Setup cancelled.")
        return 0
    if not extracted:
        assert git is not None
        run([git, "clone", "--depth", "1", "--branch", "main", REPO, str(project)])
    if not is_checkout(project):
        raise RuntimeError("Project files are missing. Re-download the official source archive.")
    run([sys.executable, "-m", "venv", str(project / ".venv")], project)
    python = project / (".venv/Scripts/python.exe" if sys.platform == "win32" else ".venv/bin/python")
    run([str(python), "-m", "pip", "install", "-r", "backend/requirements.txt"], project)
    run([npm, "--prefix", "frontend", "ci", "--legacy-peer-deps"], project)
    print("Installation complete.")
    if args.install_only:
        print(f"To start: run {python} backend/launch.py --local-account from {project}")
        return 0
    print("Starting private Shruti. Open http://localhost:3000 and create a local account. Live provider calls are disabled by default.")
    run([str(python), "backend/launch.py", "--local-account"], project)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-only", action="store_true", help="Check prerequisites only; no files changed.")
    parser.add_argument("--install-only", action="store_true", help="Install but do not launch.")
    parser.add_argument("--yes", action="store_true", help="Confirm the displayed first-time installation plan.")
    args = parser.parse_args()
    try:
        return install(args)
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Setup stopped: {exc}", file=sys.stderr)
        print("See https://github.com/VedrajSingh21/shruti-platform/blob/main/docs/QUICKSTART.md", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
