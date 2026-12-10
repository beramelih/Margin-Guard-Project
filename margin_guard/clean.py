"""Data cleaning, structure detection, and normalization for Turkish ERP exports."""

from __future__ import annotations
import math
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from margin_guard.schema import CleaningMetric, SheetType


TURKISH_LOWER_MAP = str.maketrans({
    "İ": "i",
    "I": "ı",
    "Ş": "ş",
    "Ğ": "ğ",
    "Ü": "ü",
    "Ö": "ö",
    "Ç": "ç"
})

TURKISH_UPPER_MAP = str.maketrans({
    "i": "İ",
    "ı": "I",
    "ş": "Ş",
    "ğ": "Ğ",
    "ü": "Ü",
    "ö": "Ö",
    "ç": "Ç"
})

SUBTOTAL_KEYWORDS = [
    "toplam", "genel toplam", "ara toplam", "grup toplamı", "dip toplam",
    "total", "grand total", "subtotal", "yekün", "yekun", "genel yekün"
]

KNOWN_HEADER_KEYWORDS = [
    "stok", "malzeme", "ürün", "kod", "kodu", "adı", "cinsi",
    "miktar", "adet", "bakiye", "fiyat", "fiyatı", "tutar", "tutarı",
    "iskonto", "indirim", "cari", "müşteri", "tedarikçi", "satıcı",
    "tarih", "fatura", "belge", "irsaliye", "seri", "no", "maliyet",
    "code", "name", "price", "cost", "qty", "quantity", "amount",
    "total", "discount", "customer", "supplier", "vendor", "date",
    "invoice", "category", "kategori", "marj", "margin"
]


def turkish_lower(text: Any) -> str:
    """Correctly lowercase Turkish text preserving dotless and dotted 'i'."""
    if text is None or pd.isna(text):
        return ""
    s = str(text).strip()
    return s.translate(TURKISH_LOWER_MAP).lower()


def turkish_upper(text: Any) -> str:
    """Correctly uppercase Turkish text preserving dotless and dotted 'i'."""
    if text is None or pd.isna(text):
        return ""
    s = str(text).strip()
    return s.translate(TURKISH_UPPER_MAP).upper()


def normalize_text(text: Any) -> str:
    """Normalize text for comparisons: Turkish lowercase, collapse whitespace."""
    if text is None or pd.isna(text):
        return ""
    s = turkish_lower(text)
    return re.sub(r"\s+", " ", s).strip()


def normalize_code(code: Any) -> str:
    """Normalize product or SKU code: strip leading zeros, spaces, dashes, dots."""
    if code is None or pd.isna(code):
        return ""
    s = turkish_lower(str(code)).strip()
    parts = re.split(r"[\s\-_./\\]+", s)
    norm_parts = []
    for p in parts:
        if not p:
            continue
        stripped = p.lstrip("0")
        norm_parts.append(stripped if stripped else p)
    result = "".join(norm_parts)
    return result if result else s


def detect_header_row(df: pd.DataFrame, max_search_rows: int = 25) -> int:
    """
    Detect the real header row index in messy ERP files using heuristics.
    Looks for the row with many non-empty, mostly-string, mostly-unique cells
    matching known accounting terms, followed by data rows.
    """
    best_row_idx = 0
    best_score = -1.0
    total_rows = min(len(df), max_search_rows)
    total_cols = len(df.columns)

    if total_rows == 0 or total_cols == 0:
        return 0

    for r_idx in range(total_rows):
        row_values = df.iloc[r_idx].values
        non_empty = [v for v in row_values if pd.notna(v) and str(v).strip() != ""]
        k = len(non_empty)

        if k < 2:
            continue

        non_empty_ratio = k / total_cols
        strings_count = sum(1 for v in non_empty if isinstance(v, str) and not v.strip().replace(".", "").replace(",", "").isdigit())
        string_ratio = strings_count / k if k > 0 else 0

        # Uniqueness ratio
        lower_vals = [turkish_lower(v) for v in non_empty]
        unique_ratio = len(set(lower_vals)) / k if k > 0 else 0

        # Keyword match count
        keyword_hits = 0
        for val in lower_vals:
            if any(kw in val for kw in KNOWN_HEADER_KEYWORDS):
                keyword_hits += 1

        keyword_ratio = keyword_hits / k if k > 0 else 0

        # Check subsequent rows for numeric/date data
        follower_score = 0.0
        if r_idx + 1 < len(df):
            next_row = df.iloc[r_idx + 1].values
            next_non_empty = [v for v in next_row if pd.notna(v) and str(v).strip() != ""]
            if len(next_non_empty) >= 2:
                follower_score = 1.0

        score = (
            non_empty_ratio * 3.0 +
            string_ratio * 3.0 +
            unique_ratio * 2.0 +
            keyword_ratio * 6.0 +
            follower_score * 2.0
        )

        if score > best_score:
            best_score = score
            best_row_idx = r_idx

    return best_row_idx


