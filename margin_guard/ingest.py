"""File ingestion module for Excel and CSV files from Turkish ERPs."""

from __future__ import annotations
import io
import os
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, List, Optional, Tuple, Union

import pandas as pd
from margin_guard.clean import clean_dataframe, classify_sheet
from margin_guard.schema import CleaningMetric, SheetType


ENCODINGS_TO_TRY = ["utf-8-sig", "utf-8", "cp1254", "iso-8859-9", "latin1"]
DELIMITERS_TO_TRY = [";", ",", "\t", "|"]


class LoadedSheet:
    """Represents an ingested worksheet with its raw and cleaned states."""
    def __init__(
        self,
        file_name: str,
        sheet_name: str,
        load_timestamp: datetime,
        raw_df: pd.DataFrame,
        clean_df: pd.DataFrame,
        metric: CleaningMetric,
        inferred_type: SheetType
    ):
        self.file_name = file_name
        self.sheet_name = sheet_name
        self.load_timestamp = load_timestamp
        self.raw_df = raw_df
        self.clean_df = clean_df
        self.metric = metric
        self.inferred_type = inferred_type


def detect_csv_encoding_and_delimiter(
    file_bytes: bytes
) -> Tuple[str, str]:
    """Detect encoding and delimiter for a CSV by attempting sample reads."""
    sample = file_bytes[:16384]

    best_encoding = "utf-8"
    decoded_text = ""
    for enc in ENCODINGS_TO_TRY:
        try:
            decoded_text = sample.decode(enc)
            best_encoding = enc
            break
        except UnicodeDecodeError:
            continue

    # Detect delimiter
    lines = [line.strip() for line in decoded_text.splitlines() if line.strip()][:10]
    best_delim = ";"
    max_cols = 0

    for d in DELIMITERS_TO_TRY:
        col_counts = [len(line.split(d)) for line in lines]
        if not col_counts:
            continue
        avg_cols = sum(col_counts) / len(col_counts)
        # Check consistency: if lines have same number of splits > 1
        if avg_cols > max_cols and min(col_counts) > 1:
            max_cols = avg_cols
            best_delim = d

    return best_encoding, best_delim


def load_csv(
    file_source: Union[str, Path, BinaryIO, bytes],
    file_name: str
) -> List[LoadedSheet]:
    """Load and clean a CSV file."""
    load_time = datetime.now()

    if isinstance(file_source, (str, Path)):
        file_name = Path(file_source).name
        with open(file_source, "rb") as f:
            file_bytes = f.read()
    elif isinstance(file_source, bytes):
        file_bytes = file_source
    else:
        file_bytes = file_source.read()

    encoding, delimiter = detect_csv_encoding_and_delimiter(file_bytes)

    # Read with header=None to preserve raw layout for header detector
    raw_df = pd.read_csv(
        io.BytesIO(file_bytes),
        encoding=encoding,
        sep=delimiter,
        header=None,
        dtype=object,
        on_bad_lines="skip"
    )

    clean_df, metric = clean_dataframe(raw_df, file_name, "Sheet1")
    metric.notes.append(f"CSV detected encoding: {encoding}, delimiter: '{delimiter}'")
    inferred_type = classify_sheet(list(clean_df.columns))

    return [LoadedSheet(
        file_name=file_name,
        sheet_name="Sheet1",
        load_timestamp=load_time,
        raw_df=raw_df,
        clean_df=clean_df,
        metric=metric,
        inferred_type=inferred_type
    )]


def load_excel(
    file_source: Union[str, Path, BinaryIO, bytes],
    file_name: str
) -> List[LoadedSheet]:
    """Load and clean all sheets from an Excel workbook (.xlsx, .xls)."""
    load_time = datetime.now()

    if isinstance(file_source, (str, Path)):
        file_name = Path(file_source).name
        file_obj: Union[str, BinaryIO] = str(file_source)
    elif isinstance(file_source, bytes):
        file_obj = io.BytesIO(file_source)
    else:
        file_obj = file_source

    excel_file = pd.ExcelFile(file_obj)
    loaded_sheets: List[LoadedSheet] = []

    for sheet_name in excel_file.sheet_names:
        raw_df = excel_file.parse(
            sheet_name=sheet_name,
            header=None,
            dtype=object
        )

        clean_df, metric = clean_dataframe(raw_df, file_name, sheet_name)
        inferred_type = classify_sheet(list(clean_df.columns))

        loaded_sheets.append(LoadedSheet(
            file_name=file_name,
            sheet_name=sheet_name,
            load_timestamp=load_time,
            raw_df=raw_df,
            clean_df=clean_df,
            metric=metric,
            inferred_type=inferred_type
        ))

    return loaded_sheets


def ingest_file(
    file_source: Union[str, Path, BinaryIO, bytes],
    file_name: Optional[str] = None
) -> List[LoadedSheet]:
    """
    Ingest a single file (path, file buffer, or bytes), detect format,
    clean sheets, and classify them.
    """
    if file_name is None:
        if isinstance(file_source, (str, Path)):
            file_name = Path(file_source).name
        else:
            file_name = "uploaded_file"

    lower_name = file_name.lower()
    if lower_name.endswith(".csv"):
        return load_csv(file_source, file_name)
    elif lower_name.endswith((".xlsx", ".xls")):
        return load_excel(file_source, file_name)
    else:
        # Try excel first, fallback to csv
        try:
            return load_excel(file_source, file_name)
        except Exception:
            return load_csv(file_source, file_name)
