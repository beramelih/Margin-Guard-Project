"""FastAPI backend server for Margin Guard."""

from __future__ import annotations
import io
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from margin_guard.costing import CostEngine
from margin_guard.impact import DismissalMemory, deduplicate_and_rank_findings
from margin_guard.ingest import LoadedSheet, ingest_file
from margin_guard.llm import get_llm_provider
from margin_guard.mapping import (
    ColumnMappingMemory,
    SCHEMA_TARGETS,
    build_purchase_lines,
    build_sales_lines,
    build_target_margins,
    propose_column_mapping,
)
from margin_guard.matching import ProductMatchMemory, match_products
from margin_guard.report import (
    export_updated_price_list_csv,
    generate_excel_report,
    generate_price_recommendations,
)
from margin_guard.rules import execute_all_rules
from margin_guard.schema import FindingType, Severity, SheetType

app = FastAPI(title="Margin Guard API", version="1.0.0")

# Enable CORS for local Vite / frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session state for loaded data
STATE: Dict[str, Any] = {
    "loaded_sheets": [],
    "sales_lines": [],
    "supplier_price_list": [],
    "purchase_invoices": [],
    "targets": [],
    "match_result": None,
    "cost_engine": None,
    "impact_report": None,
    "price_recommendations": [],
    "config": {
        "default_target_margin_pct": 0.20,
        "max_allowed_discount_pct": 0.15,
        "stale_price_cost_increase_pct": 0.10,
        "thin_customer_margin_pct": 0.12,
        "cargo_pct": 0.02,
        "returns_pct": 0.01,
        "payment_terms_pct": 0.02,
    }
}

mapping_memory = ColumnMappingMemory()
match_memory = ProductMatchMemory()
dismissal_memory = DismissalMemory()
llm = get_llm_provider()


# -------------------------------------------------------------
# Pydantic Request Models
# -------------------------------------------------------------
class MappingConfirmRequest(BaseModel):
    sheet_name: str
    file_name: str
    sheet_type: str
    columns: List[str]
    mapping: Dict[str, Optional[str]]


class ProductMatchConfirmRequest(BaseModel):
    sales_code: str
    matched_code: str
    matched_name: str
    action: str  # "confirm" or "reject"


class DismissFindingRequest(BaseModel):
    finding_id: str
    reason: str


class ConfigUpdateRequest(BaseModel):
    default_target_margin_pct: Optional[float] = None
    max_allowed_discount_pct: Optional[float] = None
    stale_price_cost_increase_pct: Optional[float] = None
    thin_customer_margin_pct: Optional[float] = None
    cargo_pct: Optional[float] = None
    returns_pct: Optional[float] = None
    payment_terms_pct: Optional[float] = None


