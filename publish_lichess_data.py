import json
import math
import sys
from contextlib import contextmanager
from datetime import datetime
from numbers import Real
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

from common import ANALYTICS_DIRECTORY, WEBSITE_DATA_DIRECTORY, normalize_username


PUBLIC_FIELD_TYPES = {
    "id": str,
    "game_datetime": datetime,
    "rated": bool,
    "variant": str,
    "speed": str,
    "perf": str,
    "clock_initial": int,
    "clock_increment": int,
    "player_color": str,
    "player_rating": int,
    "player_rating_diff": int,
    "player_rating_after": int,
    "player_result": str,
    "opening_eco": str,
    "opening_family": str,
    "opening_name": str,
    "player_accuracy": float,
    "player_accuracy_opening": float,
    "player_accuracy_middlegame": float,
    "player_accuracy_endgame": float,
    "player_acpl": int,
    "player_inaccuracy": int,
    "player_mistake": int,
    "player_blunder": int,
}
SOURCE_NAMES = {
    "clock_initial": "clock.initial",
    "clock_increment": "clock.increment",
    "opening_eco": "opening.eco",
    "opening_name": "opening.name",
}
OPTIONAL_FIELDS = {
    "clock_initial",
    "clock_increment",
    "opening_eco",
    "opening_family",
    "opening_name",
    "player_accuracy",
    "player_accuracy_opening",
    "player_accuracy_middlegame",
    "player_accuracy_endgame",
    "player_acpl",
    "player_inaccuracy",
    "player_mistake",
    "player_blunder",
}


def _format_dates(values):
    if values.isna().any():
        raise ValueError("game_datetime contains a missing game date.")
    if not all(isinstance(value, (str, datetime, np.datetime64)) for value in values):
        raise ValueError("game_datetime must contain valid dates for every game.")
    try:
        dates = pd.to_datetime(values, format="ISO8601", utc=True)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("game_datetime contains an invalid game date.") from error
    if dates.isna().any():
        raise ValueError("game_datetime contains an invalid game date.")
    return dates


def _format_numbers(values, field_type):
    for value in values.dropna():
        if (
            isinstance(value, (bool, np.bool_))
            or not isinstance(value, Real)
            or not math.isfinite(value)
        ):
            raise ValueError(f"{values.name} must contain finite numbers or nulls.")
        if field_type is int:
            integer = int(value)
            if value != integer or not -(2**63) <= integer < 2**63:
                raise ValueError(f"{values.name} must contain 64-bit integers or nulls.")
    dtype = "Int64" if field_type is int else "Float64"
    return values.astype(dtype)


def prepare_publication(games):
    """Select and format the public fields for every analytical game."""
    if len(games) == 0:
        raise ValueError("No games are available to publish.")
    if "player_rating_diff" not in games or "player_rating_after" not in games:
        raise ValueError("Rating fields are missing. Rerun Stage 3 with prepare_lichess_analytics.py.")

    fields_by_source = {SOURCE_NAMES.get(field, field): field for field in PUBLIC_FIELD_TYPES}
    missing_columns = [
        source
        for source, field in fields_by_source.items()
        if source not in games and field not in OPTIONAL_FIELDS
    ]
    if missing_columns:
        raise ValueError(f"Missing required analytics columns: {', '.join(missing_columns)}.")

    publication = games.reindex(columns=list(fields_by_source)).rename(columns=fields_by_source)
    game_ids = publication["id"]
    if not all(isinstance(game_id, str) and game_id.strip() for game_id in game_ids):
        raise ValueError("The analytics dataset contains missing or invalid game IDs.")
    if game_ids.duplicated().any():
        raise ValueError("The analytics dataset contains duplicate game IDs.")

    publication["game_datetime"] = _format_dates(publication["game_datetime"])
    for field in ("rated", "perf", "player_color", "player_result"):
        if publication[field].isna().any():
            raise ValueError(f"{field} must not contain nulls.")

    for field, field_type in PUBLIC_FIELD_TYPES.items():
        if field in ("id", "game_datetime"):
            continue
        values = publication[field]
        if field_type in (int, float):
            publication[field] = _format_numbers(values, field_type)
        else:
            expected_type = (bool, np.bool_) if field_type is bool else str
            if not all(isinstance(value, expected_type) for value in values.dropna()):
                raise ValueError(f"{field} contains a value of the wrong type.")

    if not publication["player_color"].isin(("white", "black")).all():
        raise ValueError("player_color must be white or black.")
    if not publication["player_result"].isin(("win", "loss", "draw", "unknown")).all():
        raise ValueError("player_result must be win, loss, draw or unknown.")
    return publication


def _reject_json_constant(value):
    raise ValueError(f"JSON contains the invalid numeric constant {value}.")