def is_subtotal_row(row: pd.Series) -> bool:
    """Check if a row is a subtotal or grand-total summary line."""
    for val in row.values:
        if pd.isna(val):
            continue
        val_str = turkish_lower(str(val))
        for kw in SUBTOTAL_KEYWORDS:
            if kw in val_str:
                return True
    return False


def detect_number_pattern_in_series(series: pd.Series) -> str:
    """
    Decide between 'turkish' (1.250,50) and 'english' (1,250.50) format
    for a column by majority pattern.
    """
    turkish_votes = 0
    english_votes = 0

    for val in series.dropna():
        if isinstance(val, (int, float)):
            continue
        s = str(val).strip()
        if not s:
            continue

        # Turkish pattern: comma at the decimal position (e.g. 1.250,50 or 250,50)
        if re.search(r"\d+\.\d{3},\d+", s) or re.search(r"\d+,\d{1,4}$", s):
            if "." in s and "," in s:
                # 1.250,50 -> TR
                turkish_votes += 3
            else:
                turkish_votes += 1

        # English pattern: dot at the decimal position (e.g. 1,250.50 or 250.50)
        if re.search(r"\d+,\d{3}\.\d+", s) or re.search(r"\d+\.\d{1,4}$", s):
            if "," in s and "." in s:
                # 1,250.50 -> EN
                english_votes += 3
            else:
                english_votes += 1

    return "turkish" if turkish_votes >= english_votes else "english"


def parse_number_value(val: Any, pattern: str = "turkish") -> Optional[float]:
    """Parse a single value to float given the detected pattern."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        return float(val) if not math.isnan(val) else None

    s = str(val).strip()
    if not s:
        return None

    # Handle negative in accounting parentheses: (1.250,50) -> -1.250,50
    is_negative = False
    if s.startswith("(") and s.endswith(")"):
        is_negative = True
        s = s[1:-1].strip()
    elif s.startswith("-"):
        is_negative = True
        s = s[1:].strip()

    # Strip currency symbols and whitespace
    s = re.sub(r"[₺$€\s%TLtl\b]", "", s).strip()

    if not s:
        return None

    try:
        if pattern == "turkish":
            # 1.250,50 -> remove dot, comma to dot
            cleaned = s.replace(".", "").replace(",", ".")
        else:
            # 1,250.50 -> remove comma
            cleaned = s.replace(",", "")
        num = float(cleaned)
        return -num if is_negative else num
    except (ValueError, TypeError):
        return None


def detect_date_format_in_series(series: pd.Series) -> Tuple[bool, str]:
    """
    Determine if column is day-first (DD.MM.YYYY) vs month-first (MM/DD/YYYY).
    Returns (day_first, format_description).
    """
    day_first_votes = 0
    month_first_votes = 0

    for val in series.dropna():
        if isinstance(val, (datetime, date, pd.Timestamp)):
            continue
        s = str(val).strip()
        # Look for DD.MM.YYYY or DD/MM/YYYY
        m = re.match(r"^(\d{1,2})[./\-](\d{1,2})[./\-](\d{4})", s)
        if m:
            first_num = int(m.group(1))
            second_num = int(m.group(2))
            if first_num > 12:
                # Must be day-first
                day_first_votes += 10
            elif second_num > 12:
                # Must be month-first
                month_first_votes += 10
            else:
                # In Turkey, default convention is day-first
                day_first_votes += 1

    day_first = day_first_votes >= month_first_votes
    desc = "day_first (DD.MM.YYYY)" if day_first else "month_first (MM/DD/YYYY)"
    return day_first, desc


def parse_date_value(val: Any, day_first: bool = True) -> Optional[date]:
    """Parse a value into a python date, handling strings, timestamps, and Excel serial numbers."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, pd.Timestamp):
        return val.date()

    # Excel serial number (typically between 30000 and 60000)
    if isinstance(val, (int, float)):
        try:
            if 30000 <= val <= 65000:
                base_date = datetime(1899, 12, 30)
                return (base_date + timedelta(days=float(val))).date()
        except Exception:
            pass

    s = str(val).strip()
    if not s:
        return None

    # Try numeric string Excel serial
    if s.isdigit() and 30000 <= int(s) <= 65000:
        base_date = datetime(1899, 12, 30)
        return (base_date + timedelta(days=int(s))).date()

    # Parse with pandas
    try:
        effective_day_first = False if re.match(r"^\d{4}[-/.]", s) else day_first
        dt = pd.to_datetime(s, dayfirst=effective_day_first, errors="coerce")
        if pd.notna(dt):
            return dt.date()
    except Exception:
        pass

    return None