# -------------------------------------------------------------
# Internal Pipeline Helper
# -------------------------------------------------------------
def run_pipeline() -> Dict[str, Any]:
    """Execute end-to-end analysis on currently loaded sheets."""
    cfg = STATE["config"]
    sheets: List[LoadedSheet] = STATE["loaded_sheets"]

    sales_lines = []
    supplier_price_list = []
    purchase_invoices = []
    targets = []
    cost_products = []

    for sheet in sheets:
        prop = propose_column_mapping(list(sheet.clean_df.columns), sheet.inferred_type, mapping_memory)
        mapping = prop.mapping
        stype = sheet.inferred_type

        if stype == SheetType.SALES_LINES:
            lines = build_sales_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
            sales_lines.extend(lines)
        elif stype == SheetType.SUPPLIER_PRICE_LIST:
            p_list = build_purchase_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
            supplier_price_list.extend(p_list)
            cost_products.extend([(p.product_code, p.product_name) for p in p_list])
        elif stype == SheetType.PURCHASE_LINES:
            p_invs = build_purchase_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
            purchase_invoices.extend(p_invs)
            cost_products.extend([(p.product_code, p.product_name) for p in p_invs])
        elif stype == SheetType.TARGET_MARGINS:
            targets.extend(build_target_margins(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name))

    # Product matching
    sales_prods = list({(l.product_code, l.product_name) for l in sales_lines})
    match_res = match_products(sales_prods, cost_products, memory=match_memory)

    # Costing
    cost_engine = CostEngine(
        supplier_price_list=supplier_price_list,
        purchase_invoices=purchase_invoices,
        cargo_pct=cfg["cargo_pct"],
        returns_pct=cfg["returns_pct"],
        payment_terms_pct=cfg["payment_terms_pct"],
        default_margin_for_fallback=cfg["default_target_margin_pct"]
    )

    # Rules
    raw_findings = execute_all_rules(
        sales_lines=sales_lines,
        cost_engine=cost_engine,
        matches=match_res.auto_matches,
        targets=targets,
        config_thresholds=cfg
    )

    # Impact Ranking
    impact_report = deduplicate_and_rank_findings(
        findings=raw_findings,
        dismissal_memory=dismissal_memory,
        filter_dismissed=True
    )

    # Price Recommendations
    price_recs = generate_price_recommendations(
        sales_lines, cost_engine, match_res.auto_matches, targets, cfg["default_target_margin_pct"]
    )

    STATE["sales_lines"] = sales_lines
    STATE["supplier_price_list"] = supplier_price_list
    STATE["purchase_invoices"] = purchase_invoices
    STATE["targets"] = targets
    STATE["match_result"] = match_res
    STATE["cost_engine"] = cost_engine
    STATE["impact_report"] = impact_report
    STATE["price_recommendations"] = price_recs

    # Compute Executive Financial Visualizations
    total_revenue = sum(l.line_total for l in sales_lines)
    total_cost = sum(
        cost_engine.get_cost_for_product(l.product_code, match_res.auto_matches.get(l.product_code)).true_cost * l.quantity
        for l in sales_lines
    )
    avg_actual_margin = ((total_revenue - total_cost) / total_revenue) if total_revenue > 0 else 0.0

    # 1. Category Loss breakdown
    cat_stats: Dict[str, Dict[str, float]] = {}
    for l in sales_lines:
        cat = l.category or "Diğer"
        st = cat_stats.setdefault(cat, {"revenue": 0.0, "cost": 0.0, "loss": 0.0, "leaks": 0})
        st["revenue"] += l.line_total
        cost_info = cost_engine.get_cost_for_product(l.product_code, match_res.auto_matches.get(l.product_code))
        st["cost"] += cost_info.true_cost * l.quantity

    for f in impact_report.findings:
        # find category
        prod = next((l for l in sales_lines if l.product_code == f.entity_id), None)
        cat = prod.category if prod and prod.category else "Diğer"
        if cat in cat_stats:
            cat_stats[cat]["loss"] += f.impact_tl
            cat_stats[cat]["leaks"] += 1

    category_loss_chart = []
    for cat, data in cat_stats.items():
        m_pct = ((data["revenue"] - data["cost"]) / data["revenue"]) if data["revenue"] > 0 else 0.0
        category_loss_chart.append({
            "category": cat,
            "revenue_tl": round(data["revenue"], 2),
            "loss_tl": round(data["loss"], 2),
            "margin_pct": round(m_pct * 100, 1),
            "leak_count": int(data["leaks"])
        })
    category_loss_chart.sort(key=lambda x: -x["loss_tl"])

    # 2. Supplier Loss / Stale Price impact
    supplier_stats: Dict[str, Dict[str, Any]] = {}
    for p in supplier_price_list + purchase_invoices:
        sup = p.supplier or "Bilinmeyen Tedarikçi"
        supplier_stats.setdefault(sup, {"supplier": sup, "loss_tl": 0.0, "stale_count": 0, "products": set()})
        supplier_stats[sup]["products"].add(p.product_code)

    for f in impact_report.findings:
        if f.type == FindingType.STALE_PRICE:
            # trace supplier
            for sup, s_data in supplier_stats.items():
                if f.entity_id in s_data["products"]:
                    s_data["loss_tl"] += f.impact_tl
                    s_data["stale_count"] += 1

    supplier_loss_chart = [
        {
            "supplier": s["supplier"],
            "loss_tl": round(s["loss_tl"], 2),
            "stale_count": s["stale_count"],
            "product_count": len(s["products"])
        }
        for s in supplier_stats.values()
    ]
    supplier_loss_chart.sort(key=lambda x: -x["loss_tl"])

    # 3. Monthly Leak Trend
    monthly_stats: Dict[str, Dict[str, float]] = {}
    for l in sales_lines:
        m_str = l.date.strftime("%Y-%m")
        ms = monthly_stats.setdefault(m_str, {"revenue": 0.0, "loss": 0.0, "leaks": 0})
        ms["revenue"] += l.line_total

    for f in impact_report.findings:
        d_val = f.evidence.get("date") or f.evidence.get("increase_date")
        if d_val:
            try:
                m_str = d_val[:7]
                if m_str in monthly_stats:
                    monthly_stats[m_str]["loss"] += f.impact_tl
                    monthly_stats[m_str]["leaks"] += 1
            except Exception:
                pass

    monthly_trend_chart = [
        {
            "month": m,
            "revenue_tl": round(data["revenue"], 2),
            "loss_tl": round(data["loss"], 2),
            "leak_count": int(data["leaks"])
        }
        for m, data in sorted(monthly_stats.items())
    ]

    # 4. Rule Breakdown
    rule_breakdown_chart = [
        {
            "rule": k,
            "label": {
                "NEGATIVE_MARGIN": "Maliyet Altı Satış (Negatif Marj)",
                "BELOW_TARGET_MARGIN": "Hedef Marj Altında Satış",
                "STALE_PRICE": "Yansıtılmamış Maliyet Artışı (Eski Fiyat)",
                "DISCOUNT_ABOVE_POLICY": "Yetki Aşımı İskonto",
                "THIN_CUSTOMER": "Düşük Karlı Müşteri (Thin Account)"
            }.get(k, k),
            "count": v,
            "impact_tl": round(sum(f.impact_tl for f in impact_report.findings if f.type.value == k), 2)
        }
        for k, v in impact_report.findings_by_type.items()
    ]
    rule_breakdown_chart.sort(key=lambda x: -x["impact_tl"])

    # Findings formatted with AI plain-language explanation
    formatted_findings = []
    for f in impact_report.findings:
        explanation = llm.explain_finding(f)
        formatted_findings.append({
            "id": f.id,
            "type": f.type.value,
            "severity": f.severity.value,
            "entity_type": f.entity_type,
            "entity_id": f.entity_id,
            "entity_name": f.entity_name,
            "title": f.title,
            "description": f.description,
            "explanation": explanation,
            "impact_tl": f.impact_tl,
            "evidence": f.evidence,
            "source_traces": [str(t) for t in f.source_traces],
            "dismissed": f.dismissed,
            "dismiss_reason": f.dismiss_reason
        })

    # Updated Prices
    formatted_prices = [
        {
            "product_code": r.product_code,
            "product_name": r.product_name,
            "current_price": r.current_price,
            "true_cost": r.true_cost,
            "cost_source": r.cost_source,
            "target_margin_pct": r.target_margin_pct,
            "suggested_price": r.suggested_price,
            "delta_tl": r.delta_tl,
            "reason": r.reason
        }
        for r in price_recs
    ]

    # Uncertain matches
    uncertain_matches = [
        {
            "sales_code": m.sales_code,
            "sales_name": m.sales_name,
            "matched_code": m.matched_code,
            "matched_name": m.matched_name,
            "score": m.score,
            "confidence": m.confidence.value,
            "method": m.method
        }
        for m in match_res.needs_review
    ]

    return {
        "kpis": {
            "total_deduplicated_risk_tl": impact_report.total_deduplicated_impact_tl,
            "total_raw_risk_tl": impact_report.total_raw_impact_tl,
            "total_leaks_count": len(impact_report.findings),
            "critical_count": impact_report.findings_by_severity.get("CRITICAL", 0),
            "high_count": impact_report.findings_by_severity.get("HIGH", 0),
            "medium_count": impact_report.findings_by_severity.get("MEDIUM", 0),
            "total_sales_revenue_tl": round(total_revenue, 2),
            "total_purchases_cost_tl": round(total_cost, 2),
            "average_actual_margin_pct": round(avg_actual_margin * 100, 2),
            "deduplication_methodology": impact_report.deduplication_methodology,
        },
        "charts": {
            "category_loss": category_loss_chart,
            "supplier_loss": supplier_loss_chart[:10],
            "monthly_trend": monthly_trend_chart,
            "rule_breakdown": rule_breakdown_chart
        },
        "findings": formatted_findings,
        "price_recommendations": formatted_prices,
        "uncertain_matches": uncertain_matches,
        "memory_stats": {
            "mappings_count": len(mapping_memory.memory_data.get("exact_fingerprints", {})),
            "matches_count": len(match_memory.confirmed_matches),
            "dismissals_count": len(dismissal_memory.dismissed)
        }
    }


