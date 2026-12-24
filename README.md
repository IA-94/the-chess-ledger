# The Chess Ledger

**A chess dashboard for deciding what to practice next.** Explore a player's
finished Lichess games by opening, color, time control and date. Compare results
with move quality to see where a closer look at the games might help.

I built this project to analyze my own games, identify what to work on
and make the most of my practice time.

The project implements an end-to-end data pipeline, from incremental
API extraction and historical data consolidation to analytical data
modeling and interactive visualization. It separates data processing
from presentation, allowing the dashboard to be hosted as a static
website without a backend application or database server.

## Try an investigation

1. Choose a category such as Blitz and select **Last three months**.
2. In **Opening explorer**, sort by games played. Look at the win rate for
   a frequently played family, then select its name or bar.
3. Compare the variation breakdown and the opening, middlegame and endgame
   accuracy figures. Check how many games contributed to each mean.
4. Select **Clear family** to return to the broader comparison.

## Technology stack

| Layer | Technologies |
|---|---|
| Data acquisition | Python, Requests, Lichess REST API |
| Data transformation | pandas, NumPy |
| Data storage | NDJSON, Apache Parquet, PyArrow |
| Exploratory analysis | Jupyter, Matplotlib, Seaborn |
| Data publication | JSON |
| Interactive visualization | HTML, CSS, JavaScript, SVG |

## How it works

The Python pipeline prepares static files. The browser calculates the metrics
for each selection. Visitors can switch between published players without
calling Lichess or running Python on the host.

| Stage | Entry point | What it does |
|---|---|---|
| Extract | [extract_lichess_games.py](extract_lichess_games.py) | Streams finished games into dated NDJSON batches and records each successful request in metadata. |
| Consolidate | [transform_lichess_games.py](transform_lichess_games.py) | Flattens nested objects and keeps the most recently extracted version of each game in Parquet. |
| Analyze | [prepare_lichess_analytics.py](prepare_lichess_analytics.py) | Selects the player's side, classifies outcomes, calculates post-game ratings and joins opening families. |
| Export | [publish_lichess_data.py](publish_lichess_data.py) | Writes 24 selected fields per game and updates the local player index. |
| Explore | [website/](website/) | Renders a responsive dashboard with HTML, CSS, JavaScript and SVG. |

## Run locally

### Prerequisites

- Python 3.14.8 on Windows is the tested environment.
- Git
- Internet access for dependency installation, opening reference
  retrieval and game extraction

Run the following commands from the repository root. No game exports
are bundled with the repository. Runtime dependencies are pinned in
[requirements.txt](requirements.txt).

### 1. Set up the project

**Windows PowerShell**

```powershell
python .\setup_local.py
```

**macOS and Linux**

```sh
python3 ./setup_local.py
```

[The setup script](setup_local.py) creates or reuses the project’s
`.venv`, installs the runtime packages, checks dependencies and imports,
and builds the local opening dictionary. The pipeline commands below call
the virtual environment's Python directly.

#### Opening lookup (automatic)