def clean_dataframe(
    raw_df: pd.DataFrame,
    file_name: str,
    sheet_name: str
) -> Tuple[pd.DataFrame, CleaningMetric]:
    """
    Full cleaning pipeline for a single raw worksheet:
    1. Header detection
    2. Forward-fill merged cells if needed
    3. Drop empty rows and columns
    4. Remove subtotal/total rows
    5. Clean column names
    """
    total_raw_rows = len(raw_df)
    notes: List[str] = []

    if raw_df.empty:
        metric = CleaningMetric(
            file_name=file_name,
            sheet_name=sheet_name,
            total_raw_rows=0,
            header_row_index=0,
            cleaned_rows=0,
            subtotal_rows_removed=0,
            empty_rows_dropped=0,
            notes=["Empty sheet"]
        )
        return raw_df, metric

    # Step 1: Detect header row
    header_idx = detect_header_row(raw_df)
    notes.append(f"Detected header at row index {header_idx}")

    # Set headers
    header_row = raw_df.iloc[header_idx].values
    data_df = raw_df.iloc[header_idx + 1:].copy().reset_index(drop=True)

    # Format header names, handle NaNs and duplicates
    clean_columns: List[str] = []
    seen_cols: Dict[str, int] = {}
    for i, col in enumerate(header_row):
        col_str = str(col).strip() if pd.notna(col) and str(col).strip() != "" else f"Unnamed_{i}"
        col_str = re.sub(r"\s+", " ", col_str)
        if col_str in seen_cols:
            seen_cols[col_str] += 1
            col_str = f"{col_str}_{seen_cols[col_str]}"
        else:
            seen_cols[col_str] = 1
        clean_columns.append(col_str)

    data_df.columns = clean_columns

    # Step 2: Drop completely empty rows and columns
    before_drop_rows = len(data_df)
    data_df.dropna(how="all", inplace=True)
    data_df.dropna(axis=1, how="all", inplace=True)
    empty_rows_dropped = before_drop_rows - len(data_df)

    # Step 3: Remove subtotal / grand-total rows
    subtotal_mask = data_df.apply(is_subtotal_row, axis=1)
    subtotal_rows_removed = int(subtotal_mask.sum())
    if subtotal_rows_removed > 0:
        notes.append(f"Removed {subtotal_rows_removed} subtotal/summary rows")
        data_df = data_df[~subtotal_mask].copy().reset_index(drop=True)

    # Step 4: Handle merged cells in text columns (forward fill only if sparse single-column hierarchy)
    # Forward-fill only when leading categorical columns have sporadic empty cells
    for col in data_df.columns:
        norm_c = normalize_text(col)
        if any(k in norm_c for k in ["kategori", "category", "cari", "tedarikçi", "supplier"]):
            # If partially missing and not all missing, forward fill
            if 0 < data_df[col].isna().sum() < len(data_df) * 0.7:
                data_df[col] = data_df[col].ffill()

    # Step 5: Data types & patterns detection per column
    number_decisions: Dict[str, str] = {}
    date_decisions: Dict[str, str] = {}

    for col in data_df.columns:
        norm_col = normalize_text(col)
        # Check if date-like column
        if any(kw in norm_col for kw in ["tarih", "date"]):
            day_first, desc = detect_date_format_in_series(data_df[col])
            date_decisions[col] = desc
        # Check if numeric-like column
        elif any(kw in norm_col for kw in ["fiyat", "tutar", "miktar", "adet", "maliyet", "iskonto", "price", "cost", "qty", "amount", "total", "margin", "marj"]):
            pattern = detect_number_pattern_in_series(data_df[col])
            number_decisions[col] = pattern

    metric = CleaningMetric(
        file_name=file_name,
        sheet_name=sheet_name,
        total_raw_rows=total_raw_rows,
        header_row_index=header_idx,
        cleaned_rows=len(data_df),
        subtotal_rows_removed=subtotal_rows_removed,
        empty_rows_dropped=empty_rows_dropped,
        number_format_decisions=number_decisions,
        date_format_decisions=date_decisions,
        notes=notes
    )

    return data_df, metric


