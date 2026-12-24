# The Chess Ledger — Design and Development Record

## Purpose

This document preserves the milestone-based technical specifications
used during the development of The Chess Ledger, originally named
Lichess Analytics.

It records the requirements, architectural decisions, implementation
constraints and validation criteria that guided the project from
initial API experimentation to an interactive analytical dashboard.

It serves as a historical development record. For current installation
and execution instructions, see the [README](README.md).

## Development methodology

This project was developed as a personal learning and portfolio
initiative, using an iterative, human-led and extensively AI-assisted
development workflow.

AI assistance was used throughout the project, including technical
discussions, architectural exploration, requirements refinement,
code generation, debugging and documentation. ChatGPT and Codex
were used as collaborative development tools.

My responsibilities included defining the project's objectives,
establishing priorities and scope, conducting exploratory analysis,
evaluating proposed solutions, executing the implementation locally,
reviewing outputs and validating the resulting analytical products.

The project also served as an opportunity to develop practical
experience in directing and supervising AI-assisted software
development while strengthening my understanding of the underlying
technologies.

The specifications below were themselves developed with AI assistance
and were used to communicate implementation requirements, establish
constraints and define acceptance criteria.

## Development approach

The project followed an incremental development process:

1. Define the objective and scope of each milestone.
2. Explore the relevant data and technical alternatives.
3. Develop experimental implementations in Jupyter notebooks
   where applicable.
4. Establish functional requirements, constraints and validation
   criteria.
5. Generate and refine operational code with AI assistance.
6. Execute and validate the implementation locally.
7. Review the results and determine the next development milestone.

For the data processing stages, experimental notebook outputs served
as reference implementations for manual comparisons with the
operational scripts.

Validation focused primarily on data integrity, consistency of
analytical results and functional behavior. Comprehensive automated
test coverage was outside the scope of this iteration.

## Changes since the original specifications

Several implementation decisions evolved during development and
preparation of the public repository.

- **Environment setup:** `setup_local.py` automates virtual environment
  creation, runtime dependency installation and opening dictionary
  generation.