def _unique_json_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON contains duplicate object keys.")
    return result


def _read_json(path):
    with path.open(encoding="utf-8") as file:
        return json.load(
            file, parse_constant=_reject_json_constant, object_pairs_hook=_unique_json_object
        )


def _read_players(index_path):
    try:
        index = _read_json(index_path)
        if not isinstance(index, dict) or index.keys() != {"players"}:
            raise ValueError("Expected an object with a single players key.")
        players = index["players"]
        if not isinstance(players, list):
            raise ValueError("Expected players to be a list.")
        for name in players:
            if not isinstance(name, str) or name != normalize_username(name):
                raise ValueError("Player names must be normalized usernames.")
        if len(players) != len(set(players)):
            raise ValueError("The player index contains duplicate usernames.")
        return players
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise ValueError(f"Invalid player index at {index_path}: {error}") from error


def _check_staged_games(path, source_ids):
    records = _read_json(path)
    if not isinstance(records, list) or len(records) != len(source_ids):
        raise ValueError("Staged game JSON has an unexpected structure or game count.")
    if not all(
        isinstance(record, dict)
        and record.keys() == PUBLIC_FIELD_TYPES.keys()
        and isinstance(record["id"], str)
        for record in records
    ):
        raise ValueError("Staged game JSON does not match the public field list.")
    if {record["id"] for record in records} != set(source_ids):
        raise ValueError("Staged game JSON does not match the source game IDs.")


@contextmanager
def _staged_path(destination):
    """Reserve a temporary file beside its destination and clean it up on exit."""
    with NamedTemporaryFile(
        dir=destination.parent, prefix=f".{destination.name}-", suffix=".part", delete=False
    ) as file:
        path = Path(file.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


@contextmanager
def _lock_player_index(index_path):
    """Keep two publishers from overwriting each other's index updates."""
    lock_path = index_path.with_name(".players.lock")
    try:
        lock_path.touch(exist_ok=False)
    except FileExistsError as error:
        raise ValueError(
            f"Publication is locked by {lock_path}. Wait for the other publisher to finish. "
            "If a previous run was interrupted and no publisher is running, remove the lock file."
        ) from error
    try:
        yield
    finally:
        lock_path.unlink()


def _save_publication(publication, username, game_path, index_path):
    index_path.parent.mkdir(parents=True, exist_ok=True)
    with _lock_player_index(index_path):
        players = _read_players(index_path)
        updated_players = sorted(set(players) | {username})
        game_path.parent.mkdir(parents=True, exist_ok=True)

        with _staged_path(game_path) as staged_games, _staged_path(index_path) as staged_index:
            publication.to_json(
                staged_games,
                orient="records",
                date_format="iso",
                date_unit="ms",
                double_precision=15,
                force_ascii=False,
            )
            staged_index.write_text(
                json.dumps({"players": updated_players}, separators=(",", ":"), allow_nan=False),
                encoding="utf-8",
            )
            _check_staged_games(staged_games, publication["id"])
            if _read_players(staged_index) != updated_players:
                raise ValueError("Staged player index does not match the selected players.")

            size_bytes = staged_games.stat().st_size
            staged_games.replace(game_path)
            if updated_players != players:
                try:
                    staged_index.replace(index_path)
                except (OSError, KeyboardInterrupt) as error:
                    raise ValueError(
                        f"Wrote game JSON to {game_path}. Could not complete the index update "
                        f"at {index_path}. Rerun publication for {username}. {error}"
                    ) from error
    return size_bytes


def publish_player(username):
    username = normalize_username(username)
    analytics_path = ANALYTICS_DIRECTORY / username / "games.parquet"
    game_path = WEBSITE_DATA_DIRECTORY / "games" / f"{username}.json"
    index_path = WEBSITE_DATA_DIRECTORY / "players.json"

    print(f"Reading analytics from {analytics_path}", flush=True)
    try:
        games = pd.read_parquet(analytics_path, engine="pyarrow")
    except (OSError, ValueError) as error:
        raise ValueError(f"Could not read analytics Parquet at {analytics_path}: {error}") from error

    publication = prepare_publication(games)
    print("Validating and writing local website data.", flush=True)
    size_bytes = _save_publication(publication, username, game_path, index_path)

    print("Local publication completed successfully.")
    print(f"Username: {username}")
    print(f"Games: {len(publication)}")
    print(f"Fields per game: {len(publication.columns)}")
    print(f"Game file size: {size_bytes} bytes")
    print(f"Game file: {game_path}")
    print(f"Player index: {index_path}")


def main():
    username = input("Lichess username to publish: ")
    publish_player(username)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nLocal publication cancelled.")
    except (OSError, TypeError, ValueError, OverflowError) as error:
        sys.exit(f"Local publication failed: {error}")
