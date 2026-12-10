"""Standard schemas and data models for Margin Guard."""

from __future__ import annotations
from datetime import date as dt_date, datetime as dt_datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SheetType(str, Enum):
    SALES_LINES = "sales_lines"
    PURCHASE_LINES = "purchase_lines"
    SUPPLIER_PRICE_LIST = "supplier_price_list"
    TARGET_MARGINS = "target_margins"
    UNKNOWN = "unknown"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FindingType(str, Enum):
    BELOW_TARGET_MARGIN = "BELOW_TARGET_MARGIN"
    NEGATIVE_MARGIN = "NEGATIVE_MARGIN"
    STALE_PRICE = "STALE_PRICE"
    DISCOUNT_ABOVE_POLICY = "DISCOUNT_ABOVE_POLICY"
    THIN_CUSTOMER = "THIN_CUSTOMER"


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class SourceTrace(BaseModel):
    """Traceability metadata back to original file, sheet, and row."""
    file_name: str
    sheet_name: str
    row_number: int

    def __str__(self) -> str:
        return f"{self.file_name} [{self.sheet_name}: Row {self.row_number}]"


class SalesLine(BaseModel):
    """Standardized sales invoice line."""
    line_id: str
    date: dt_date
    invoice_no: str
    customer: str
    product_code: str
    product_name: str
    quantity: float
    unit_price: float
    discount_pct: float = 0.0
    line_total: float
    category: Optional[str] = None
    source_trace: SourceTrace

    @property
    def net_unit_price(self) -> float:
        """Net unit price after invoice line discount."""
        if self.unit_price <= 0:
            return 0.0
        return self.unit_price * (1.0 - (self.discount_pct or 0.0))


class PurchaseLine(BaseModel):
    """Standardized purchase invoice line or supplier price list item."""
    line_id: str
    date: Optional[dt_date] = None
    supplier: str
    product_code: str
    product_name: str
    unit_cost: float
    source_trace: SourceTrace


class TargetMargin(BaseModel):
    """Target margin rule per category or product code."""
    category_or_code: str
    target_margin_pct: float
    is_category: bool = True
    source_trace: Optional[SourceTrace] = None


class ProductCostInfo(BaseModel):
    """Computed cost and lineage for a product."""
    product_code: str
    matched_cost_code: str
    base_cost: float
    true_cost: float
    cost_source: str  # "supplier_price_list", "recent_purchase", or "fallback"
    cost_date: Optional[dt_date] = None
    supplier: Optional[str] = None
    markup_pcts: Dict[str, float] = Field(default_factory=dict)
    source_trace: Optional[SourceTrace] = None


class ProductMatch(BaseModel):
    """Result of matching sales product to purchase/supplier product."""
    sales_code: str
    sales_name: str
    matched_code: str
    matched_name: str
    score: float
    confidence: ConfidenceLevel
    method: str  # "exact_code", "normalized_code", "fuzzy_name", "confirmed_memory"
    confirmed: bool = False


class Finding(BaseModel):
    """Structured, deterministic margin leak finding."""
    id: str
    type: FindingType
    entity_type: str  # "product", "customer", "invoice_line"
    entity_id: str
    entity_name: str
    title: str
    description: str
    severity: Severity
    impact_tl: float
    evidence: Dict[str, Any]
    rule_name: str
    thresholds: Dict[str, Any]
    source_traces: List[SourceTrace] = Field(default_factory=list)
    dismissed: bool = False
    dismiss_reason: Optional[str] = None


class UpdatedPriceRecommendation(BaseModel):
    """Exportable updated price list recommendation."""
    product_code: str
    product_name: str
    current_price: float
    true_cost: float
    cost_source: str
    target_margin_pct: float
    suggested_price: float
    delta_tl: float
    reason: str


class CleaningMetric(BaseModel):
    """Data quality and cleaning log entry."""
    file_name: str
    sheet_name: str
    total_raw_rows: int
    header_row_index: int
    cleaned_rows: int
    subtotal_rows_removed: int
    empty_rows_dropped: int
    number_format_decisions: Dict[str, str] = Field(default_factory=dict)
    date_format_decisions: Dict[str, str] = Field(default_factory=dict)
    notes: List[str] = Field(default_factory=list)
