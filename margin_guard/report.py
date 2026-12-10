"""Excel and CSV report generation module for Margin Guard."""

from __future__ import annotations
import io
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from margin_guard.impact import ImpactReport
from margin_guard.matching import MatchResult
from margin_guard.schema import (
    CleaningMetric,
    Finding,
    ProductCostInfo,
    ProductMatch,
    SalesLine,
    TargetMargin,
    UpdatedPriceRecommendation,
)


def generate_price_recommendations(
    sales_lines: List[SalesLine],
    cost_engine: Any,
    matches: Dict[str, ProductMatch],
    targets: List[TargetMargin],
    default_target_margin: float = 0.20
) -> List[UpdatedPriceRecommendation]:
    """Generate suggested prices for all sold products to hit target margins."""
    from margin_guard.rules import get_target_margin_pct

    # Aggregate sales by product
    prod_sales: Dict[str, Dict[str, Any]] = {}
    for line in sales_lines:
        data = prod_sales.setdefault(line.product_code, {
            "name": line.product_name,
            "category": line.category,
            "total_qty": 0.0,
            "total_rev": 0.0,
        })
        data["total_qty"] += line.quantity
        data["total_rev"] += (line.net_unit_price * line.quantity)

    recommendations: List[UpdatedPriceRecommendation] = []

    for p_code, data in prod_sales.items():
        avg_curr_price = (data["total_rev"] / data["total_qty"]) if data["total_qty"] > 0 else 0.0
        match = matches.get(p_code)
        cost_info: ProductCostInfo = cost_engine.get_cost_for_product(
            sales_code=p_code,
            match=match,
            fallback_unit_price=avg_curr_price
        )

        true_cost = cost_info.true_cost
        target_pct = get_target_margin_pct(p_code, data["category"], targets, default_target_margin)

        # Suggested price: cost / (1 - target_margin)
        suggested_price = (true_cost / (1.0 - target_pct)) if target_pct < 1.0 else (true_cost * 1.25)
        suggested_price = round(suggested_price, 2)
        delta_tl = round(suggested_price - avg_curr_price, 2)

        reason = "Hedef marja ulaşılamıyor (fiyat revizyonu gerekli)" if delta_tl > 0 else "Fiyat hedef marjı koruyor"
        if avg_curr_price < true_cost:
            reason = "ACİL: Mevcut satış fiyatı maliyetin altında (negatif marj)"

        recommendations.append(UpdatedPriceRecommendation(
            product_code=p_code,
            product_name=data["name"],
            current_price=round(avg_curr_price, 2),
            true_cost=round(true_cost, 2),
            cost_source=cost_info.cost_source,
            target_margin_pct=round(target_pct, 4),
            suggested_price=suggested_price,
            delta_tl=delta_tl,
            reason=reason
        ))

    # Sort so products requiring largest price increase are first
    recommendations.sort(key=lambda x: -x.delta_tl)
    return recommendations


def export_updated_price_list_csv(
    recommendations: List[UpdatedPriceRecommendation],
    output_path: Optional[Union[str, Path]] = None
) -> bytes:
    """Export updated price recommendations as a clean CSV."""
    import csv

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([
        "Ürün Kodu",
        "Ürün Adı",
        "Mevcut Ortalama Satış Fiyatı (TL)",
        "Nihai Maliyet (TL)",
        "Maliyet Kaynağı",
        "Hedef Marj %",
        "Önerilen Yeni Fiyat (TL)",
        "Fark (TL)",
        "Gerekçe"
    ])

    for r in recommendations:
        writer.writerow([
            r.product_code,
            r.product_name,
            f"{r.current_price:.2f}",
            f"{r.true_cost:.2f}",
            r.cost_source,
            f"%{r.target_margin_pct * 100:.1f}",
            f"{r.suggested_price:.2f}",
            f"{r.delta_tl:.2f}",
            r.reason
        ])

    csv_bytes = output.getvalue().encode("utf-8-sig")
    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(csv_bytes)

    return csv_bytes


