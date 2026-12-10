"""Margin Guard: Streamlit Web UI for Pricing and Margin Audit."""

from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st
import yaml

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
from margin_guard.schema import ConfidenceLevel, FindingType, Severity, SheetType

# Page configuration
st.set_page_config(
    page_title="Margin Guard — Kar Marjı Denetim Motoru",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .kpi-card {
        background-color: #f8fafc;
        border-radius: 8px;
        padding: 16px;
        border-left: 5px solid #2563eb;
        box-shadow: 0 1px 3px rgba(0,0,0,0.05);
    }
    .badge-critical {
        background-color: #fee2e2;
        color: #991b1b;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: 600;
        font-size: 0.85em;
    }
    .badge-high {
        background-color: #fef3c7;
        color: #92400e;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: 600;
        font-size: 0.85em;
    }
    .badge-medium {
        background-color: #e0f2fe;
        color: #075985;
        padding: 3px 8px;
        border-radius: 4px;
        font-weight: 600;
        font-size: 0.85em;
    }
</style>
""", unsafe_allow_html=True)


# Initialize Session State
if "loaded_sheets" not in st.session_state:
    st.session_state.loaded_sheets = []
if "confirmed_mappings" not in st.session_state:
    st.session_state.confirmed_mappings = {}
if "match_result" not in st.session_state:
    st.session_state.match_result = None
if "analysis_complete" not in st.session_state:
    st.session_state.analysis_complete = False

# Memory singletons
mapping_memory = ColumnMappingMemory()
match_memory = ProductMatchMemory()
dismissal_memory = DismissalMemory()
llm = get_llm_provider()

# -------------------------------------------------------------
# Sidebar Configuration
# -------------------------------------------------------------
st.sidebar.title("🛡️ Margin Guard")
st.sidebar.markdown("**Türk ERP ve Excel Kar Marjı Denetim Motoru**")

st.sidebar.subheader("⚙️ Parametreler & Eşikler")
default_target_margin = st.sidebar.slider(
    "Varsayılan Hedef Kar Marjı (%)", min_value=5, max_value=50, value=20, step=1
) / 100.0

max_allowed_discount = st.sidebar.slider(
    "Azami İzin Verilen İskonto (%)", min_value=5, max_value=40, value=15, step=1
) / 100.0

stale_cost_increase = st.sidebar.slider(
    "Eski Fiyat Maliyet Artış Eşiği (%)", min_value=5, max_value=50, value=10, step=1
) / 100.0

thin_customer_threshold = st.sidebar.slider(
    "Düşük Karlı Müşteri Eşiği (%)", min_value=5, max_value=30, value=12, step=1
) / 100.0

st.sidebar.subheader("🚚 Ek Maliyet Yükleri (Landed Cost)")
cargo_pct = st.sidebar.number_input("Navlun / Kargo Oranı (%)", value=2.0, step=0.5) / 100.0
returns_pct = st.sidebar.number_input("İade / Fire Oranı (%)", value=1.0, step=0.5) / 100.0
terms_pct = st.sidebar.number_input("Vade / Finansman Oranı (%)", value=2.0, step=0.5) / 100.0

st.sidebar.divider()
st.sidebar.subheader("🧠 Hafıza Durumu")
st.sidebar.write(f"• Kayıtlı Kolon Şablonu: **{len(mapping_memory.memory_data.get('exact_fingerprints', {}))}**")
st.sidebar.write(f"• Onaylı Ürün Eşleşmesi: **{len(match_memory.confirmed_matches)}**")
st.sidebar.write(f"• Kapatılan (Dismissed) Bulgu: **{len(dismissal_memory.dismissed)}**")

if st.sidebar.button("🧹 Hafızayı Temizle"):
    try:
        Path("memory/mappings_memory.json").unlink(missing_ok=True)
        Path("memory/matches_memory.json").unlink(missing_ok=True)
        Path("memory/dismissed_findings.json").unlink(missing_ok=True)
        st.sidebar.success("Hafıza sıfırlandı!")
        st.rerun()
    except Exception as e:
        st.sidebar.error(f"Hata: {e}")

st.sidebar.divider()
# Fast Load Demo Button
sample_dir = Path("sample_data")
if sample_dir.exists() and (sample_dir / "sales_invoices.xlsx").exists():
    if st.sidebar.button("📂 Demo Verisi Yükle (Logo / Netsis)"):
        with st.spinner("Örnek ERP verileri yükleniyor ve temizleniyor..."):
            sheets = []
            sheets.extend(ingest_file(sample_dir / "sales_invoices.xlsx"))
            sheets.extend(ingest_file(sample_dir / "purchases_and_costs.xlsx"))
            sheets.extend(ingest_file(sample_dir / "target_margins.xlsx"))
            st.session_state.loaded_sheets = sheets
            st.session_state.analysis_complete = False
            st.success(f"{len(sheets)} sayfa başarıyla yüklendi!")
            st.rerun()

# -------------------------------------------------------------
# Main Content
# -------------------------------------------------------------
st.title("🛡️ Margin Guard — Kar Marjı Kaçak Analizi")
st.markdown(
    "Logo, Netsis, Mikro ve Excel dökümlerindeki fiyatlama hatalarını, maliyet artışı yansıtılmamış eski fiyatları "
    "ve yetkisiz iskontoları otomatik tespit edin."
)

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Dosya Yükleme & Temizleme",
    "2. Kolon Eşleme",
    "3. Ürün Eşleme İncelemesi",
    "4. Kaçak Bulguları & Raporlama"
])

# -------------------------------------------------------------
# TAB 1: File Upload & Ingest
# -------------------------------------------------------------
with tab1:
    st.subheader("📁 ERP ve Excel Dökümlerini Yükleyin")
    uploaded_files = st.file_uploader(
        "Excel (.xlsx, .xls) veya CSV (.csv) dosyalarını seçin",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True
    )

    if uploaded_files:
        if st.button("🚀 Dosyaları İçe Aktar ve Temizle"):
            with st.spinner("Dosya yapıları çözümleniyor, başlıklar ve toplam satırları ayıklanıyor..."):
                all_sheets: List[LoadedSheet] = []
                for uf in uploaded_files:
                    sheets = ingest_file(uf.getvalue(), uf.name)
                    all_sheets.extend(sheets)
                st.session_state.loaded_sheets = all_sheets
                st.session_state.analysis_complete = False
                st.success(f"Toplam {len(all_sheets)} sayfa içe aktarıldı ve temizlendi!")

    if st.session_state.loaded_sheets:
        st.markdown("### 📋 Yüklenen Sayfalar ve Veri Kalitesi Özeti")
        summary_rows = []
        for s in st.session_state.loaded_sheets:
            m = s.metric
            summary_rows.append({
                "Dosya": s.file_name,
                "Sayfa": s.sheet_name,
                "Tahmin Edilen Tür": s.inferred_type.value,
                "Ham Satır": m.total_raw_rows,
                "Temiz Satır": m.cleaned_rows,
                "Başlık Satırı": m.header_row_index + 1,
                "Silinen Toplam Satırı": m.subtotal_rows_removed,
                "Silinen Boş Satır": m.empty_rows_dropped,
            })
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True)

        selected_sheet = st.selectbox(
            "Önizlemek için sayfa seçin:",
            options=range(len(st.session_state.loaded_sheets)),
            format_func=lambda i: f"{st.session_state.loaded_sheets[i].file_name} — {st.session_state.loaded_sheets[i].sheet_name}"
        )
        sheet_to_show = st.session_state.loaded_sheets[selected_sheet]
        st.caption(f"Temizlenmiş Önizleme (İlk 10 satır) — Kolon Sayısı: {len(sheet_to_show.clean_df.columns)}")
        st.dataframe(sheet_to_show.clean_df.head(10), use_container_width=True)

# -------------------------------------------------------------
# TAB 2: Column Mapping
# -------------------------------------------------------------
with tab2:
    st.subheader("🔀 Kolon Eşleme ve Öğrenen Şablon Hafızası")
    st.markdown(
        "Margin Guard, Türkçe ve İngilizce ERP eşanlamlılarını ve fuzzy eşleşmeyi kullanarak kolonları standart "
        "şemaya bağlar. Onaylanan eşlemeler hafızaya kaydedilir ve sonraki dosyalarda otomatik kullanılır."
    )

    if not st.session_state.loaded_sheets:
        st.info("Lütfen önce 1. sekmeden dosya yükleyin veya sol menüden Demo Verisi yükleyin.")
    else:
        for s_idx, sheet in enumerate(st.session_state.loaded_sheets):
            with st.expander(f"📄 {sheet.file_name} — {sheet.sheet_name} (Tür: {sheet.inferred_type.value})", expanded=(s_idx == 0)):
                # Sheet type selector
                chosen_type = st.selectbox(
                    f"Sayfa Türünü Doğrulayın ({sheet.sheet_name})",
                    options=[t.value for t in SheetType if t != SheetType.UNKNOWN],
                    index=[t.value for t in SheetType if t != SheetType.UNKNOWN].index(sheet.inferred_type.value) if sheet.inferred_type != SheetType.UNKNOWN else 0,
                    key=f"type_select_{s_idx}"
                )
                sheet_type = SheetType(chosen_type)

                # Propose mapping
                prop = propose_column_mapping(list(sheet.clean_df.columns), sheet_type, mapping_memory)
                if prop.is_reused_from_memory:
                    st.success("✨ Bu kolon yapısı daha önceki oturumdan hatırlandı (Hafıza eşleşmesi)!")

                valid_targets = [None] + SCHEMA_TARGETS.get(sheet_type, [])
                col_mappings: Dict[str, Optional[str]] = {}

                cols_per_row = 2
                raw_cols = list(sheet.clean_df.columns)
                for i in range(0, len(raw_cols), cols_per_row):
                    ui_cols = st.columns(cols_per_row)
                    for j in range(cols_per_row):
                        if i + j < len(raw_cols):
                            raw_c = raw_cols[i + j]
                            suggested_t = prop.mapping.get(raw_c)
                            conf = prop.confidences.get(raw_c, 0.0)

                            def_idx = valid_targets.index(suggested_t) if suggested_t in valid_targets else 0
                            badge = f" (Güven: %{conf:.0f})" if conf > 0 else ""

                            with ui_cols[j]:
                                chosen = st.selectbox(
                                    f"**{raw_c}**{badge}",
                                    options=valid_targets,
                                    index=def_idx,
                                    key=f"map_{s_idx}_{raw_c}"
                                )
                                col_mappings[raw_c] = chosen

                if st.button(f"💾 Bu Sayfanın Eşlemesini Onayla ve Kaydet", key=f"btn_save_map_{s_idx}"):
                    mapping_memory.remember_mapping(list(sheet.clean_df.columns), sheet_type, col_mappings)
                    st.session_state.confirmed_mappings[f"{sheet.file_name}:{sheet.sheet_name}"] = {
                        "sheet_type": sheet_type,
                        "mapping": col_mappings
                    }
                    st.success("Eşleme onaylandı ve gelecekteki dosyalar için hafızaya kaydedildi!")

# -------------------------------------------------------------
# TAB 3: Product Matching Review
# -------------------------------------------------------------
with tab3:
    st.subheader("🔍 Ürün Eşleme ve Güven Dereceleri")
    st.markdown(
        "Satış faturalarındaki ürünler, tedarikçi maliyet kayıtlarıyla kademeli olarak eşleştirilir: "
        "*(1) Tam Kod -> (2) Normalize Kod -> (3) RapidFuzz İsim Benzerliği*. "
        "Yalnızca yüksek güvenilirlikli eşleşmeler doğrudan kullanılır; şüpheli eşleşmeler aşağıda incelemenize sunulur."
    )

    if not st.session_state.loaded_sheets:
        st.info("Lütfen önce dosya yükleyin.")
    else:
        # Pre-process lines if not done
        sales_lines: List[Any] = []
        cost_products: List[Any] = []

        for sheet in st.session_state.loaded_sheets:
            key = f"{sheet.file_name}:{sheet.sheet_name}"
            map_data = st.session_state.confirmed_mappings.get(key)
            if not map_data:
                # Auto-propose if user hasn't manually clicked confirm
                p = propose_column_mapping(list(sheet.clean_df.columns), sheet.inferred_type, mapping_memory)
                mapping = p.mapping
                sheet_type = sheet.inferred_type
            else:
                mapping = map_data["mapping"]
                sheet_type = map_data["sheet_type"]

            if sheet_type == SheetType.SALES_LINES:
                lines = build_sales_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
                sales_lines.extend(lines)
            elif sheet_type in (SheetType.PURCHASE_LINES, SheetType.SUPPLIER_PRICE_LIST):
                p_lines = build_purchase_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
                for item in p_lines:
                    cost_products.append((item.product_code, item.product_name))

        if sales_lines and cost_products:
            sales_prods = list({(l.product_code, l.product_name) for l in sales_lines})
            match_res = match_products(sales_prods, cost_products, memory=match_memory)
            st.session_state.match_result = match_res

            c1, c2, c3 = st.columns(3)
            with c1:
                st.metric("Otomatik Kabul (Yüksek Güven)", len(match_res.auto_matches))
            with c2:
                st.metric("İnceleme Gereken (Orta/Düşük Güven)", len(match_res.needs_review))
            with c3:
                st.metric("Eşleşmeyen Ürünler", len(match_res.unmatched))

            if match_res.needs_review:
                st.markdown("#### ⚠️ İnceleme Bekleyen Ürün Eşleşmeleri")
                for nr_idx, m in enumerate(match_res.needs_review):
                    with st.container():
                        col_a, col_b, col_c = st.columns([3, 3, 2])
                        with col_a:
                            st.write(f"**Satış Ürünü:** {m.sales_code} — {m.sales_name}")
                        with col_b:
                            st.write(f"**Aday Maliyet:** {m.matched_code} — {m.matched_name}")
                            st.caption(f"Skor: %{m.score:.1f} | Yöntem: {m.method}")
                        with col_c:
                            b1, b2 = st.columns(2)
                            with b1:
                                if st.button("✅ Onayla", key=f"conf_m_{nr_idx}"):
                                    match_memory.confirm_match(m.sales_code, m.matched_code, m.matched_name)
                                    st.success("Eşleşme onaylandı!")
                                    st.rerun()
                            with b2:
                                if st.button("❌ Reddet", key=f"rej_m_{nr_idx}"):
                                    match_memory.reject_match(m.sales_code, m.matched_code)
                                    st.info("Eşleşme reddedildi.")
                                    st.rerun()
                        st.divider()
            else:
                st.success("Tüm ürünler yüksek güvenle otomatik eşleşti veya hafızadan çözümlendi.")

# -------------------------------------------------------------
# TAB 4: Analysis, Findings & Report
# -------------------------------------------------------------
with tab4:
    st.subheader("📊 Fiyatlama ve Marj Kaçakları Raporu")

    if not st.session_state.loaded_sheets:
        st.info("Analizi çalıştırmak için lütfen önce dosya yükleyin.")
    else:
        if st.button("🔎 Denetim Motorunu Çalıştır", type="primary"):
            st.session_state.analysis_complete = True

        if st.session_state.analysis_complete:
            with st.spinner("5 kural işletiliyor, TL kayıpları hesaplanıyor ve mükerrerlikler arındırılıyor..."):
                # 1. Build objects
                sales_lines = []
                supplier_price_list = []
                purchase_invoices = []
                targets = []
                cost_products = []

                for sheet in st.session_state.loaded_sheets:
                    key = f"{sheet.file_name}:{sheet.sheet_name}"
                    map_data = st.session_state.confirmed_mappings.get(key)
                    if not map_data:
                        p = propose_column_mapping(list(sheet.clean_df.columns), sheet.inferred_type, mapping_memory)
                        mapping = p.mapping
                        sheet_type = sheet.inferred_type
                    else:
                        mapping = map_data["mapping"]
                        sheet_type = map_data["sheet_type"]

                    if sheet_type == SheetType.SALES_LINES:
                        sales_lines.extend(build_sales_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name))
                    elif sheet_type == SheetType.SUPPLIER_PRICE_LIST:
                        p_list = build_purchase_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
                        supplier_price_list.extend(p_list)
                        cost_products.extend([(p.product_code, p.product_name) for p in p_list])
                    elif sheet_type == SheetType.PURCHASE_LINES:
                        p_invs = build_purchase_lines(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name)
                        purchase_invoices.extend(p_invs)
                        cost_products.extend([(p.product_code, p.product_name) for p in p_invs])
                    elif sheet_type == SheetType.TARGET_MARGINS:
                        targets.extend(build_target_margins(sheet.clean_df, mapping, sheet.file_name, sheet.sheet_name))

                # 2. Matching
                sales_prods = list({(l.product_code, l.product_name) for l in sales_lines})
                match_res = match_products(sales_prods, cost_products, memory=match_memory)
                st.session_state.match_result = match_res

                # 3. Costing
                cost_engine = CostEngine(
                    supplier_price_list=supplier_price_list,
                    purchase_invoices=purchase_invoices,
                    cargo_pct=cargo_pct,
                    returns_pct=returns_pct,
                    payment_terms_pct=terms_pct,
                    default_margin_for_fallback=default_target_margin
                )

                # 4. Rules
                thresholds_config = {
                    "default_target_margin_pct": default_target_margin,
                    "max_allowed_discount_pct": max_allowed_discount,
                    "stale_price_cost_increase_pct": stale_cost_increase,
                    "thin_customer_margin_pct": thin_customer_threshold,
                }
                raw_findings = execute_all_rules(
                    sales_lines=sales_lines,
                    cost_engine=cost_engine,
                    matches=match_res.auto_matches,
                    targets=targets,
                    config_thresholds=thresholds_config
                )

                # 5. Impact & Ranking
                impact_report = deduplicate_and_rank_findings(
                    findings=raw_findings,
                    dismissal_memory=dismissal_memory,
                    filter_dismissed=True
                )

                # Price Recommendations
                price_recs = generate_price_recommendations(
                    sales_lines, cost_engine, match_res.auto_matches, targets, default_target_margin
                )

            # Executive KPI Cards
            k1, k2, k3, k4 = st.columns(4)
            with k1:
                st.metric("🚨 Arındırılmış Risk Tutarı", f"{impact_report.total_deduplicated_impact_tl:,.2f} TL")
            with k2:
                st.metric("📊 Ham Toplam Kaçak Tutarı", f"{impact_report.total_raw_impact_tl:,.2f} TL")
            with k3:
                st.metric("🔍 Tespit Edilen Kaçak Sayısı", f"{len(impact_report.findings)} adet")
            with k4:
                crit_count = impact_report.findings_by_severity.get("CRITICAL", 0) + impact_report.findings_by_severity.get("HIGH", 0)
                st.metric("⚠️ Kritik / Yüksek Kaçak", f"{crit_count} adet")

            st.caption(f"ℹ️ {impact_report.deduplication_methodology}")

            # Export Buttons
            st.divider()
            c_exp1, c_exp2 = st.columns(2)
            with c_exp1:
                all_metrics = [s.metric for s in st.session_state.loaded_sheets]
                excel_bytes = generate_excel_report(
                    impact_report, price_recs, match_res, all_metrics
                )
                st.download_button(
                    label="📥 Denetim Raporunu İndir (Excel - 5 Sayfa)",
                    data=excel_bytes,
                    file_name="margin_guard_denetim_raporu.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

            with c_exp2:
                csv_bytes = export_updated_price_list_csv(price_recs)
                st.download_button(
                    label="📥 Güncellenmiş Fiyat Listesini İndir (CSV)",
                    data=csv_bytes,
                    file_name="guncellenmis_fiyat_listesi.csv",
                    mime="text/csv",
                    use_container_width=True
                )

            st.divider()

            # Filters for findings
            f_col1, f_col2 = st.columns(2)
            with f_col1:
                type_filter = st.multiselect(
                    "Kural Türüne Göre Filtrele",
                    options=[t.value for t in FindingType],
                    default=[t.value for t in FindingType]
                )
            with f_col2:
                sev_filter = st.multiselect(
                    "Şiddet Seviyesine Göre Filtrele",
                    options=[s.value for s in Severity],
                    default=[s.value for s in Severity]
                )

            filtered_findings = [
                f for f in impact_report.findings
                if f.type.value in type_filter and f.severity.value in sev_filter
            ]

            st.markdown(f"### 📋 Sıralı Kaçak Bulguları ({len(filtered_findings)} adet)")

            # Render ranked findings list
            for idx, f in enumerate(filtered_findings):
                badge_class = f"badge-{f.severity.value.lower()}"
                exp_title = f"#{idx + 1} | {f.title} — Risk: {f.impact_tl:,.2f} TL"

                with st.expander(exp_title, expanded=(idx < 3)):
                    col_info, col_act = st.columns([4, 1])
                    with col_info:
                        st.markdown(f"**Şiddet:** <span class='{badge_class}'>{f.severity.value}</span> | **Kural:** `{f.rule_name}` | **Varlık:** `{f.entity_name}` ({f.entity_id})", unsafe_allow_html=True)

                        # Plain language explanation from LLM provider (offline/deterministic)
                        explanation = llm.explain_finding(f)
                        st.info(f"💡 **İş Analizi:** {explanation}")

                        # Evidence metrics
                        st.markdown("**Hesaplama Kanıtları (Evidence):**")
                        ev_df = pd.DataFrame([f.evidence])
                        st.dataframe(ev_df, use_container_width=True)

                        # Source traces
                        trace_strs = [str(t) for t in f.source_traces]
                        st.caption(f"📍 **İzlenebilirlik (Kaynak Satırlar):** {', '.join(trace_strs)}")

                    with col_act:
                        st.write("**İşlem:**")
                        dismiss_reason = st.text_input("Gerekçe", placeholder="Örn: Özel kampanya", key=f"reason_{f.id}")
                        if st.button("🚫 Kapat (Dismiss)", key=f"dismiss_{f.id}"):
                            dismissal_memory.dismiss(f.id, dismiss_reason or "Kullanıcı tarafından kapatıldı")
                            st.success("Bulgu kapatıldı ve hafızaya kaydedildi!")
                            st.rerun()

            # Price list preview table
            st.divider()
            st.markdown("### 🏷️ Güncellenmiş Fiyat Listesi Önerileri")
            recs_df = pd.DataFrame([{
                "Ürün Kodu": r.product_code,
                "Ürün Adı": r.product_name,
                "Mevcut Ortalama Fiyat": f"{r.current_price:,.2f} TL",
                "Nihai Maliyet": f"{r.true_cost:,.2f} TL",
                "Maliyet Kaynağı": r.cost_source,
                "Hedef Marj": f"%{r.target_margin_pct * 100:.1f}",
                "Önerilen Yeni Fiyat": f"{r.suggested_price:,.2f} TL",
                "Fark": f"{r.delta_tl:,.2f} TL",
                "Gerekçe": r.reason
            } for r in price_recs[:50]])
            st.dataframe(recs_df, use_container_width=True)
