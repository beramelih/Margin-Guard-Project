"""End-to-end integration test on realistic messy ERP sample data."""

import json
from pathlib import Path
import pytest
import yaml

from margin_guard.costing import CostEngine
from margin_guard.impact import deduplicate_and_rank_findings
from margin_guard.ingest import ingest_file
from margin_guard.mapping import (
    build_purchase_lines,
    build_sales_lines,
    build_target_margins,
    propose_column_mapping,
)
from margin_guard.matching import match_products
from margin_guard.report import export_updated_price_list_csv, generate_excel_report, generate_price_recommendations
from margin_guard.rules import execute_all_rules
from margin_guard.schema import FindingType, SheetType


def test_end_to_end_pipeline():
    sample_dir = Path(__file__).parent.parent / "sample_data"
    gt_file = sample_dir / "ground_truth.json"

    assert gt_file.exists(), "Ground truth file missing. Run sample_data/generate_sample_data.py first."
    with open(gt_file, "r", encoding="utf-8") as f:
        ground_truth = json.load(f)

    injected_below_target = set(ground_truth["below_target_products"])
    injected_stale_prices = set(ground_truth["stale_price_products"])
    injected_discount_custs = set(ground_truth["excessive_discount_customers"])

    # 1. Ingest files
    sales_sheets = ingest_file(sample_dir / "sales_invoices.xlsx")
    purchase_sheets = ingest_file(sample_dir / "purchases_and_costs.xlsx")
    target_sheets = ingest_file(sample_dir / "target_margins.xlsx")

    assert len(sales_sheets) == 1
    assert len(purchase_sheets) == 2
    assert len(target_sheets) == 1

    # 2. Column Mapping & Schema conversion
    # Sales lines
    sales_sheet = sales_sheets[0]
    sales_prop = propose_column_mapping(list(sales_sheet.clean_df.columns), SheetType.SALES_LINES)
    sales_lines = build_sales_lines(
        sales_sheet.clean_df, sales_prop.mapping, sales_sheet.file_name, sales_sheet.sheet_name
    )
    assert len(sales_lines) > 500, f"Expected >500 sales lines, got {len(sales_lines)}"

    # Purchases & Costs
    supplier_price_list = []
    purchase_invoices = []
    cost_products = []

    for ps in purchase_sheets:
        if "fiyat" in ps.sheet_name.lower():
            p_map = propose_column_mapping(list(ps.clean_df.columns), SheetType.SUPPLIER_PRICE_LIST)
            supplier_price_list = build_purchase_lines(
                ps.clean_df, p_map.mapping, ps.file_name, ps.sheet_name
            )
            for item in supplier_price_list:
                cost_products.append((item.product_code, item.product_name))
        else:
            p_map = propose_column_mapping(list(ps.clean_df.columns), SheetType.PURCHASE_LINES)
            purchase_invoices = build_purchase_lines(
                ps.clean_df, p_map.mapping, ps.file_name, ps.sheet_name
            )
            for item in purchase_invoices:
                cost_products.append((item.product_code, item.product_name))

    # Targets
    tgt_sheet = target_sheets[0]
    tgt_map = propose_column_mapping(list(tgt_sheet.clean_df.columns), SheetType.TARGET_MARGINS)
    target_margins = build_target_margins(
        tgt_sheet.clean_df, tgt_map.mapping, tgt_sheet.file_name, tgt_sheet.sheet_name
    )
    assert len(target_margins) >= 4

    # 3. Product Matching
    sales_prods = list({(line.product_code, line.product_name) for line in sales_lines})
    match_result = match_products(sales_prods, cost_products)
    matches_dict = match_result.auto_matches

    # 4. Costing
    cost_engine = CostEngine(
        supplier_price_list=supplier_price_list,
        purchase_invoices=purchase_invoices,
        cargo_pct=0.02,
        returns_pct=0.01,
        payment_terms_pct=0.02
    )

    # 5. Rules Execution
    config_thresholds = {
        "default_target_margin_pct": 0.20,
        "max_allowed_discount_pct": 0.15,
        "stale_price_cost_increase_pct": 0.10,
        "thin_customer_margin_pct": 0.12,
    }

    raw_findings = execute_all_rules(
        sales_lines=sales_lines,
        cost_engine=cost_engine,
        matches=matches_dict,
        targets=target_margins,
        config_thresholds=config_thresholds
    )

    # 6. Impact Ranking & De-duplication
    impact_report = deduplicate_and_rank_findings(raw_findings)
    assert len(impact_report.findings) > 0
    assert impact_report.total_deduplicated_impact_tl > 0

    # 7. Ground Truth Verification
    # (a) Check below-target / negative-margin products recall (>= 90%)
    flagged_below_target = {
        f.entity_id for f in impact_report.findings
        if f.type in (FindingType.BELOW_TARGET_MARGIN, FindingType.NEGATIVE_MARGIN)
    }
    found_below_target = injected_below_target.intersection(flagged_below_target)
    recall_below_target = len(found_below_target) / len(injected_below_target)
    print(f"\n[E2E] Below-target products recall: {len(found_below_target)}/{len(injected_below_target)} ({recall_below_target * 100:.1f}%)")
    assert recall_below_target >= 0.90, f"Below target recall too low: {recall_below_target:.2%}"

    # (b) Check stale price products recall (>= 90%)
    flagged_stale = {
        f.entity_id for f in impact_report.findings
        if f.type == FindingType.STALE_PRICE
    }
    found_stale = injected_stale_prices.intersection(flagged_stale)
    recall_stale = len(found_stale) / len(injected_stale_prices)
    print(f"[E2E] Stale price products recall: {len(found_stale)}/{len(injected_stale_prices)} ({recall_stale * 100:.1f}%)")
    assert recall_stale >= 0.90, f"Stale price recall too low: {recall_stale:.2%}"

    # (c) Check excessive discount customers recall (100%)
    flagged_discount_custs = {
        f.entity_id for f in impact_report.findings
        if f.type == FindingType.DISCOUNT_ABOVE_POLICY
    }
    found_discount_custs = injected_discount_custs.intersection(flagged_discount_custs)
    print(f"[E2E] Excessive discount customers: {len(found_discount_custs)}/{len(injected_discount_custs)}")
    assert len(found_discount_custs) == len(injected_discount_custs)

    # (d) Precision / False positive check:
    # Ensure normal products (when sold to standard policy-compliant customers) are not flagged as negative margin leaks
    normal_products = {f"STK-{i:04d}" for i in range(50, 150)}
    flagged_as_negative_standard_customers = {
        f.entity_id for f in impact_report.findings
        if f.type == FindingType.NEGATIVE_MARGIN
        and f.evidence.get("customer") not in injected_discount_custs
    }
    false_positives = normal_products.intersection(flagged_as_negative_standard_customers)
    assert len(false_positives) == 0, f"Found unexpected negative margin false positives: {false_positives}"

    # 8. Report & CSV Export generation check
    price_recs = generate_price_recommendations(sales_lines, cost_engine, matches_dict, target_margins)
    all_metrics = [s.metric for s in sales_sheets + purchase_sheets + target_sheets]

    excel_bytes = generate_excel_report(impact_report, price_recs, match_result, all_metrics)
    assert len(excel_bytes) > 5000, "Excel report was not generated properly."

    csv_bytes = export_updated_price_list_csv(price_recs)
    assert len(csv_bytes) > 1000, "CSV price list export was not generated properly."
    print("[E2E] Excel report and CSV export generated successfully.")