# -------------------------------------------------------------
# API Endpoints
# -------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "app": "Margin Guard", "version": "1.0.0"}


@app.get("/api/config")
def get_config():
    return STATE["config"]


@app.post("/api/config")
def update_config(req: ConfigUpdateRequest):
    for k, v in req.model_dump(exclude_unset=True).items():
        if v is not None:
            STATE["config"][k] = v
    if STATE["loaded_sheets"]:
        return run_pipeline()
    return STATE["config"]


@app.post("/api/demo")
def load_demo():
    """Load pre-generated demo ERP files and run analysis immediately."""
    sample_dir = Path("sample_data")
    if not (sample_dir / "sales_invoices.xlsx").exists():
        from sample_data.generate_sample_data import generate_sample_dataset
        generate_sample_dataset()

    sheets = []
    sheets.extend(ingest_file(sample_dir / "sales_invoices.xlsx"))
    sheets.extend(ingest_file(sample_dir / "purchases_and_costs.xlsx"))
    sheets.extend(ingest_file(sample_dir / "target_margins.xlsx"))

    STATE["loaded_sheets"] = sheets
    return run_pipeline()


@app.post("/api/reset")
def reset_state():
    """Reset loaded files and analysis state."""
    STATE["loaded_sheets"] = []
    STATE["sales_lines"] = []
    STATE["supplier_price_list"] = []
    STATE["purchase_invoices"] = []
    STATE["targets"] = []
    STATE["match_result"] = None
    STATE["cost_engine"] = None
    STATE["impact_report"] = None
    STATE["price_recommendations"] = []
    return {"status": "reset"}


