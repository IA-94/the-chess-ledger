import json
import sys
from pathlib import Path

import pandas as pd

from common import PROCESSED_DIRECTORY, RAW_DIRECTORY, normalize_username, save_parquet


def read_registered_batches(player_directory):
    """Read the filenames and UTC timestamps of completed extraction batches."""
    if not player_directory.is_dir():
        raise ValueError(f"Raw data directory is missing: {player_directory}")

    metadata_path = player_directory / "metadata.json"
    try:
        with metadata_path.open(encoding="utf-8") as file:
            metadata = json.load(file)
    except (OSError, ValueError) as error:
        raise ValueError(
            f"Could not read extraction metadata at {metadata_path}: {error}"
        ) from error

    if not isinstance(metadata, dict) or not isinstance(metadata.get("runs"), list):
        raise ValueError(f"Expected a runs list in {metadata_path}.")

    batches = {}
    for run in metadata["runs"]:
        if not isinstance(run, dict) or "filename" not in run:
            raise ValueError(f"A run is missing its filename in {metadata_path}.")

        filename = run["filename"]
        if filename is None:
            continue
        if (
            not isinstance(filename, str)
            or Path(filename).name != filename
            or not filename.endswith(".ndjson")
        ):
            raise ValueError(f"Invalid NDJSON filename in {metadata_path}: {filename!r}")

        extracted_at = run.get("extracted_at")
        if not isinstance(extracted_at, str):
            raise ValueError(f"Missing or invalid extracted_at for {filename} in {metadata_path}.")
        try:
            timestamp = pd.to_datetime(extracted_at, format="ISO8601", utc=True)
        except ValueError as error:
            raise ValueError(f"Invalid extracted_at for {filename} in {metadata_path}.") from error
        if pd.isna(timestamp):
            raise ValueError(f"Invalid extracted_at for {filename} in {metadata_path}.")

        batches[filename] = timestamp

    return batches


def load_games(player_directory, batches):
    """Load registered batches and attach the timestamp from each extraction run."""
    for file_path in sorted(player_directory.glob("*.ndjson")):
        if file_path.name not in batches and file_path.is_file():
            print(f"Ignoring unregistered NDJSON file: {file_path.name}")

    frames = []
    for filename, extracted_at in batches.items():
        file_path = player_directory / filename
        print(f"Reading {filename}", flush=True)
        try:
            batch = pd.read_json(file_path, lines=True, dtype=False)
        except FileNotFoundError as error:
            raise ValueError(f"Registered NDJSON file is missing: {file_path}") from error
        except (OSError, TypeError, ValueError) as error:
            raise ValueError(f"Could not read registered NDJSON file {file_path}: {error}") from error

        if len(batch) == 0:
            continue
        if "id" not in batch.columns or not all(
            isinstance(game_id, str) and game_id.strip() for game_id in batch["id"]
        ):
            raise ValueError(f"Missing or invalid game ID in {file_path}.")

        batch["extracted_at"] = extracted_at
        frames.append(batch)

    if not frames:
        raise ValueError(f"No game records are available in {player_directory}.")

    return pd.concat(frames, ignore_index=True)


def transform_games(raw_games):
    """Flatten dictionaries and keep the latest extraction of each game."""
    games = pd.json_normalize(raw_games.to_dict(orient="records"))
    games = (
        games.sort_values("extracted_at", ascending=False, kind="stable")
        .drop_duplicates(subset="id")
        .reset_index(drop=True)
    )

    empty_parent_columns = [
        column
        for column in ("opening", "arenaTour", "clock")
        if column in games.columns and games[column].isna().all()
    ]
    return games.drop(columns=empty_parent_columns)


def consolidate_games(username):
    username = normalize_username(username)
    player_directory = RAW_DIRECTORY / username

    print("Reading extraction metadata.", flush=True)
    batches = read_registered_batches(player_directory)
    print("Loading registered batches.", flush=True)
    raw_games = load_games(player_directory, batches)
    print("Flattening records and removing duplicates.", flush=True)
    games = transform_games(raw_games)

    print("Writing Parquet file.", flush=True)
    output_path = PROCESSED_DIRECTORY / username / "games.parquet"
    size_bytes = save_parquet(games, output_path)

    print("Transformation completed successfully.")
    print(f"Username: {username}")
    print(f"Input files: {len(batches)}")
    print(f"Raw records: {len(raw_games)}")
    print(f"Duplicate records removed: {len(raw_games) - len(games)}")
    print(f"Consolidated games: {len(games)}")
    print(f"Output columns: {len(games.columns)}")
    print(f"Output file size: {size_bytes} bytes")
    print(f"Output file: {output_path}")


def main():
    username = input("Lichess username: ")
    consolidate_games(username)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nTransformation cancelled.")
    except (OSError, ValueError) as error:
        sys.exit(f"Transformation failed: {error}")
