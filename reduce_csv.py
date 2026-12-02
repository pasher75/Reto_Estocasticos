"""Keep the first X data rows and normalize date columns to ISO 8601.

Usage: python reduce_csv.py input.csv [output.csv]
Dates such as 07/11/2022 are interpreted as day/month/year.
Output dates: YYYY-MM-DD; timestamps: YYYY-MM-DD HH:MM:SS.
ISO dates are Python-friendly and unambiguous. CSV cannot control Excel's
display formatting; import date columns as Text to retain their exact appearance.
Files with fewer than X data rows retain all available rows.
"""

import argparse
import csv
import itertools
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

cantidad_Filas=1000000

def normalize_date(value):
    text = value.strip()
    if not text or text.lower() in {"null", "none", "nan", "nat", "n/a"}:
        return ""
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        parsed = None
        for date_format in ("%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            for time_format in ("", " %H:%M", " %H:%M:%S", " %H:%M:%S.%f",
                                " %I:%M %p", " %I:%M:%S %p"):
                try:
                    parsed = datetime.strptime(text, date_format + time_format)
                    break
                except ValueError:
                    continue
            if parsed is not None:
                break
        if parsed is None:
            raise ValueError(f"Unrecognized date: {value!r}")
    if not re.search(r"\d[ T]\d{1,2}:\d{2}", text):
        return parsed.date().isoformat()
    return parsed.isoformat(sep=" ", timespec="microseconds" if parsed.microsecond else "seconds")


def reduce_csv(source, destination, encoding, columns):
    if source.resolve() == destination.resolve():
        raise ValueError("Input and output must be different files.")
    temporary = None
    try:
        with source.open("r", encoding=encoding, newline="") as incoming:
            sample = incoming.read(65536)
            incoming.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            reader = csv.reader(incoming, dialect)
            headers = next(reader, None)
            if not headers:
                raise ValueError("Input CSV has no header row.")
            if columns:
                missing = set(columns) - set(headers)
                if missing:
                    raise ValueError(f"Missing date columns: {', '.join(sorted(missing))}")
                date_indices = [i for i, name in enumerate(headers) if name in columns]
            else:
                date_indices = [
                    i for i, name in enumerate(headers)
                    if re.search(r"(?:^|[^a-z])(date|datetime|timestamp)(?:$|[^a-z])",
                                 name.lower())
                ]
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8-sig", newline="", delete=False,
                dir=destination.parent, suffix=".tmp"
            ) as outgoing:
                temporary = outgoing.name
                writer = csv.writer(outgoing, lineterminator="\r\n")
                writer.writerow(headers)
                rows = (row for row in reader if row)
                for number, row in enumerate(itertools.islice(rows, cantidad_Filas), start=2):
                    if len(row) != len(headers):
                        raise ValueError(f"Record {number}: expected {len(headers)} fields, got {len(row)}.")
                    for index in date_indices:
                        try:
                            row[index] = normalize_date(row[index])
                        except ValueError as error:
                            raise ValueError(f"Record {number}, column {headers[index]}: {error}") from error
                    writer.writerow(row)
        os.replace(temporary, destination)
        temporary = None
    finally:
        if temporary is not None:
            os.unlink(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--encoding", default="utf-8-sig", help="Input encoding (e.g. cp1252 for older Excel exports).")
    parser.add_argument("--date-columns", nargs="+", help="Exact date column names; otherwise detected from headers.")
    args = parser.parse_args()
    destination = args.output or args.input.with_name(args.input.stem + f"_{cantidad_Filas}.csv")
    try:
        reduce_csv(args.input, destination, args.encoding, args.date_columns)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