On first use, the script temporarily clones the
[Lichess chess-openings dataset](https://github.com/lichess-org/chess-openings)
(CC0), prints its Git commit ID and runs [the dictionary builder](reference/build_dictionary.py).
Keep the ID if you need to reproduce the same lookup. The temporary checkout
is removed automatically. Later runs reuse `reference/eco_dictionary.csv`
after checking its columns and entries. If setup reports an invalid lookup,
move it aside and rerun setup to generate a new one.

One ECO code can describe several families. The helper takes the name before
the first colon and chooses the most frequent family among the reference
entries for that code, breaking ties alphabetically. This is a grouping
convention. The detailed name comes directly from each game. Games
without a matching code stay in overall results.

### 2. Prepare one player

**One command.** Run [the pipeline](run_pipeline.py) to extract, consolidate,
prepare analytics and export the local dashboard data for one player.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe .\run_pipeline.py
```

**macOS and Linux**

```sh
./.venv/bin/python ./run_pipeline.py
```

Enter the username once. Press Enter for a 24-hour overlap, enter a whole
number of hours, or type `full` to request the entire history. The runner
stops at the first error. Earlier successful stages keep their outputs.
Run only one pipeline refresh at a time per player.

After all four stages succeed, the pipeline asks
`Would you like to open the dashboard? [Y/n]:`. Press Enter or type `Y` to
start the local server and open the browser. Type `N` to finish. Press
Ctrl+C to stop the server. A preview startup error leaves the completed
export available and the pipeline exits successfully.

**Individual stages.** To run a single step or resume after fixing an error,
use the relevant script below with your platform's virtual environment
Python. Each asks for the same player's username.

```powershell
.\.venv\Scripts\python.exe .\extract_lichess_games.py
.\.venv\Scripts\python.exe .\transform_lichess_games.py
.\.venv\Scripts\python.exe .\prepare_lichess_analytics.py
.\.venv\Scripts\python.exe .\publish_lichess_data.py
```

The first request retrieves finished game history. Later requests overlap
the previous checkpoint by 24 hours by default. A long game can start before
the window and finish after the previous extraction. Choose a longer overlap
or enter `full` to recover older games or pick up later engine analyses.
Full refreshes append a batch and preserve older raw records.

#### Recover an interrupted extraction

The extractor uses `data/raw/<username>/metadata.json.part` as a lock while
it runs. A forced stop can leave this file behind. If an extraction for that
player might still be running, leave the files in place. Once you have
confirmed that no extraction for the player is running, move aside any stale
`metadata.json.part` that blocks a retry.

Timestamped `.ndjson.part` files are unfinished downloads and consolidation
skips them. Keep `metadata.json` and completed `.ndjson` batches in place.
Retry for the same player to resume from the last successful checkpoint if
one exists. Consolidation skips completed batches without a metadata entry.
Use `full` to retrieve games outside the retry window.

### Preview already exported data

Previewing dashboard data requires a successful export for at least one
player. After [preparing a player](#2-prepare-one-player), you can run
[the preview server](start_server.py) directly with your regular Python
installation. It uses the standard library.

**Windows PowerShell**

```powershell
python .\start_server.py
```

**macOS and Linux**

```sh
python3 ./start_server.py
```

From another directory, pass the absolute path to `start_server.py`.
The server listens at `http://127.0.0.1:8000/`. If the browser cannot open
automatically, visit that address manually. Press Ctrl+C in the terminal
to stop the server. To add another player, repeat [step 2](#2-prepare-one-player).

## Reading the numbers

- **Win rate** divides wins by wins, losses and draws combined. Unknown
  outcomes count toward game totals only.
- **Last rating** uses the latest matching rated game's pre-game rating
  plus its rating change. A missing change leaves the value unavailable.
  Choose one rating category to see its timeline.
- **Analysis coverage** counts games with overall accuracy. Each quality
  metric excludes missing values and reports its own sample size. Average
  centipawn loss is averaged across games, with equal weight per game.
- **Dates** use UTC game creation time. Quick periods end on the latest
  game in the selected player's published dataset.

## Data and development notes

The [Lichess API](https://lichess.org/api#tag/games/GET/api/games/user/{username})
provides the game records. The export command writes local files only.
Review every file under `website/` before hosting. Anyone who can access
the site can download the JSON, and game IDs can identify public games.
Keep the repository root, notebooks and private data outside the web root.

The [notebooks](notebooks/) record the experiments behind each stage.
Install `requirements-notebooks.txt` for the optional Jupyter environment
and run from the notebooks directory. Review the example username and
paths first. Some experiments expect a particular data snapshot, multiple
extraction batches, specific categories, or previously generated pipeline
outputs. The notebooks use exploratory assumptions that can differ from the
current pipeline, so a fresh run may produce different results.

[Development notes](DESIGN.md) document the original requirements and
snapshot checks. The project was developed with AI-assisted coding and
manual comparisons against notebook results.

## License

The Chess Ledger is released under the [MIT License](LICENSE).

Copyright (c) 2026 Ignacio Pérez.

This license applies to the project's original source code and associated
documentation. Third-party dependencies, external datasets, Lichess game
records and opening reference data remain subject to their respective
licenses and terms of use.