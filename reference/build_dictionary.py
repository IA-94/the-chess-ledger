"""Build an optional local ECO lookup from a Lichess chess-openings checkout."""
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile


DICTIONARY_FIELDS = ("eco_code", "opening_family", "opening_description", "source_entry_count")


def validate_dictionary(path):
    """Check the schema and records of a local ECO lookup."""
    seen_codes = set()
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            fields = reader.fieldnames or []
            if len(fields) != len(DICTIONARY_FIELDS) or set(fields) != set(DICTIONARY_FIELDS):
                raise ValueError(f"Expected CSV columns: {', '.join(DICTIONARY_FIELDS)}.")

            for row in reader:
                line = reader.line_num
                if None in row or any(value is None or not value.strip() for value in row.values()):
                    raise ValueError(f"Missing or extra values on CSV line {line}.")
                code = row["eco_code"]
                if not re.fullmatch(r"[A-E][0-9]{2}", code):
                    raise ValueError(f"Invalid ECO code on CSV line {line}.")
                if code in seen_codes:
                    raise ValueError(f"Duplicate ECO code {code} on CSV line {line}.")
                if not re.fullmatch(r"0*[1-9][0-9]*", row["source_entry_count"].strip()):
                    raise ValueError(f"Expected a positive source entry count on CSV line {line}.")
                seen_codes.add(code)
    except csv.Error as error:
        raise ValueError(f"Could not parse the opening CSV: {error}") from error

    if not seen_codes:
        raise ValueError("The opening CSV contains no entries.")


def build(directory):
    families = defaultdict(Counter)
    for volume in "abcde":
        path = directory / f"{volume}.tsv"
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, delimiter="\t")
            if not {"eco", "name"}.issubset(reader.fieldnames or []):
                raise ValueError(f"Missing eco or name in {path}")
            for row in reader:
                code = row["eco"].strip()
                family = row["name"].partition(":")[0].strip()
                if not re.fullmatch(volume.upper() + r"[0-9]{2}", code) or not family:
                    raise ValueError(f"Invalid entry at {path}, line {reader.line_num}")
                families[code][family] += 1
    if not families:
        raise ValueError("No openings found.")
    for code, counts in sorted(families.items()):
        # Prefer the most frequent family in the reference, then alphabetical order.
        family = min(counts, key=lambda name: (-counts[name], name))
        yield code, family, family, sum(counts.values())


def write_dictionary(destination, records):
    """Install a complete dictionary without replacing an existing file."""
    if destination.exists():
        raise FileExistsError(destination)

    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=destination.parent,
            prefix="eco_dictionary-",
            suffix=".csv",
            delete=False,
        ) as output:
            temporary_path = Path(output.name)
            writer = csv.writer(output)
            writer.writerow(DICTIONARY_FIELDS)
            writer.writerows(records)

        validate_dictionary(temporary_path)
        # A hard link publishes the complete file and fails if the destination already exists.
        destination.hardlink_to(temporary_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pass the directory containing a.tsv through e.tsv.")
    destination = Path(__file__).with_name("eco_dictionary.csv")
    try:
        records = list(build(Path(sys.argv[1])))
        write_dictionary(destination, records)
    except FileExistsError:
        sys.exit(f"Existing lookup preserved at {destination}")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
    print(f"Wrote {len(records)} codes to {destination}")
