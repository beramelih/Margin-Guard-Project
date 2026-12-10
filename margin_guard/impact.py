"""Lira (TL) impact estimation, ranking, and de-duplication engine."""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from margin_guard.schema import Finding, FindingType, Severity


class DismissalMemory:
    """Stores user-dismissed findings with their reasons to prevent re-alerting."""

    def __init__(self, memory_dir: str = "memory", memory_file: str = "dismissed_findings.json"):
        self.memory_dir = Path(memory_dir)
        self.memory_file = self.memory_dir / memory_file
        self.dismissed: Dict[str, Dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        if self.memory_file.exists():
            try:
                with open(self.memory_file, "r", encoding="utf-8") as f:
                    self.dismissed = json.load(f)
            except Exception:
                pass

    def save(self) -> None:
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        with open(self.memory_file, "w", encoding="utf-8") as f:
            json.dump(self.dismissed, f, ensure_ascii=False, indent=2)

    def is_dismissed(self, finding_id: str) -> bool:
        return finding_id in self.dismissed

    def get_dismissal_reason(self, finding_id: str) -> Optional[str]:
        entry = self.dismissed.get(finding_id)
        return entry.get("reason") if entry else None

    def dismiss(self, finding_id: str, reason: str) -> None:
        from datetime import datetime
        self.dismissed[finding_id] = {
            "reason": reason,
            "timestamp": datetime.now().isoformat()
        }
        self.save()

    def undismiss(self, finding_id: str) -> None:
        if finding_id in self.dismissed:
            del self.dismissed[finding_id]
            self.save()


class ImpactReport:
    """Structured result containing ranked findings and de-duplicated impact totals."""

    def __init__(
        self,
        findings: List[Finding],
        total_raw_impact_tl: float,
        total_deduplicated_impact_tl: float,
        deduplication_methodology: str,
        findings_by_type: Dict[str, int],
        findings_by_severity: Dict[str, int],
    ):
        self.findings = findings
        self.total_raw_impact_tl = total_raw_impact_tl
        self.total_deduplicated_impact_tl = total_deduplicated_impact_tl
        self.deduplication_methodology = deduplication_methodology
        self.findings_by_type = findings_by_type
        self.findings_by_severity = findings_by_severity


def deduplicate_and_rank_findings(
    findings: List[Finding],
    dismissal_memory: Optional[DismissalMemory] = None,
    filter_dismissed: bool = True
) -> ImpactReport:
    """
    Ranks findings by descending TL impact and computes a de-duplicated total.

    Double-Counting Prevention Methodology:
    ---------------------------------------
    When multiple rules fire on the exact same invoice line (for example,
    a high discount causes both DISCOUNT_ABOVE_POLICY and BELOW_TARGET_MARGIN,
    or NEGATIVE_MARGIN):
      1. We map line-level findings by their primary line trace (file:sheet:row).
      2. For each unique line, the rule with the highest TL loss is chosen as
         the primary line impact. Secondary overlapping rules on that line are
         credited 0 net incremental impact to the portfolio total.
      3. For aggregate entity rules (THIN_CUSTOMER, STALE_PRICE):
         We compare the customer's aggregate leak against the sum of that customer's
         individual line leaks, preventing the customer leak from adding duplicate
         losses already accounted for by individual lines.
    """
    if dismissal_memory is None:
        dismissal_memory = DismissalMemory()

    processed_findings: List[Finding] = []

    for f in findings:
        if dismissal_memory.is_dismissed(f.id):
            f.dismissed = True
            f.dismiss_reason = dismissal_memory.get_dismissal_reason(f.id)
            if not filter_dismissed:
                processed_findings.append(f)
        else:
            processed_findings.append(f)

    # Sort primarily by impact_tl descending, secondarily by Severity
    severity_order = {
        Severity.CRITICAL: 0,
        Severity.HIGH: 1,
        Severity.MEDIUM: 2,
        Severity.LOW: 3,
    }

    ranked_findings = sorted(
        processed_findings,
        key=lambda x: (-x.impact_tl, severity_order.get(x.severity, 99))
    )

    # Compute de-duplicated portfolio impact
    line_max_impact: Dict[str, float] = {}
    stale_product_impact: Dict[str, float] = {}
    customer_aggregate_impact: Dict[str, float] = {}
    customer_line_impact: Dict[str, float] = {}

    total_raw_impact = 0.0

    for f in ranked_findings:
        total_raw_impact += f.impact_tl

        # Group by line traces
        if f.type in (FindingType.NEGATIVE_MARGIN, FindingType.BELOW_TARGET_MARGIN, FindingType.DISCOUNT_ABOVE_POLICY):
            cust = str(f.evidence.get("customer", ""))
            for trace in f.source_traces:
                trace_key = f"{trace.file_name}:{trace.sheet_name}:{trace.row_number}"
                current_max = line_max_impact.get(trace_key, 0.0)
                if f.impact_tl > current_max:
                    line_max_impact[trace_key] = f.impact_tl
                if cust:
                    customer_line_impact[cust] = customer_line_impact.get(cust, 0.0) + f.impact_tl

        elif f.type == FindingType.STALE_PRICE:
            stale_product_impact[f.entity_id] = max(
                stale_product_impact.get(f.entity_id, 0.0), f.impact_tl
            )

        elif f.type == FindingType.THIN_CUSTOMER:
            customer_aggregate_impact[f.entity_id] = f.impact_tl

    # Sum of unique line leaks
    sum_unique_lines = sum(line_max_impact.values())

    # Incremental customer leaks beyond already counted line leaks
    sum_incremental_customers = 0.0
    for cust, agg_leak in customer_aggregate_impact.items():
        existing_line_leak = customer_line_impact.get(cust, 0.0)
        if agg_leak > existing_line_leak:
            sum_incremental_customers += (agg_leak - existing_line_leak)

    sum_stale_prices = sum(stale_product_impact.values())

    total_deduplicated_impact = round(
        sum_unique_lines + sum_incremental_customers + sum_stale_prices, 2
    )
    total_raw_impact = round(total_raw_impact, 2)

    # Metrics breakdowns
    by_type: Dict[str, int] = {}
    by_severity: Dict[str, int] = {}
    for f in ranked_findings:
        by_type[f.type.value] = by_type.get(f.type.value, 0) + 1
        by_severity[f.severity.value] = by_severity.get(f.severity.value, 0) + 1

    methodology = (
        "Max-per-line de-duplication: For invoice lines triggering multiple rules "
        "(e.g., negative margin and excessive discount), only the maximum loss per line "
        "is counted toward the portfolio total. Customer aggregate leaks only add "
        "incremental margin gap not already captured by individual line leaks."
    )

    return ImpactReport(
        findings=ranked_findings,
        total_raw_impact_tl=total_raw_impact,
        total_deduplicated_impact_tl=total_deduplicated_impact,
        deduplication_methodology=methodology,
        findings_by_type=by_type,
        findings_by_severity=by_severity,
    )
