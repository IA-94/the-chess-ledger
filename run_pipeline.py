"""Refresh one player's dashboard data and offer a local preview."""
import sys

import requests

from common import REFERENCE_DIRECTORY
from extract_lichess_games import extract_games, prompt_for_options
from transform_lichess_games import consolidate_games
from prepare_lichess_analytics import prepare_player_analytics
from publish_lichess_data import publish_player
from start_server import start_server


def main():
    if not (REFERENCE_DIRECTORY / "eco_dictionary.csv").is_file():
        raise ValueError(
            "Missing reference/eco_dictionary.csv. See 'Opening lookup (automatic)' "
            "under '1. Set up the project' in README.md."
        )

    username, overlap_hours = prompt_for_options()

    print("\n[1/4] Extracting games", flush=True)
    extract_games(username, overlap_hours)

    print("\n[2/4] Consolidating game history", flush=True)
    consolidate_games(username)

    print("\n[3/4] Preparing analytics", flush=True)
    prepare_player_analytics(username)

    print("\n[4/4] Exporting local website data", flush=True)
    publish_player(username)

    print(f"\nPipeline completed for {username}.")

    try:
        while True:
            answer = input("Would you like to open the dashboard? [Y/n]: ").strip().lower()
            if answer in ("", "y"):
                start_server()
                return
            if answer == "n":
                return
            print("Please enter Y or N.")
    except (EOFError, KeyboardInterrupt):
        print("\nDashboard preview skipped.")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nPipeline cancelled.")
    except (OSError, TypeError, ValueError, OverflowError, requests.RequestException) as error:
        sys.exit(f"Pipeline stopped: {error}")
