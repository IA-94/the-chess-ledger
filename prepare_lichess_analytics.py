import sys

import numpy as np
import pandas as pd

from common import (
    ANALYTICS_DIRECTORY,
    PROCESSED_DIRECTORY,
    REFERENCE_DIRECTORY,
    normalize_username,
    save_parquet,
)


PLAYER_ATTRIBUTES = {
    "player_rating": "rating",
    "player_inaccuracy": "analysis.inaccuracy",
    "player_mistake": "analysis.mistake",
    "player_blunder": "analysis.blunder",
    "player_acpl": "analysis.acpl",
    "player_accuracy": "analysis.accuracy",
    "player_accuracy_opening": "analysis.phases.opening",
    "player_accuracy_middlegame": "analysis.phases.middlegame",
    "player_accuracy_endgame": "analysis.phases.endgame",
    "player_rating_diff": "ratingDiff",
}
DRAW_STATUSES = ("draw", "stalemate", "outoftime", "timeout")


def _add_opening_classification(games, opening_dictionary):
    """Add dictionary attributes while keeping games with missing or unmatched codes."""
    if "eco_code" not in opening_dictionary.columns:
        raise ValueError("The opening dictionary is missing the eco_code column.")

    reference_codes = opening_dictionary["eco_code"].astype("string")
    if reference_codes.isna().any() or reference_codes.str.strip().eq("").any():
        raise ValueError("The opening dictionary contains missing or blank ECO codes.")
    if reference_codes.duplicated().any():
        raise ValueError("The opening dictionary contains duplicate ECO codes.")

    # Use the codes as join indexes so the original columns stay in the result.
    game_codes = games.reindex(columns=["opening.eco"])["opening.eco"].astype("string")
    return (
        games.set_index(game_codes)
        .join(
            opening_dictionary.set_index(reference_codes),
            how="left",
            validate="many_to_one",
        )
        .reset_index(drop=True)
    )


def prepare_analytics(games, username, opening_dictionary):
    """Return one analytical row per processed game using in-memory data."""
    username = normalize_username(username)
    if len(games) == 0:
        raise ValueError("No game records are available in the processed dataset.")

    required_columns = ("id", "createdAt", "status")
    missing_columns = [column for column in required_columns if column not in games]
    if missing_columns:
        raise ValueError(f"Missing required processed columns: {', '.join(missing_columns)}.")

    game_ids = games["id"]
    if not all(isinstance(game_id, str) and game_id.strip() for game_id in game_ids):
        raise ValueError("The processed dataset contains missing or invalid game IDs.")
    if game_ids.duplicated().any():
        raise ValueError("The processed dataset contains duplicate game IDs.")

    white_id_column = "players.white.user.id"
    black_id_column = "players.black.user.id"
    if white_id_column not in games and black_id_column not in games:
        raise ValueError("The processed dataset is missing both player user ID columns.")

    missing_values = pd.Series(index=games.index, dtype="float64")
    white_ids = games.get(white_id_column, missing_values).astype("string")
    black_ids = games.get(black_id_column, missing_values).astype("string")
    white_matches = white_ids.str.strip().str.lower().eq(username).fillna(False)
    black_matches = black_ids.str.strip().str.lower().eq(username).fillna(False)

    # Equal flags mean both players match or neither player matches.
    ambiguous_ids = game_ids[white_matches == black_matches]
    if not ambiguous_ids.empty:
        examples = ", ".join(ambiguous_ids.head(5))
        raise ValueError(
            f"Expected {username!r} on exactly one side in every game. "
            f"Found {len(ambiguous_ids)} ambiguous games. First game IDs: {examples}."
        )

    analytics = games.copy()
    analytics["player_color"] = "black"
    analytics.loc[white_matches, "player_color"] = "white"

    for player_column, attribute in PLAYER_ATTRIBUTES.items():
        white_values = games.get(f"players.white.{attribute}", missing_values)
        black_values = games.get(f"players.black.{attribute}", missing_values)
        analytics[player_column] = np.where(white_matches, white_values, black_values)

    analytics["player_rating_after"] = (
        analytics["player_rating"] + analytics["player_rating_diff"]
    )

    winner = games.get("winner", missing_values)
    wins = winner.eq(analytics["player_color"]).fillna(False)
    losses = winner.isin(("white", "black")) & ~wins
    draws = winner.isna() & games["status"].isin(DRAW_STATUSES)
    analytics["player_result"] = "unknown"
    analytics.loc[wins, "player_result"] = "win"
    analytics.loc[losses, "player_result"] = "loss"
    analytics.loc[draws, "player_result"] = "draw"

    analytics["game_datetime"] = pd.to_datetime(games["createdAt"], unit="ms", utc=True)
    analytics = _add_opening_classification(analytics, opening_dictionary)
    if len(analytics) != len(games):
        raise ValueError("Opening classification changed the number of game records.")
    if not analytics["id"].is_unique:
        raise ValueError("Opening classification produced duplicate game IDs.")
    return analytics


def prepare_player_analytics(username):
    username = normalize_username(username)
    processed_path = PROCESSED_DIRECTORY / username / "games.parquet"
    dictionary_path = REFERENCE_DIRECTORY / "eco_dictionary.csv"

    print(f"Reading processed games from {processed_path}", flush=True)
    try:
        games = pd.read_parquet(processed_path, engine="pyarrow")
    except Exception as error:
        raise ValueError(
            f"Could not read processed Parquet file at {processed_path}: {error}"
        ) from error

    print(f"Reading opening dictionary from {dictionary_path}", flush=True)
    try:
        opening_dictionary = pd.read_csv(dictionary_path, encoding="utf-8")
    except (OSError, ValueError) as error:
        raise ValueError(
            f"Could not read opening dictionary at {dictionary_path}: {error}"
        ) from error

    print("Preparing game-level analytics.", flush=True)
    analytics = prepare_analytics(games, username, opening_dictionary)

    print("Writing analytics Parquet file.", flush=True)
    output_path = ANALYTICS_DIRECTORY / username / "games.parquet"
    size_bytes = save_parquet(analytics, output_path)

    print("Analytics preparation completed successfully.")
    print(f"Username: {username}")
    print(f"Consolidated games: {len(analytics)}")
    print(f"Output columns: {len(analytics.columns)}")
    print(f"Unknown results: {analytics['player_result'].eq('unknown').sum()}")
    print(f"Output file size: {size_bytes} bytes")
    print(f"Output file: {output_path}")


def main():
    username = input("Lichess username: ")
    prepare_player_analytics(username)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nAnalytics preparation cancelled.")
    except (OSError, TypeError, ValueError) as error:
        sys.exit(f"Analytics preparation failed: {error}")