- **Opening classification:** The public edition generates its opening
  dictionary from the [Lichess chess-openings dataset](https://github.com/lichess-org/chess-openings),
  released under CC0, using a deterministic grouping convention.

- **Pipeline orchestration:** `run_pipeline.py` executes the four
  operational stages sequentially while preserving their independent
  execution capabilities.

- **Local preview:** `start_server.py` provides a Python-based local
  HTTP server. The pipeline optionally launches it after successful
  data publication.

- **Dashboard interaction:** The final interface incorporates date
  shortcuts and integrates opening performance bars into the opening
  explorer. Some originally proposed rating displays were subsequently
  removed.

These additions supersede earlier milestone-specific restrictions
where applicable.

## Interpreting the historical specifications

The following sections retain the original requirement-oriented
writing style, including implementation instructions, personal
references, scope restrictions and manual validation procedures.

Scope restrictions apply to their respective development milestones
and do not necessarily describe the final application.

Numerical validation examples refer to historical dataset snapshots
and the opening dictionary used during the original experiments.
Some comparisons require multiple extraction batches, specific game
categories, or notebook and operational outputs from the same snapshot.
The notebooks can use assumptions that differ from the current pipeline.
Results from a fresh extraction may differ from the historical examples.

The public repository does not include those historical game datasets.

---

## Original development specifications

### Milestone 1 — Local raw extraction

#### Inputs

Use simple console prompts. Ask for a username, trim whitespace and normalize to lowercase. Reject empty names and unsafe path components. Ask for an overlap in whole hours (Enter = 24, zero allowed, reject negatives) or the word `full` for a complete refresh. Process one player at a time.

#### Extraction window

1. Read that player's metadata.json. Capture the current UTC Unix time in milliseconds once, immediately before requesting games. Call it `until`.
2. On first use or a full refresh, omit `since`. Otherwise set `since = last_successful_until - overlap_hours * 3_600_000`. For an overlap reaching before the API's supported history, omit `since`. If existing metadata is unreadable, stop and report it.
3. Request `GET https://lichess.org/api/games/user/{username}` with `until` and the applicable `since`. The notebook observed inclusive since and exclusive until on createdAt. Using the previous successful upper bound covers the gap between runs.
4. Use the notebook's headers `Accept: application/x-ndjson` and `User-Agent: ChessAnalytics/0.1.0`. Set finished=true, ongoing=false and sort=dateDesc. Enable moves, pgnInJson, tags, clocks, evals, accuracy, opening, division, literate and lastFen. Omit max and all other game filters.

#### Storage and progress

- Use requests with streaming and a timeout. Check HTTP success and NDJSON content type. Write iter_content() bytes to a new UTC-timestamped .ndjson.part file under `data/raw/<username>/`. Preserve the decoded response body, including line endings. Never reserialize or filter records.
- After the transfer, read nonblank lines one at a time. Check each is a JSON object with a game ID and count records. Finalize a nonempty batch by removing the .part suffix without overwriting existing data. For a successful empty response, remove the empty temporary file and report zero games.
- Only after success, update metadata.json with username, last_successful_until (the request's until, in milliseconds) and a list of runs. Append extracted_at (UTC), since, until, filename, games_count and size_bytes. Use null for omitted since or no output file. A successful empty run also advances the checkpoint.
- On failure, report the issue and keep the previous checkpoint. Never publish a partial download. On HTTP 429, stop and advise waiting at least one minute. Print the window, record count, bytes and output path when applicable.

Overlap intentionally repeats records. A game that started before the overlap and finished later can be missed. Use full refresh to recover older games or updated analysis. Leave all raw batches unchanged. Consolidation by game ID is performed during Milestone 2. Raw extraction must preserve repeated records.

#### One manual check, two runs

Ignacio runs the script twice for the same username. First, confirm a nonempty history file and matching metadata. Then run again with a 24-hour overlap. Check that the second since equals the first until minus 86,400,000 ms, the first file remains unchanged, and the second run is recorded even if empty. No automated test suite is required.

#### Shared module and refactoring

Introduce a common.py module containing:

- Project root directory definition.
- Raw data directory definition.
- Processed data directory definition.
- A reusable username validation and normalization function.

The username function must accept a string argument and return
the validated, normalized username.

Keep console input inside the individual scripts.

Refactor extract_lichess_games.py to import these shared
definitions without changing its existing behavior.

Both extraction and transformation scripts must remain
independently executable.

Avoid introducing classes, configuration frameworks or
additional modules.

### Milestone 2 — Local data transformation

#### Objective

Consolidate previously extracted Lichess games into a single
Parquet file per player, preserving available game attributes
and retaining the latest extracted version of each game.

Use notebooks/02_lichess_data_transformation.ipynb as the
validated reference implementation.

#### Inputs

- Prompt for a Lichess username.
- Apply the same username validation as the extraction script.
- Read `data/raw/<username>/metadata.json`.
- Read all NDJSON files registered in successful extraction runs.
- Ignore metadata entries with a null filename.
- Do not make API requests.
- Never modify raw files or extraction metadata.

#### Data loading

- Associate each NDJSON file with its extracted_at timestamp
  from metadata.json.
- Load game records using pandas.
- Add extracted_at to every corresponding record.
- Convert extracted_at to a timezone-aware UTC datetime.
- Consolidate all batches into a single DataFrame.

#### Transformation

- Flatten nested dictionaries using pd.json_normalize().
- Preserve original attribute names and dot notation.
- Preserve nested lists, including clocks and analysis.
- Preserve original Unix timestamps.
- Remove duplicate game IDs, retaining the record with the
  latest extracted_at timestamp.
- Reset the DataFrame index.
- Remove the following parent columns only when they exist
  and contain exclusively null values:
  - opening
  - arenaTour
  - clock
- Preserve all other available attributes.
- Do not introduce analytical features or calculated metrics.

#### Storage

- Store the resulting DataFrame in:
  `data/processed/<username>/games.parquet`
- Use PyArrow as the Parquet engine.
- Do not store the DataFrame index.
- Rebuild the complete dataset on every execution.
- Write to a temporary file before replacing an existing
  Parquet file.
- Preserve the existing Parquet file if processing fails.

#### Error handling

Stop and report a clear error if:

- The username is invalid.
- The raw directory or metadata is missing.
- Metadata is unreadable.
- A registered NDJSON file is missing or unreadable.
- No game records are available.
- A game ID is missing or invalid.
- Parquet persistence fails.

#### Console output

Report progress during the main processing stages.

At completion, display:

- Username.
- Number of input files.
- Number of raw records.
- Number of duplicate records removed.
- Number of consolidated games.
- Number of output columns.
- Output file size.
- Output file path.

#### Manual validation

Ignacio will execute the transformation script and compare
the resulting Parquet dataset against the experimental
notebook output using the same raw input files.

Verify:

- Matching number of rows and columns.
- Matching set of game IDs.
- Unique game IDs.
- Matching extraction timestamps for each game.
- Successful Parquet read-back.

No automated test suite is required for this milestone.

#### Scope limitations

Do not implement:

- Incremental Parquet updates.
- Analytical transformations.
- Move-level datasets.
- Database integration.
- Cloud infrastructure.
- Web interfaces.
- Pipeline orchestration.

### Milestone 3 — Data analytics preparation

#### Objective

Prepare one analytical row per game and save the result as Parquet.

Use notebooks/03_lichess_data_analytics.ipynb as the
validated reference implementation.

#### Inputs

- Prompt for a Lichess username.
- Apply the same username validation as the transformation script.
- Do not make API requests.
- Never modify raw files.

#### Data loading

- Load `data/processed/<username>/games.parquet` using pandas.
- Do not make API requests.
- Never modify raw files.

#### Transformation

Preserve all existing game records and processed attributes.

Maintain one row per unique game ID.

##### Player perspective

Identify the requested player using the normalized white
and black user IDs.

Verify that the requested player appears on exactly one
side of each game.

Create the following columns from the corresponding
player's attributes:

- player_color
- player_rating
- player_result
- player_inaccuracy
- player_mistake
- player_blunder
- player_acpl
- player_accuracy
- player_accuracy_opening
- player_accuracy_middlegame
- player_accuracy_endgame

Preserve missing analytical information as null values.
Support datasets where optional analysis columns are absent.

##### Result classification

A valid winner matching the player's color means win. The opposite valid
color means loss. With a missing winner, classify draw, stalemate,
outoftime or timeout as a draw. Use unknown for other cases. Report
the unknown count. Never infer an outcome from rating changes.

##### Game datetime

Convert createdAt from Unix milliseconds into a
timezone-aware UTC datetime column named game_datetime.

Preserve the original createdAt column.

##### Opening classification

Load reference/eco_dictionary.csv.

Perform a left join between opening.eco and eco_code.

Enforce a many-to-one relationship.

Preserve games without an ECO classification.

Include the reference dictionary attributes in the
resulting dataset.

##### General restrictions

Do not filter games by rating, variant, speed or result.

Do not introduce aggregated metrics, charts or additional
analytical features.

#### Storage

- Store the resulting DataFrame in:
  `data/analytics/<username>/games.parquet`
- Use PyArrow as the Parquet engine.
- Do not store the DataFrame index.
- Rebuild the complete dataset on every execution.
- Write to a temporary file before replacing an existing
  Parquet file.
- Preserve the existing Parquet file if processing fails.

#### Error handling

Stop and report a clear error if:

- The username is invalid.
- The processed Parquet file is missing or unreadable.
- The ECO reference dictionary is missing or unreadable.
- The ECO reference dictionary contains duplicate ECO codes.
- No game records are available.
- A game ID is missing, invalid or duplicated.
- The requested player cannot be identified unambiguously.
- A required input column is missing.
- The transformation changes the number of game records.
- Parquet persistence fails.

#### Console output

Report progress during the main processing stages.

At completion, display:

- Username.
- Number of consolidated games.
- Number of output columns.
- Output file size.
- Output file path.

#### Shared module and refactoring

Extend common.py with:

- ANALYTICS_DIRECTORY
- REFERENCE_DIRECTORY
- A reusable save_parquet() function.

Extract the existing Parquet persistence logic from
transform_lichess_games.py into common.py.

Both transformation and analytics preparation scripts
must reuse this function.

Preserve temporary file handling and existing output
protection.

Keep extraction behavior unchanged.

All three pipeline stages must remain independently
executable.

#### Manual validation

Ignacio will compare the operational and experimental
Parquet files using the same input dataset.

Verify:

- Matching dataset dimensions for the original Stage 3 columns.
- Matching original column names. Validate the two additions separately under 4A.
- Matching game IDs.
- Unique game IDs.
- Matching player perspective values for each game.
- Matching game datetime values.
- Matching opening classifications.
- Successful Parquet read-back.

No automated test suite is required.

#### Scope limitations

Do not implement:

- Incremental Parquet updates.
- Move-level datasets.
- Database integration.
- Cloud infrastructure.
- Web interfaces.
- Pipeline orchestration.

### Milestone 4A — Prepare local website data

Use `notebooks/04_lichess_dashboard_prototype.ipynb`, especially the rating
calculation and Publication dataset sections. The notebook writes experimental
files under `notebooks/data/published/`. The operational scripts use the paths
below. No browser code or hosting changes in this step.

#### Extend the analytics output

In `prepare_lichess_analytics.py`, reuse the existing player-side mask.
Add `player_rating_diff` from the selected side's `ratingDiff` and
`player_rating_after = player_rating + player_rating_diff`. Keep the
original rating. A missing change stays null and yields a null post-game
rating. A change of zero is valid. Never substitute the opponent's change
or the next game's rating. Preserve all previously validated columns and IDs.

#### Select a player explicitly

Add `WEBSITE_DATA_DIRECTORY = PROJECT_ROOT / "website" / "data"` to
`common.py`. Keep the directory independent of the working directory.

In `publish_lichess_data.py`, prompt for one username and use
`normalize_username()`. Read only that player's analytical Parquet and
the existing player index if present. Running this command selects that
player for the local website. Never discover players by scanning data folders.
Do not fetch games, run upstream scripts, edit Parquet or upload files.

Keep selection and formatting in a function that accepts a DataFrame and
returns a new one. Keep prompts, file operations and progress messages separate.

#### Public JSON contract

Write `website/data/games/<username>.json` as one UTF-8 JSON array with one
object per input game, including casual games and games without analysis.
Select these 24 keys explicitly. Only the four mappings shown in parentheses
change source names. Every object has every key.

| Public field | JSON type when present | Meaning or source |
|---|---|---|
| id | string | Unique case-sensitive game ID |
| game_datetime | string | UTC ISO 8601 with milliseconds and Z |
| rated | boolean | Rated flag |
| variant | string | Chess variant |
| speed | string | Speed classification |
| perf | string | Rating category |
| clock_initial | integer | Base seconds (clock.initial) |
| clock_increment | integer | Increment seconds (clock.increment) |
| player_color | string | white or black |
| player_rating | integer | Rating recorded before the game |
| player_rating_diff | integer | Signed rating change |
| player_rating_after | integer | Post-game rating |
| player_result | string | win, loss, draw or unknown |
| opening_eco | string | ECO code (opening.eco) |
| opening_family | string | Local classification |
| opening_name | string | Detailed opening (opening.name) |
| player_accuracy | number | Overall accuracy on a 0–100 scale |
| player_accuracy_opening | number | Opening accuracy |
| player_accuracy_middlegame | number | Middlegame accuracy |
| player_accuracy_endgame | number | Endgame accuracy |
| player_acpl | integer | Average centipawn loss for the game |
| player_inaccuracy | integer | Inaccuracies in this game |
| player_mistake | integer | Mistakes in this game |
| player_blunder | integer | Blunders in this game |

Preserve missing values as JSON null. If a whole optional source column
for clock, opening or analysis is absent, supply nulls. Require all other
columns, including both new rating columns. If either new column is absent,
tell Ignacio to rerun Stage 3. Reject an empty input, blank, missing,
non-string or repeated IDs, invalid game dates and invalid field types.
Do not truncate fractional integer fields. Preserve accuracy precision.
Match the notebook's records orientation, ISO dates, millisecond precision,
double_precision=15 and force_ascii=False. Reject NaN and Infinity in JSON.

Exclude every other field, including usernames inside game records, opponent
attributes, moves, PGN, per-move analysis and extraction metadata. Game IDs
can identify public games. This dataset is downloadable by anyone once hosted.

#### Player index and write safety

Use `website/data/players.json` with this exact shape for one player.

```json
{"players":["ignacioperezf"]}
```

A missing index starts empty. Validate any existing index before writing.
Require a list of unique, normalized, safe usernames. Stop on a malformed
index. Add the selected name once, sort the names, and preserve other
entries and game files. Never include arbitrary paths in the index.

Validate both payloads before replacing files. Stage each in a unique
temporary file beside its destination. Parse the staged game JSON and
check keys, row count and unique ID set against the source. Replace the
game file first, then the index if changed. Clean up temporary files on
failure. Each replacement is atomic individually. If index publication
fails after a game write, explain which file was written and advise rerunning
for the same username. A file outside the index may still be publicly accessible.

Report username, games, field count, game file bytes and both paths.
Return a clear error on input, validation or write failure. Do not print records.

#### One manual comparison

Ignacio runs Stage 3 and then the publisher for the same player and input
snapshot. Compare parsed records by ID against the notebook JSON, including
nulls, UTC dates, both colors' rating changes and accuracy values. Ignore
object key order and row order. Confirm the index lists the player once
after repeating publication. Confirm no other local player was added.

The saved example has 3,176 games, 24 keys, 2,177 post-game ratings and
999 null post-game ratings. These are snapshot checks only. A new export
can change all counts except the key count.

### Milestone 4B — Local read-only dashboard

Build only after the publication check. Use `website/index.html`,
`website/styles.css` and `website/app.js`. Serve the website directory
as the web root. Use relative URLs so the site also works at a subpath.
No build step, backend, remote assets, account creation, arbitrary username
entry, uploads, live refresh or requests to Lichess.

#### First view and interactions

1. Fetch `./data/players.json`. Offer only its listed names. Prefer
   `ignacioperezf` when listed, otherwise the first name. Load only the
   selected player's `./data/games/<username>.json`. Validate the name
   before using it in a path. Render data as text. Clear stale results
   when changing players and ignore late responses from earlier selections.
2. Default to the most frequently played rated `perf` by game count,
   breaking ties alphabetically. If none are rated, use the most played
   category overall and show that no rating history is available.
3. Provide category, UTC date range, color, time control, rated/casual/all,
   and opening family filters. Default to the full period and all values
   except category. Use the pair of base and increment seconds for clock
   filters. Include both selected calendar days using an exclusive next-day
   boundary. Reject reversed dates. Reset restores this player's defaults.
4. Apply filters together to all views. Allow all categories for comparison.
   Never combine separate rating pools into one line. With all categories
   selected, show separate summary rows and require a single category for
   the timeline. Switching players resets filters and opening selection.
5. Distinguish loading, missing or malformed files, empty player list,
   no matching games and unavailable metrics. Provide a way to recover
   by retrying or resetting filters. Keep controls usable on empty results.

#### Metrics and displays

Use filtered games for detail views, including casual games by default.
The rating summary and timeline further restrict the selection to rated
games. Label this distinction, especially when casual-only is selected.

- **Rated summary.** Group by perf. Display rated games, last rating,
  wins, losses, draws and win rate. Order by count descending. Use the
  latest matching rated game's player_rating_after by game_datetime,
  breaking timestamp ties by ID. Show unavailable when that value is null.
- **Rating timeline.** Plot each rated post-game rating chronologically.
  Preserve distinct games at equal times. Leave missing ratings as gaps.
  Label the chosen category and UTC period.
- **Results by color.** Show total games and win rate for each color.
  Win rate is wins divided by wins plus losses plus draws. Unknown results
  count toward total games but stay outside this denominator. Display
  unavailable for a zero denominator. A draw contributes zero wins.
- **Opening explorer.** Group by color and opening_family. Show count and
  win rate in a scrollable table sortable by each column. Start with most
  played first. Mirror the same rows and order in a scrollable horizontal
  bar chart with color labels and percentages. Keep all families available.
  Selecting a family in either view sets the family filter and reveals
  details by color and opening_name with count and win rate. Provide a
  clear selection action. Omit missing grouping labels only from the
  corresponding breakdown and disclose the excluded count.
- **Quality of play.** Calculate a separate arithmetic mean and non-null
  game count for each of the four accuracies, ACPL, inaccuracies, mistakes
  and blunders. The last three are counts per analyzed game. Preserve real
  zeros. Only accuracy has phase-specific values. Show unavailable with
  sample size zero where appropriate.
- **Analysis coverage.** Show games with non-null player_accuracy divided
  by all filtered games, as a fraction and percentage. Make coverage visible
  beside the quality metrics. Never infer playing quality for missing games.

Calculate with full precision. Format percentages only for display.
Accuracy is already on a 0–100 scale. Win rate and coverage are ratios.

#### Mobile and desktop acceptance

Use labeled controls, visible keyboard focus, readable contrast, and
text values alongside color. Make sorting and opening selection usable
by keyboard and touch. Give charts a text or table equivalent. At 360 px
wide the page should scroll vertically, with any horizontal overflow
confined to a table. Keep active filters, sample sizes and reset easy to find.

Ignacio checks the following in a desktop browser and a narrow mobile viewport.

1. With the same notebook snapshot, select blitz, all rated/casual values,
   both colors, all clocks and openings, 2020-01-01 through 2026-12-31 UTC.
   Expect 343 Black games at 40.52% wins and 347 White games at 41.21%.
   Compare the rated timeline and quality counts to the same filtered notebook.
2. Sort openings, select one family and confirm that details and quality
   metrics update. Reset. Check an empty date range and an unanalyzed subset.
3. Confirm that changing filters makes no network requests and that the
   browser loads only website assets and the selected public data.

Defer hosting, Git changes, automated recommendations, machine learning,
databases, orchestration and new data collection to separate decisions.