def generate_excel_report(
    impact_report: ImpactReport,
    price_recommendations: List[UpdatedPriceRecommendation],
    match_result: MatchResult,
    cleaning_metrics: List[CleaningMetric],
    output_path: Optional[Union[str, Path]] = None
) -> bytes:
    """
    Generate professional multi-sheet Excel audit report:
      1. Summary (KPIs, De-duplicated TL at risk, Top 10 leaks)
      2. All Findings (Every leak with evidence and exact file/row traces)
      3. Needs Review (Uncertain product matches & mappings)
      4. Data Quality (Ingestion, header detection & subtotal removal logs)
      5. Updated Price List (Actionable price corrections)
    """
    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    # Styles
    navy_fill = PatternFill(start_color="1A365D", end_color="1A365D", fill_type="solid")
    teal_fill = PatternFill(start_color="2B6CB0", end_color="2B6CB0", fill_type="solid")
    light_fill = PatternFill(start_color="EBF8FF", end_color="EBF8FF", fill_type="solid")
    warn_fill = PatternFill(start_color="FFF5F5", end_color="FFF5F5", fill_type="solid")

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    bold_font = Font(name="Calibri", size=11, bold=True)
    regular_font = Font(name="Calibri", size=10)
    title_font = Font(name="Calibri", size=16, bold=True, color="1A365D")
    kpi_val_font = Font(name="Calibri", size=14, bold=True, color="2B6CB0")

    thin_border = Border(
        left=Side(style="thin", color="D2D6DC"),
        right=Side(style="thin", color="D2D6DC"),
        top=Side(style="thin", color="D2D6DC"),
        bottom=Side(style="thin", color="D2D6DC")
    )

    # -------------------------------------------------------------
    # Sheet 1: Summary
    # -------------------------------------------------------------
    ws_summary = wb.create_sheet(title="Özet & KPI")
    ws_summary.views.sheetView[0].showGridLines = True

    ws_summary["A1"] = "MARGIN GUARD — KAR MARJI DENETİM RAPORU"
    ws_summary["A1"].font = title_font

    ws_summary["A3"] = "Genel Portföy Göstergeleri"
    ws_summary["A3"].font = bold_font

    kpis = [
        ("Toplam Risk Altındaki Tutar (Arındırılmış)", f"{impact_report.total_deduplicated_impact_tl:,.2f} TL"),
        ("Brüt Toplam Kaçak Tutarı (Ham)", f"{impact_report.total_raw_impact_tl:,.2f} TL"),
        ("Toplam Tespit Edilen Kaçak Sayısı", f"{len(impact_report.findings):,} adet"),
        ("Kritik Seviye Kaçaklar", f"{impact_report.findings_by_severity.get('CRITICAL', 0):,} adet"),
        ("Yüksek Seviye Kaçaklar", f"{impact_report.findings_by_severity.get('HIGH', 0):,} adet"),
    ]

    for r_idx, (label, val) in enumerate(kpis, start=4):
        ws_summary[f"A{r_idx}"] = label
        ws_summary[f"A{r_idx}"].font = regular_font
        ws_summary[f"B{r_idx}"] = val
        ws_summary[f"B{r_idx}"].font = kpi_val_font
        ws_summary[f"A{r_idx}"].border = thin_border
        ws_summary[f"B{r_idx}"].border = thin_border

    # De-duplication methodology note
    ws_summary["A10"] = "Mükerrerlik Önleme Metodolojisi:"
    ws_summary["A10"].font = bold_font
    ws_summary["A11"] = impact_report.deduplication_methodology
    ws_summary["A11"].font = regular_font

    # Top 10 Leaks
    ws_summary["A13"] = "En Yüksek Zarar Veren İlk 10 Fiyatlama Kaçağı"
    ws_summary["A13"].font = bold_font

    top_headers = ["Sıra", "Kural Türü", "Varlık", "Açıklama", "Şiddet", "Risk Tutarı (TL)"]
    for c_idx, h in enumerate(top_headers, start=1):
        cell = ws_summary.cell(row=14, column=c_idx, value=h)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    top_10 = impact_report.findings[:10]
    for r_offset, f in enumerate(top_10, start=15):
        ws_summary.cell(row=r_offset, column=1, value=r_offset - 14).border = thin_border
        ws_summary.cell(row=r_offset, column=2, value=f.type.value).border = thin_border
        ws_summary.cell(row=r_offset, column=3, value=f.entity_name).border = thin_border
        ws_summary.cell(row=r_offset, column=4, value=f.title).border = thin_border
        ws_summary.cell(row=r_offset, column=5, value=f.severity.value).border = thin_border
        imp_cell = ws_summary.cell(row=r_offset, column=6, value=f.impact_tl)
        imp_cell.number_format = "#,##0.00"
        imp_cell.border = thin_border

    # -------------------------------------------------------------
    # Sheet 2: All Findings
    # -------------------------------------------------------------
    ws_findings = wb.create_sheet(title="Tüm Kaçaklar")
    ws_findings.views.sheetView[0].showGridLines = True

    finding_headers = [
        "Bulgu ID", "Kural Türü", "Şiddet", "Varlık Türü", "Kod", "Varlık Adı",
        "Risk Tutarı (TL)", "Başlık", "Kanıt Özeti", "Kaynak İzlenebilirlik"
    ]
    for c_idx, h in enumerate(finding_headers, start=1):
        cell = ws_findings.cell(row=1, column=c_idx, value=h)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r_idx, f in enumerate(impact_report.findings, start=2):
        traces_str = " | ".join(str(t) for t in f.source_traces[:3])
        evidence_str = ", ".join(f"{k}: {v}" for k, v in f.evidence.items())

        ws_findings.cell(row=r_idx, column=1, value=f.id).border = thin_border
        ws_findings.cell(row=r_idx, column=2, value=f.type.value).border = thin_border
        ws_findings.cell(row=r_idx, column=3, value=f.severity.value).border = thin_border
        ws_findings.cell(row=r_idx, column=4, value=f.entity_type).border = thin_border
        ws_findings.cell(row=r_idx, column=5, value=f.entity_id).border = thin_border
        ws_findings.cell(row=r_idx, column=6, value=f.entity_name).border = thin_border
        c_imp = ws_findings.cell(row=r_idx, column=7, value=f.impact_tl)
        c_imp.number_format = "#,##0.00"
        c_imp.border = thin_border
        ws_findings.cell(row=r_idx, column=8, value=f.title).border = thin_border
        ws_findings.cell(row=r_idx, column=9, value=evidence_str).border = thin_border
        ws_findings.cell(row=r_idx, column=10, value=traces_str).border = thin_border

    # -------------------------------------------------------------
    # Sheet 3: Needs Review
    # -------------------------------------------------------------
    ws_review = wb.create_sheet(title="İnceleme Gerekenler")
    ws_review.views.sheetView[0].showGridLines = True

    review_headers = [
        "Satış Ürün Kodu", "Satış Ürün Adı", "Önerilen Maliyet Kodu",
        "Önerilen Maliyet Adı", "Benzerlik Skoru", "Güven Seviyesi", "Eşleme Yöntemi"
    ]
    for c_idx, h in enumerate(review_headers, start=1):
        cell = ws_review.cell(row=1, column=c_idx, value=h)
        cell.fill = teal_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r_idx, m in enumerate(match_result.needs_review, start=2):
        ws_review.cell(row=r_idx, column=1, value=m.sales_code).border = thin_border
        ws_review.cell(row=r_idx, column=2, value=m.sales_name).border = thin_border
        ws_review.cell(row=r_idx, column=3, value=m.matched_code).border = thin_border
        ws_review.cell(row=r_idx, column=4, value=m.matched_name).border = thin_border
        ws_review.cell(row=r_idx, column=5, value=m.score).border = thin_border
        ws_review.cell(row=r_idx, column=6, value=m.confidence.value).border = thin_border
        ws_review.cell(row=r_idx, column=7, value=m.method).border = thin_border

    # -------------------------------------------------------------
    # Sheet 4: Data Quality
    # -------------------------------------------------------------
    ws_dq = wb.create_sheet(title="Veri Kalitesi")
    ws_dq.views.sheetView[0].showGridLines = True

    dq_headers = [
        "Dosya Adı", "Sayfa Adı", "Ham Satır", "Başlık Satırı İndeksi",
        "Temizlenmiş Satır", "Toplam Satırları Silindi", "Boş Satır Silindi", "Notlar"
    ]
    for c_idx, h in enumerate(dq_headers, start=1):
        cell = ws_dq.cell(row=1, column=c_idx, value=h)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r_idx, metric in enumerate(cleaning_metrics, start=2):
        ws_dq.cell(row=r_idx, column=1, value=metric.file_name).border = thin_border
        ws_dq.cell(row=r_idx, column=2, value=metric.sheet_name).border = thin_border
        ws_dq.cell(row=r_idx, column=3, value=metric.total_raw_rows).border = thin_border
        ws_dq.cell(row=r_idx, column=4, value=metric.header_row_index).border = thin_border
        ws_dq.cell(row=r_idx, column=5, value=metric.cleaned_rows).border = thin_border
        ws_dq.cell(row=r_idx, column=6, value=metric.subtotal_rows_removed).border = thin_border
        ws_dq.cell(row=r_idx, column=7, value=metric.empty_rows_dropped).border = thin_border
        ws_dq.cell(row=r_idx, column=8, value="; ".join(metric.notes)).border = thin_border

    # -------------------------------------------------------------
    # Sheet 5: Updated Price List
    # -------------------------------------------------------------
    ws_prices = wb.create_sheet(title="Güncellenmiş Fiyat Listesi")
    ws_prices.views.sheetView[0].showGridLines = True

    price_headers = [
        "Ürün Kodu", "Ürün Adı", "Mevcut Satış Fiyatı (TL)", "Nihai Maliyet (TL)",
        "Maliyet Kaynağı", "Hedef Marj %", "Önerilen Yeni Fiyat (TL)", "Fark (TL)", "Gerekçe"
    ]
    for c_idx, h in enumerate(price_headers, start=1):
        cell = ws_prices.cell(row=1, column=c_idx, value=h)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r_idx, pr in enumerate(price_recommendations, start=2):
        ws_prices.cell(row=r_idx, column=1, value=pr.product_code).border = thin_border
        ws_prices.cell(row=r_idx, column=2, value=pr.product_name).border = thin_border
        c3 = ws_prices.cell(row=r_idx, column=3, value=pr.current_price)
        c3.number_format = "#,##0.00"
        c3.border = thin_border
        c4 = ws_prices.cell(row=r_idx, column=4, value=pr.true_cost)
        c4.number_format = "#,##0.00"
        c4.border = thin_border
        ws_prices.cell(row=r_idx, column=5, value=pr.cost_source).border = thin_border
        c6 = ws_prices.cell(row=r_idx, column=6, value=pr.target_margin_pct)
        c6.number_format = "0.0%"
        c6.border = thin_border
        c7 = ws_prices.cell(row=r_idx, column=7, value=pr.suggested_price)
        c7.number_format = "#,##0.00"
        c7.border = thin_border
        c8 = ws_prices.cell(row=r_idx, column=8, value=pr.delta_tl)
        c8.number_format = "#,##0.00"
        c8.border = thin_border
        ws_prices.cell(row=r_idx, column=9, value=pr.reason).border = thin_border

    # Auto-adjust column widths for all sheets
    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or "")
                if len(val) > max_len:
                    max_len = len(val)
            ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 60)

    # Output
    excel_stream = io.BytesIO()
    wb.save(excel_stream)
    excel_bytes = excel_stream.getvalue()

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(excel_bytes)

    return excel_bytes
