"""Prepare a local Chess Ledger installation without activating a shell."""
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from reference.build_dictionary import validate_dictionary

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
OPENINGS = "https://github.com/lichess-org/chess-openings.git"


def run(*command):
    subprocess.run(command, cwd=ROOT, check=True)


def prepare_environment():
    if not ENV.exists():
        print("Creating .venv", flush=True)
        run(sys.executable, "-m", "venv", ENV)
    elif not PYTHON.is_file() or not (ENV / "pyvenv.cfg").is_file():
        raise ValueError("Incomplete .venv. Move it aside and rerun setup.")
    else:
        print("Reusing .venv", flush=True)

    # Explicit interpreter paths keep pip inside this project's environment.
    run(PYTHON, "-m", "pip", "install", "-r", "requirements.txt")
    run(PYTHON, "-m", "pip", "check")
    run(PYTHON, "-c", "import numpy, pandas, pyarrow, requests")


def prepare_openings():
    lookup = ROOT / "reference" / "eco_dictionary.csv"
    if lookup.exists() or lookup.is_symlink():
        try:
            validate_dictionary(lookup)
        except (OSError, ValueError) as error:
            raise ValueError(f"Invalid opening lookup at {lookup}. {error} Move it aside and rerun setup.") from error
        print(f"Keeping existing lookup at {lookup}")
        return

    print("Preparing the Lichess ECO dictionary. Source commit follows.", flush=True)
    with TemporaryDirectory(prefix="ledger-openings-") as directory:
        run("git", "clone", "--depth", "1", OPENINGS, directory)
        run("git", "-C", directory, "rev-parse", "HEAD")
        run(PYTHON, ROOT / "reference" / "build_dictionary.py", directory)


if __name__ == "__main__":
    try:
        prepare_environment()
        prepare_openings()
    except KeyboardInterrupt:
        sys.exit("Setup cancelled.")
    except subprocess.CalledProcessError as error:
        sys.exit(f"Setup failed with exit code {error.returncode}. See the message above.")
    except (OSError, ValueError) as error:
        sys.exit(f"Setup failed: {error}")

    print("Setup complete. From the project root, run:")
    print(PYTHON.relative_to(ROOT), "run_pipeline.py")
