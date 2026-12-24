import re
from pathlib import Path
from tempfile import NamedTemporaryFile


PROJECT_ROOT = Path(__file__).resolve().parent
RAW_DIRECTORY = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIRECTORY = PROJECT_ROOT / "data" / "processed"
ANALYTICS_DIRECTORY = PROJECT_ROOT / "data" / "analytics"
REFERENCE_DIRECTORY = PROJECT_ROOT / "reference"
WEBSITE_DATA_DIRECTORY = PROJECT_ROOT / "website" / "data"


def normalize_username(username):
    """Normalize a Lichess username and check that it is safe as a folder name."""
    username = username.strip().lower()
    reserved_name = re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", username)
    if not re.fullmatch(r"[a-z0-9_-]+", username) or reserved_name:
        raise ValueError("Enter a username that is safe to use as a folder name.")
    return username


def save_parquet(games, output_path):
    """Replace the existing output only after the new Parquet file is written."""
    temporary_path = None
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            dir=output_path.parent, prefix="games-", suffix=".parquet.part", delete=False
        ) as file:
            temporary_path = Path(file.name)

        games.to_parquet(temporary_path, engine="pyarrow", index=False)
        size_bytes = temporary_path.stat().st_size
        temporary_path.replace(output_path)
        temporary_path = None
    except Exception as error:
        raise ValueError(f"Could not save Parquet file at {output_path}: {error}") from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)

    return size_bytes
