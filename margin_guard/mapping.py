"""Column mapping, synonym resolution, and persistent mapping memory."""

from __future__ import annotations
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd
from rapidfuzz import fuzz

from margin_guard.clean import (
    detect_date_format_in_series,
    detect_number_pattern_in_series,
    normalize_text,
    parse_date_value,
    parse_number_value,
)
from margin_guard.schema import (
    ConfidenceLevel,
    PurchaseLine,
    SalesLine,
    SheetType,
    SourceTrace,
    TargetMargin,
)

# Standard schema targets per sheet type
SCHEMA_TARGETS = {
    SheetType.SALES_LINES: [
        "date",
        "invoice_no",
        "customer",
        "product_code",
        "product_name",
        "quantity",
        "unit_price",
        "discount_pct",
        "line_total",
        "category",
    ],
    SheetType.PURCHASE_LINES: [
        "date",
        "supplier",
        "product_code",
        "product_name",
        "unit_cost",
    ],
    SheetType.SUPPLIER_PRICE_LIST: [
        "date",
        "supplier",
        "product_code",
        "product_name",
        "unit_cost",
    ],
    SheetType.TARGET_MARGINS: [
        "category_or_code",
        "target_margin_pct",
    ],
}

# Rich synonyms in Turkish and English
SYNONYMS: Dict[str, List[str]] = {
    "product_code": [
        "stok kodu", "malzeme kodu", "ürün kodu", "stok_kodu", "urun kodu",
        "malzeme no", "stok no", "ürün no", "item code", "product code",
        "sku", "part number", "kod", "barkod", "malzeme referans"
    ],
    "product_name": [
        "stok adı", "malzeme adı", "ürün adı", "stok adi", "urun adi",
        "malzeme açıklaması", "stok açıklaması", "stok cinsi", "ürün açıklaması",
        "ürün", "item name", "product name", "description", "material name"
    ],
    "quantity": [
        "miktar", "adet", "bakiye", "satış miktarı", "fatura miktarı",
        "qty", "quantity", "amount", "sayı", "toplam adet"
    ],
    "unit_price": [
        "birim fiyat", "satış fiyatı", "fiyat", "liste fiyatı", "net fiyat",
        "kdv hariç fiyat", "brüt fiyat", "fiyatı", "unit price", "price",
        "sales price", "unit_price"
    ],
    "unit_cost": [
        "alış fiyatı", "maliyet", "birim maliyet", "net maliyet", "giriş fiyatı",
        "son alış fiyatı", "liste fiyatı", "cost", "unit cost", "purchase price",
        "buying price", "net cost"
    ],
    "discount_pct": [
        "iskonto", "iskonto %", "iskonto oranı", "indirim", "indirim oranı",
        "isk.", "isk1", "iskonto 1", "isk1 %", "discount", "discount %",
        "indirim %", "satır iskontosu"
    ],
    "line_total": [
        "tutar", "net tutar", "toplam tutar", "satır tutarı", "genel tutar",
        "kdv hariç tutar", "total", "line total", "net total", "amount", "tutar tl"
    ],
    "customer": [
        "cari ünvan", "cari unvan", "müşteri adı", "musteri adi", "cari adı",
        "müşteri", "musteri", "cari hesap", "unvan", "ünvan", "customer",
        "customer name", "client", "account name"
    ],
    "supplier": [
        "tedarikçi", "tedarikci", "tedarikçi adı", "satıcı", "firma",
        "tedarikçi firma", "supplier", "vendor", "supplier name"
    ],
    "date": [
        "tarih", "fatura tarihi", "işlem tarihi", "belge tarihi", "date",
        "invoice date", "order date"
    ],
    "invoice_no": [
        "fatura no", "belge no", "evrak no", "irsaliye no", "fatura numarası",
        "seri sıra no", "invoice no", "doc no", "invoice number"
    ],
    "category": [
        "kategori", "ürün grubu", "malzeme grubu", "stok grubu", "ana grup",
        "category", "product group", "family"
    ],
    "category_or_code": [
        "kategori", "ürün grubu", "stok kodu", "kodu", "category", "product code"
    ],
    "target_margin_pct": [
        "hedef marj", "hedef marj %", "hedef kar", "hedef kar %", "marj",
        "target margin", "target margin %", "target profit"
    ]
}