def classify_sheet(columns: List[str]) -> SheetType:
    """
    Classify a sheet into sales_lines, purchase_lines, supplier_price_list,
    or target_margins using column-name heuristics in Turkish and English.
    """
    normalized_cols = [normalize_text(c) for c in columns]
    full_text = " ".join(normalized_cols)

    scores: Dict[SheetType, float] = {
        SheetType.SALES_LINES: 0.0,
        SheetType.PURCHASE_LINES: 0.0,
        SheetType.SUPPLIER_PRICE_LIST: 0.0,
        SheetType.TARGET_MARGINS: 0.0,
    }

    # Sales indicators
    if any(k in full_text for k in ["müşteri", "cari", "musteri", "customer"]):
        scores[SheetType.SALES_LINES] += 3.0
    if any(k in full_text for k in ["satış", "satis", "sales"]):
        scores[SheetType.SALES_LINES] += 3.0
    if any(k in full_text for k in ["fatura no", "belge no", "invoice no", "fatura"]):
        scores[SheetType.SALES_LINES] += 2.0
    if any(k in full_text for k in ["iskonto", "indirim", "discount"]):
        scores[SheetType.SALES_LINES] += 2.0

    # Purchase indicators
    if any(k in full_text for k in ["tedarikçi", "tedarikci", "satıcı", "supplier", "vendor"]):
        scores[SheetType.PURCHASE_LINES] += 3.0
        scores[SheetType.SUPPLIER_PRICE_LIST] += 2.0
    if any(k in full_text for k in ["alış", "alis", "purchase", "satınalma"]):
        scores[SheetType.PURCHASE_LINES] += 4.0
    if any(k in full_text for k in ["maliyet", "cost", "birim maliyet"]):
        scores[SheetType.PURCHASE_LINES] += 2.0
        scores[SheetType.SUPPLIER_PRICE_LIST] += 1.0

    # Supplier price list indicators
    if any(k in full_text for k in ["liste", "fiyat listesi", "liste fiyatı", "price list"]):
        scores[SheetType.SUPPLIER_PRICE_LIST] += 5.0
    # Price list usually doesn't have quantity, customer, invoice_no
    has_qty = any(k in full_text for k in ["miktar", "adet", "qty", "quantity"])
    if not has_qty and scores[SheetType.SUPPLIER_PRICE_LIST] > 1.0:
        scores[SheetType.SUPPLIER_PRICE_LIST] += 3.0

    # Target margins indicators
    if any(k in full_text for k in ["hedef marj", "target margin", "hedef kar", "target", "hedef"]):
        scores[SheetType.TARGET_MARGINS] += 6.0
    if any(k in full_text for k in ["kategori", "category"]) and any(k in full_text for k in ["marj", "margin"]):
        scores[SheetType.TARGET_MARGINS] += 5.0

    best_type = max(scores, key=lambda t: scores[t])
    if scores[best_type] >= 2.0:
        return best_type
    return SheetType.UNKNOWN