@app.post("/api/upload")
async def upload_files(files: List[UploadFile] = File(...), reset: bool = True):
    """Upload multiple Excel or CSV files, clean headers & subtotals."""
    if reset:
        STATE["loaded_sheets"] = []
    new_sheets: List[LoadedSheet] = []

    for f in files:
        contents = await f.read()
        sheets = ingest_file(contents, f.filename)
        new_sheets.extend(sheets)

    STATE["loaded_sheets"].extend(new_sheets)

    # Return summary of loaded sheets
    res = []
    for idx, s in enumerate(STATE["loaded_sheets"]):
        prop = propose_column_mapping(list(s.clean_df.columns), s.inferred_type, mapping_memory)
        res.append({
            "id": idx,
            "file_name": s.file_name,
            "sheet_name": s.sheet_name,
            "inferred_type": s.inferred_type.value,
            "raw_rows": s.metric.total_raw_rows,
            "clean_rows": s.metric.cleaned_rows,
            "header_row_index": s.metric.header_row_index,
            "subtotals_removed": s.metric.subtotal_rows_removed,
            "empty_rows_dropped": s.metric.empty_rows_dropped,
            "columns": list(s.clean_df.columns),
            "proposed_mapping": prop.mapping,
            "confidences": prop.confidences,
            "is_memory_reused": prop.is_reused_from_memory,
            "sample_rows": s.clean_df.head(5).to_dict(orient="records")
        })

    return {"sheets": res}


@app.post("/api/analyze")
def analyze():
    """Trigger full Margin Guard pipeline on loaded files."""
    if not STATE["loaded_sheets"]:
        raise HTTPException(status_code=400, detail="No files uploaded or loaded.")
    return run_pipeline()


@app.post("/api/dismiss")
def dismiss_finding(req: DismissFindingRequest):
    """Dismiss a finding with user reason."""
    dismissal_memory.dismiss(req.finding_id, req.reason)
    if STATE["loaded_sheets"]:
        return run_pipeline()
    return {"status": "dismissed", "finding_id": req.finding_id}


@app.post("/api/matching/confirm")
def confirm_match(req: ProductMatchConfirmRequest):
    """Confirm or reject an uncertain product match."""
    if req.action == "confirm":
        match_memory.confirm_match(req.sales_code, req.matched_code, req.matched_name)
    else:
        match_memory.reject_match(req.sales_code, req.matched_code)

    if STATE["loaded_sheets"]:
        return run_pipeline()
    return {"status": "ok"}


@app.get("/api/export/excel")
def export_excel():
    """Download the 5-sheet OpenPyXL Audit Report."""
    if not STATE.get("impact_report"):
        raise HTTPException(status_code=400, detail="Analysis not yet run.")

    all_metrics = [s.metric for s in STATE["loaded_sheets"]]
    excel_bytes = generate_excel_report(
        impact_report=STATE["impact_report"],
        price_recommendations=STATE["price_recommendations"],
        match_result=STATE["match_result"],
        cleaning_metrics=all_metrics
    )

    return Response(
        content=excel_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=margin_guard_denetim_raporu.xlsx"}
    )


@app.get("/api/export/csv")
def export_csv():
    """Download updated price recommendations CSV."""
    if not STATE.get("price_recommendations"):
        raise HTTPException(status_code=400, detail="Price recommendations not yet generated.")

    csv_bytes = export_updated_price_list_csv(STATE["price_recommendations"])
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=guncellenmis_fiyat_listesi.csv"}
    )


# Serve built React frontend if available
from fastapi.staticfiles import StaticFiles

frontend_dist = Path(__file__).parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
