import json
import sys
from datetime import datetime, timezone
from time import monotonic, time_ns

import requests

from common import RAW_DIRECTORY, normalize_username


MINIMUM_SINCE_MS = 1_356_998_400_070  # Minimum since value for the Lichess export endpoint.
MILLISECONDS_PER_HOUR = 3_600_000

HEADERS = {
    "Accept": "application/x-ndjson",
    "User-Agent": "ChessAnalytics/0.1.0",
}
GAME_OPTIONS = {
    "finished": "true",
    "ongoing": "false",
    "sort": "dateDesc",
    "moves": "true",
    "pgnInJson": "true",
    "tags": "true",
    "clocks": "true",
    "evals": "true",
    "accuracy": "true",
    "opening": "true",
    "division": "true",
    "literate": "true",
    "lastFen": "true",
}


def prompt_for_options():
    '''Username from which retrieve the data, and time overlap to refresh current files.'''
    username = normalize_username(input("Lichess username: "))

    overlap = input("Overlap in whole hours [24], or 'full': ").strip().lower()
    if overlap == "full":
        return username, None
    if not overlap:
        return username, 24
    if not overlap.isdecimal():
        raise ValueError("Enter a nonnegative whole number of hours or 'full'.")

    return username, int(overlap)


def read_metadata(metadata_path, username):
    '''Read the current available data for the username.'''
    try:
        with metadata_path.open(encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
    except FileNotFoundError:
        return {"username": username, "last_successful_until": None, "runs": []}
    except (OSError, ValueError) as error:
        raise ValueError(f"Could not read {metadata_path}: {error}") from error

    if not isinstance(metadata, dict) or metadata.get("username") != username:
        raise ValueError(f"Invalid username or metadata format in {metadata_path}.")

    last_successful_until = metadata.get("last_successful_until")
    if type(last_successful_until) is not int or last_successful_until <= 0:
        raise ValueError(f"Invalid last_successful_until in {metadata_path}.")
    if not isinstance(metadata.get("runs"), list):
        raise ValueError(f"Missing or invalid runs list in {metadata_path}.")

    return metadata


def count_games(file_path):
    '''Validates and counts a single downloaded batch.'''
    games_count = 0
    with file_path.open("rb") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                game = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                raise ValueError(
                    f"Invalid JSON on NDJSON line {line_number}: {error}"
                ) from error

            game_id = game.get("id") if isinstance(game, dict) else None
            if not isinstance(game_id, str) or not game_id.strip():
                raise ValueError(
                    f"Expected a game object with an ID on NDJSON line {line_number}."
                )
            games_count += 1

    return games_count


def download_games(username, player_directory, since):
    '''Incremental data ingestion.'''
    url = f"https://lichess.org/api/games/user/{username}"
    params = GAME_OPTIONS.copy()
    if since is not None:
        params["since"] = since

    partial_path = None
    try:
        print("Connecting to Lichess.", flush=True)
        until = time_ns() // 1_000_000
        params["until"] = until
        with requests.get(
            url, headers=HEADERS, params=params, stream=True, timeout=(10, 60)
        ) as response:
            if response.status_code == 429:
                raise ValueError(
                    "Lichess returned HTTP 429. Wait at least one minute before trying again."
                )
            if not 200 <= response.status_code < 300:
                raise ValueError(f"Lichess returned HTTP {response.status_code}.")

            content_type_header = response.headers.get("Content-Type", "")
            content_type = content_type_header.split(";", 1)[0].strip().lower()
            if content_type != "application/x-ndjson":
                raise ValueError(
                    f"Expected an NDJSON response. Received {content_type or 'no Content-Type'}."
                )

            extracted_at = datetime.fromtimestamp(until / 1000, tz=timezone.utc)
            timestamp = f"{extracted_at:%Y-%m-%dT%H%M%S}.{until % 1000:03d}Z"
            batch_path = player_directory / f"{timestamp}.ndjson"
            temporary_path = batch_path.with_suffix(".ndjson.part")
            with temporary_path.open("xb") as file:
                partial_path = temporary_path
                downloaded_bytes = 0
                print("Downloading games... 0.00 MB", end="", flush=True)
                last_progress_update = monotonic()
                try:
                    for chunk in response.iter_content(chunk_size=64 * 1024):
                        file.write(chunk)
                        downloaded_bytes += len(chunk)
                        now = monotonic()
                        if now - last_progress_update >= 1:
                            print(
                                f"\rDownloading games... {downloaded_bytes / 1_000_000:.2f} MB",
                                end="",
                                flush=True,
                            )
                            last_progress_update = now
                finally:
                    print(f"\rDownloading games... {downloaded_bytes / 1_000_000:.2f} MB", flush=True)

        print("Validating downloaded records.", flush=True)
        games_count = count_games(partial_path)
        size_bytes = partial_path.stat().st_size
        filename = None
        if games_count:
            if batch_path.exists():
                raise FileExistsError(f"Raw batch already exists: {batch_path}")
            partial_path.rename(batch_path)
            partial_path = None
            filename = batch_path.name

        extracted_at_utc = extracted_at.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return {
            "extracted_at": extracted_at_utc,
            "since": since,
            "until": until,
            "filename": filename,
            "games_count": games_count,
            "size_bytes": size_bytes,
        }
    finally:
        if partial_path is not None:
            partial_path.unlink(missing_ok=True)


def extract_games(username, overlap_hours):
    username = normalize_username(username)
    player_directory = RAW_DIRECTORY / username
    player_directory.mkdir(parents=True, exist_ok=True)
    metadata_path = player_directory / "metadata.json"
    pending_metadata_path = player_directory / "metadata.json.part"

    # Exclusive creation keeps two runs from updating the same checkpoint at once.
    try:
        pending_metadata_file = pending_metadata_path.open("x", encoding="utf-8")
    except FileExistsError as error:
        raise ValueError(
            "A run is active or was interrupted. "
            f"Found a pending metadata file at {pending_metadata_path}."
        ) from error

    try:
        with pending_metadata_file:
            metadata = read_metadata(metadata_path, username)
            previous_until = metadata["last_successful_until"]
            since = None
            if previous_until is not None and overlap_hours is not None:
                since = previous_until - overlap_hours * MILLISECONDS_PER_HOUR
                if since < MINIMUM_SINCE_MS:
                    since = None

            run = download_games(username, player_directory, since)
            print("Updating metadata.", flush=True)
            metadata["last_successful_until"] = run["until"]
            metadata["runs"].append(run)
            json.dump(metadata, pending_metadata_file, indent=2)
            pending_metadata_file.write("\n")

        # Replace the old checkpoint only after the download and metadata write succeed.
        pending_metadata_path.replace(metadata_path)
    except BaseException:
        pending_metadata_path.unlink(missing_ok=True)
        raise

    since_label = run["since"] if run["since"] is not None else "omitted"
    print(f"Request window (UTC Unix milliseconds): since={since_label}, until={run['until']}")
    print(f"Games: {run['games_count']} | Bytes: {run['size_bytes']}")
    if run["filename"] is not None:
        print(f"Output: {player_directory / run['filename']}")
    print("Extraction completed successfully.")


def main():
    username, overlap_hours = prompt_for_options()
    extract_games(username, overlap_hours)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nExtraction cancelled.")
    except (OSError, ValueError, requests.RequestException) as error:
        sys.exit(f"Extraction failed: {error}")