class ColumnMappingMemory:
    """Stores confirmed mappings keyed by column set fingerprints and column associations."""

    def __init__(self, memory_dir: str = "memory", memory_file: str = "mappings_memory.json"):
        self.memory_dir = Path(memory_dir)
        self.memory_file = self.memory_dir / memory_file
        self.memory_data: Dict[str, Any] = {
            "exact_fingerprints": {},
            "column_associations": {}
        }
        self.load()

    def load(self) -> None:
        """Load memory from disk if it exists."""
        if self.memory_file.exists():
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    self.memory_data = json.load(f)
            except Exception:
                pass

    def save(self) -> None:
        """Save memory to disk."""
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        with open(self.memory_file, "w", encoding="utf-8") as f:
            json.dump(self.memory_data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def compute_fingerprint(columns: List[str]) -> str:
        """Deterministic SHA256 hash of sorted normalized column names."""
        normalized = sorted([normalize_text(c) for c in columns if c])
        key_str = "|".join(normalized)
        return hashlib.sha256(key_str.encode("utf-8")).hexdigest()

    def get_exact_mapping(self, columns: List[str]) -> Optional[Dict[str, str]]:
        fp = self.compute_fingerprint(columns)
        entry = self.memory_data.get("exact_fingerprints", {}).get(fp)
        if entry:
            return entry.get("columns")
        return None

    def get_association(self, raw_col: str) -> Optional[str]:
        norm = normalize_text(raw_col)
        return self.memory_data.get("column_associations", {}).get(norm)

    def remember_mapping(
        self,
        columns: List[str],
        sheet_type: SheetType,
        mapping: Dict[str, str]
    ) -> None:
        """Record confirmed mapping in memory."""
        fp = self.compute_fingerprint(columns)
        self.memory_data.setdefault("exact_fingerprints", {})[fp] = {
            "columns": mapping,
            "sheet_type": sheet_type.value,
            "raw_columns": columns,
            "updated_at": datetime.now().isoformat()
        }
        associations = self.memory_data.setdefault("column_associations", {})
        for raw_col, target in mapping.items():
            if target:
                associations[normalize_text(raw_col)] = target
        self.save()


class ProposedMapping:
    """Mapping recommendation for a single sheet."""
    def __init__(
        self,
        sheet_type: SheetType,
        mapping: Dict[str, Optional[str]],
        confidences: Dict[str, float],
        is_reused_from_memory: bool = False,
        changed_or_new_columns: Optional[List[str]] = None
    ):
        self.sheet_type = sheet_type
        self.mapping = mapping  # raw_col -> target_col (or None)
        self.confidences = confidences
        self.is_reused_from_memory = is_reused_from_memory
        self.changed_or_new_columns = changed_or_new_columns or []


def propose_column_mapping(
    columns: List[str],
    sheet_type: SheetType,
    memory: Optional[ColumnMappingMemory] = None
) -> ProposedMapping:
    """
    Propose column mapping using memory, synonyms, and RapidFuzz fuzzy matching.
    """
    if memory is None:
        memory = ColumnMappingMemory()

    # Check exact fingerprint in memory
    saved_mapping = memory.get_exact_mapping(columns)
    if saved_mapping:
        confidences = {col: 100.0 for col in columns if col in saved_mapping}
        return ProposedMapping(
            sheet_type=sheet_type,
            mapping=saved_mapping,
            confidences=confidences,
            is_reused_from_memory=True,
            changed_or_new_columns=[]
        )

    targets = SCHEMA_TARGETS.get(sheet_type, SCHEMA_TARGETS[SheetType.SALES_LINES])
    proposed: Dict[str, Optional[str]] = {}
    confidences: Dict[str, float] = {}
    assigned_targets: Set[str] = set()
    changed_columns: List[str] = []

    # Priority 1: Check column associations from previous user confirmations
    for col in columns:
        learned_target = memory.get_association(col)
        if learned_target and learned_target in targets and learned_target not in assigned_targets:
            proposed[col] = learned_target
            confidences[col] = 98.0
            assigned_targets.add(learned_target)

    # Priority 2: Match against synonyms
    unmapped_cols = [c for c in columns if c not in proposed]
    for col in unmapped_cols:
        norm_col = normalize_text(col)
        best_target = None
        best_score = 0.0

        for target in targets:
            if target in assigned_targets:
                continue

            syn_list = SYNONYMS.get(target, [target])
            for syn in syn_list:
                norm_syn = normalize_text(syn)
                # Exact synonym match
                if norm_col == norm_syn:
                    score = 95.0
                elif norm_syn in norm_col or norm_col in norm_syn:
                    score = 88.0
                else:
                    # Fuzzy match
                    score = float(fuzz.token_set_ratio(norm_col, norm_syn))

                if score > best_score:
                    best_score = score
                    best_target = target

        if best_score >= 70.0 and best_target:
            proposed[col] = best_target
            confidences[col] = round(best_score, 1)
            assigned_targets.add(best_target)
        else:
            proposed[col] = None
            confidences[col] = 0.0
            changed_columns.append(col)

    return ProposedMapping(
        sheet_type=sheet_type,
        mapping=proposed,
        confidences=confidences,
        is_reused_from_memory=False,
        changed_or_new_columns=changed_columns
    )


def build_sales_lines(
    df: pd.DataFrame,
    mapping: Dict[str, str],
    file_name: str,
    sheet_name: str,
    base_row_offset: int = 1
) -> List[SalesLine]:
    """Convert a cleaned and mapped dataframe into typed SalesLine objects."""
    rev_mapping = {target: raw_col for raw_col, target in mapping.items() if target}

    # Determine column formatting decisions
    num_patterns: Dict[str, str] = {}
    date_patterns: Dict[str, bool] = {}

    for target in ["quantity", "unit_price", "discount_pct", "line_total"]:
        if target in rev_mapping and rev_mapping[target] in df.columns:
            raw_c = rev_mapping[target]
            num_patterns[target] = detect_number_pattern_in_series(df[raw_c])

    if "date" in rev_mapping and rev_mapping["date"] in df.columns:
        day_first, _ = detect_date_format_in_series(df[rev_mapping["date"]])
        date_patterns["date"] = day_first

    sales_lines: List[SalesLine] = []

    for idx, row in df.iterrows():
        # Physical row number in Excel
        row_num = int(base_row_offset + idx + 1)
        trace = SourceTrace(
            file_name=file_name,
            sheet_name=sheet_name,
            row_number=row_num
        )

        def get_val(target: str) -> Any:
            col = rev_mapping.get(target)
            return row[col] if col and col in row else None

        prod_code = str(get_val("product_code") or "").strip()
        prod_name = str(get_val("product_name") or "").strip()
        if not prod_code and not prod_name:
            continue

        raw_qty = get_val("quantity")
        qty = parse_number_value(raw_qty, num_patterns.get("quantity", "turkish")) or 1.0

        raw_price = get_val("unit_price")
        unit_price = parse_number_value(raw_price, num_patterns.get("unit_price", "turkish")) or 0.0

        raw_disc = get_val("discount_pct")
        disc = parse_number_value(raw_disc, num_patterns.get("discount_pct", "turkish")) or 0.0
        # If discount entered as whole percentage e.g. 15 or 20, normalize to 0.15
        if disc > 1.0:
            disc = disc / 100.0

        raw_total = get_val("line_total")
        line_total = parse_number_value(raw_total, num_patterns.get("line_total", "turkish"))
        if line_total is None or line_total == 0.0:
            line_total = qty * unit_price * (1.0 - disc)

        raw_date = get_val("date")
        dt_val = parse_date_value(raw_date, date_patterns.get("date", True)) or date.today()

        inv_no = str(get_val("invoice_no") or f"INV-{row_num}").strip()
        cust = str(get_val("customer") or "Genel Müşteri").strip()
        cat = str(get_val("category") or "").strip() or None

        sales_lines.append(SalesLine(
            line_id=f"{file_name}:{sheet_name}:{row_num}",
            date=dt_val,
            invoice_no=inv_no,
            customer=cust,
            product_code=prod_code or f"UNKNOWN-{row_num}",
            product_name=prod_name or prod_code,
            quantity=qty,
            unit_price=unit_price,
            discount_pct=disc,
            line_total=line_total,
            category=cat,
            source_trace=trace
        ))

    return sales_lines


def build_purchase_lines(
    df: pd.DataFrame,
    mapping: Dict[str, str],
    file_name: str,
    sheet_name: str,
    base_row_offset: int = 1
) -> List[PurchaseLine]:
    """Convert cleaned and mapped dataframe into typed PurchaseLine objects."""
    rev_mapping = {target: raw_col for raw_col, target in mapping.items() if target}

    cost_pattern = "turkish"
    if "unit_cost" in rev_mapping and rev_mapping["unit_cost"] in df.columns:
        cost_pattern = detect_number_pattern_in_series(df[rev_mapping["unit_cost"]])

    date_day_first = True
    if "date" in rev_mapping and rev_mapping["date"] in df.columns:
        date_day_first, _ = detect_date_format_in_series(df[rev_mapping["date"]])

    lines: List[PurchaseLine] = []

    for idx, row in df.iterrows():
        row_num = int(base_row_offset + idx + 1)
        trace = SourceTrace(
            file_name=file_name,
            sheet_name=sheet_name,
            row_number=row_num
        )

        def get_val(target: str) -> Any:
            col = rev_mapping.get(target)
            return row[col] if col and col in row else None

        prod_code = str(get_val("product_code") or "").strip()
        prod_name = str(get_val("product_name") or "").strip()
        if not prod_code and not prod_name:
            continue

        raw_cost = get_val("unit_cost")
        unit_cost = parse_number_value(raw_cost, cost_pattern) or 0.0

        raw_date = get_val("date")
        dt_val = parse_date_value(raw_date, date_day_first) if raw_date else None

        supplier = str(get_val("supplier") or "Ana Tedarikçi").strip()

        lines.append(PurchaseLine(
            line_id=f"{file_name}:{sheet_name}:{row_num}",
            date=dt_val,
            supplier=supplier,
            product_code=prod_code or f"UNKNOWN-{row_num}",
            product_name=prod_name or prod_code,
            unit_cost=unit_cost,
            source_trace=trace
        ))

    return lines


def build_target_margins(
    df: pd.DataFrame,
    mapping: Dict[str, str],
    file_name: str,
    sheet_name: str,
    base_row_offset: int = 1
) -> List[TargetMargin]:
    """Convert cleaned and mapped dataframe into typed TargetMargin objects."""
    rev_mapping = {target: raw_col for raw_col, target in mapping.items() if target}

    target_pattern = "turkish"
    if "target_margin_pct" in rev_mapping and rev_mapping["target_margin_pct"] in df.columns:
        target_pattern = detect_number_pattern_in_series(df[rev_mapping["target_margin_pct"]])

    targets: List[TargetMargin] = []

    for idx, row in df.iterrows():
        row_num = int(base_row_offset + idx + 1)
        trace = SourceTrace(
            file_name=file_name,
            sheet_name=sheet_name,
            row_number=row_num
        )

        raw_cat = row.get(rev_mapping.get("category_or_code", ""))
        cat_or_code = str(raw_cat or "").strip()
        if not cat_or_code:
            continue

        raw_margin = row.get(rev_mapping.get("target_margin_pct", ""))
        margin = parse_number_value(raw_margin, target_pattern) or 0.20
        if margin > 1.0:
            margin = margin / 100.0

        targets.append(TargetMargin(
            category_or_code=cat_or_code,
            target_margin_pct=margin,
            is_category=True,
            source_trace=trace
        ))

    return targets
