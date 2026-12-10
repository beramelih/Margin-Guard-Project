# 🛡️ Margin Guard (MVP)

**Margin Guard** is an autonomous pricing and margin leak detection engine built for distributors dealing with messy Excel/CSV exports from Turkish ERP systems (Logo, Netsis, Mikro) and manual price lists.

---

## 🚀 Key Features

1. **Robust Turkish ERP Ingestion & Cleaning (`ingest.py`, `clean.py`)**:
   - Handles `.xlsx`, `.xls`, `.csv` with auto-detection of encodings (`utf-8`, `utf-8-sig`, `cp1254`, `iso-8859-9`, `latin1`) and delimiters (`;`, `,`, tab).
   - Real header row heuristic: detects headers beneath ERP company title rows, timestamps, and empty cells.
   - Subtotal row filtering: cleans out rows with *"Toplam"*, *"Genel Toplam"*, *"Ara Toplam"*, *"Total"*.
   - Majority-voting number parsing: auto-detects Turkish (`1.250,50`) vs. English (`1,250.50`) formats per column.
   - Full Turkish casing normalization: handles `İ`/`ı` and `I`/`i` conversions preserving dotted/dotless distinctions.
   - Sheet classification: identifies `sales_lines`, `purchase_lines`, `supplier_price_list`, or `target_margins`.

2. **Persistent Memory Layer (`memory/`)**:
   - **Column Mapping Memory (`mappings_memory.json`)**: Column set fingerprints (SHA-256) remember verified column mappings so distributors are never prompted twice for identical structures.
   - **Product Match Memory (`matches_memory.json`)**: Confirmed product matches are persisted and take priority in future runs.
   - **Dismissal Memory (`dismissed_findings.json`)**: Dismissed findings with reasons (e.g., *"authorized promotional campaign"*) are suppressed across subsequent runs.

3. **Multi-Tier Product Matching (`matching.py`)**:
   - Cascade order: `(1) Confirmed Memory -> (2) Exact Code -> (3) Normalized Code -> (4) RapidFuzz Name Similarity`.
   - Confidence tiers: High matches are accepted automatically; Medium and Low matches are flagged for human review.

4. **3-Tier Costing with Landed Cost Adders (`costing.py`)**:
   - Priority: `1. Current supplier price list -> 2. Most recent purchase invoice -> 3. Fallback cost`.
   - Incorporates configurable landed cost adders: Cargo/Logistics %, Returns/Spoilage %, and Payment Terms/Financing %.

5. **Deterministic Rules Engine (`rules.py`)**:
   - `BELOW_TARGET_MARGIN`: Selling below category or product target margin.
   - `NEGATIVE_MARGIN`: Selling below true landed cost (Critical severity).
   - `STALE_PRICE`: Supplier cost rose by $\ge 10\%$ but sales prices remained unadjusted.
   - `DISCOUNT_ABOVE_POLICY`: Transaction discount exceeds company ceiling (e.g. 15%).
   - `THIN_CUSTOMER`: Customer overall gross margin is below threshold (e.g. 12%).

6. **Impact Estimation & De-duplication (`impact.py`)**:
   - Calculates exact TL loss per leak: $(\text{Target Price} - \text{Actual Price}) \times \text{Quantity}$.
   - De-duplication methodology: Prevents double-counting when multiple rules hit the same line (applies maximum loss per line) and offsets customer aggregate leaks against individual lines.

7. **Reports & Exports (`report.py`)**:
   - Excel Audit Report (5 sheets): *Özet & KPI*, *Tüm Kaçaklar*, *İnceleme Gerekenler*, *Veri Kalitesi*, *Güncellenmiş Fiyat Listesi*.
   - Updated Price List CSV export for direct ERP upload.
   - Complete audit trail tracing every number back to source file, sheet, and row.

8. **Isolated & Optional LLM Interface (`llm.py`)**:
   - 100% offline, deterministic fallback (`OfflineFakeLLMProvider`) ensuring zero crashes without API keys.
   - Strict guarantee: LLMs never calculate or invent numbers; only write plain-language explanations of already-computed findings.

---

## 📂 Project Structure

```
margin_guard_project/
├── margin_guard/
│   ├── __init__.py
│   ├── clean.py            # Structure detection, Turkish casing, number & date parsing
│   ├── costing.py          # Landed cost calculation & 3-tier cost resolution
│   ├── impact.py           # TL impact estimation, ranking & de-duplication
│   ├── ingest.py           # Multi-format workbook loader (.xlsx, .xls, .csv)
│   ├── llm.py             # Optional LLM interface with offline template fallback
│   ├── mapping.py          # Turkish/English synonym mapping & fingerprint memory
│   ├── matching.py         # Cascade product matching (exact, normalized, RapidFuzz)
│   ├── report.py           # 5-sheet Excel audit workbook & CSV exporter
│   ├── rules.py            # 5 deterministic margin leak rules
│   └── schema.py           # Standard Pydantic schemas and typed data models
├── memory/                 # Local persistent JSON memory files
│   ├── dismissed_findings.json
│   ├── mappings_memory.json
│   └── matches_memory.json
├── sample_data/
│   ├── generate_sample_data.py   # Realistic messy ERP generator with ground truth
│   ├── ground_truth.json
│   ├── purchases_and_costs.xlsx
│   ├── sales_invoices.xlsx
│   └── target_margins.xlsx
├── tests/
│   ├── test_clean.py       # Unit tests for clean.py
│   ├── test_e2e.py         # End-to-end integration test (>90% recall assert)
│   └── test_rules.py       # Unit tests for each of the 5 rules
├── frontend/               # React + Tailwind + Vite Enterprise ERP UI
│   ├── src/
│   │   ├── AirbnbRiskSlider.jsx  # Dual-handle TL risk filter with soundwave histogram
│   │   ├── App.jsx               # Main ERP dashboard, upload, mapping & matching views
│   │   └── index.css
│   └── package.json
├── app.py                  # Streamlit Web User Interface
├── server.py               # FastAPI backend & static frontend host
├── config.yaml             # Default business thresholds and landed cost settings
├── .gitignore
└── README.md
```

---

## 🛠️ Installation & Setup

### 1. Requirements
- Python 3.11+
- Node.js 18+ & npm (only required if modifying/building the React frontend)
- Virtual environment or conda environment

### 2. Install Dependencies
```bash
pip install pandas openpyxl rapidfuzz pydantic pytest streamlit pyyaml fastapi uvicorn python-multipart
```

*(Optional — for building the React frontend)*:
```bash
cd frontend
npm install
npm run build
```

---

## 🧪 Running the Tests

To run the full unit and end-to-end test suite:

```bash
PYTHONPATH=. pytest -v
```

This verifies:
- Turkish character normalization and case conversion (`İ`/`ı`/`I`/`i`).
- Number parsing (Turkish `1.250,50` and English `1,250.50`).
- Date parsing and day-first majority detection.
- Header row detection beneath ERP title banners.
- Removal of subtotal and grand total rows.
- Individual unit tests for each of the 5 deterministic rules.
- End-to-end verification asserting **100% recall** of injected leaks on sample data with **0 false positives**.

---

## 💻 Running the Applications

### Option A: Modern Enterprise ERP Dashboard (React + Tailwind + FastAPI)
Provides the full **Executive ERP Dashboard** with an off-white & sky-blue corporate design, interactive Recharts visualizations, live parameter tuning, Airbnb-style TL risk range slider with soundwave histogram, and 1-click report downloads:

```bash
# Start the FastAPI backend (serves both API and built React frontend on port 8000)
python server.py
```
Open **`http://localhost:8000`** in your browser.

*(Optional for Frontend Development with Hot Reloading)*:
```bash
cd frontend
npm run dev
```

---

### Option B: Streamlit Web App
Launch the lightweight Streamlit application:

```bash
streamlit run app.py
```

### Key UI Features:
1. **Executive Financial Dashboard**: Real-time KPI cards with contextual info tooltips for de-duplicated TL at risk, catalog margin erosion, and actionable leak counts.
2. **Interactive Visualizations**:
   - **Kategori Bazında Kar Kaçağı Dağılımı**: Bar chart comparing category leak losses.
   - **Tedarikçi Maliyet Artışı & Eski Fiyat Etkisi**: Bar chart of suppliers with un-adjusted cost jumps.
   - **Aylık Kaçak Trendi**: 12-month area chart showing leak spikes across quarters.
   - **Kaçak Türü Dağılımı**: Breakdown across the 5 deterministic rules.
3. **Actionable Findings Triage & Risk Slider**: Side-by-side Turkish-normalized search, severity/rule filters, interactive dual-handle TL risk range slider with 48-bar soundwave distribution, plain-language explanations, Turkish evidence cards, source file/row traces, and 1-click dismissal into persistent memory.
4. **Fiyat Revizyon Önerileri**: Interactive price list revamp station with recommended unit prices and unit delta lift.
5. **İnceleme Bekleyen Eşleşmeler**: Review uncertain product matches with 1-click confirmation or rejection saved to memory.

---

## ⚙️ Configuration & Defaults (`config.yaml`)

| Setting | Default Value | Description |
|---|---|---|
| `default_target_margin_pct` | `0.20` (20%) | Default gross margin target when not specified |
| `max_allowed_discount_pct` | `0.15` (15%) | Company discount ceiling triggering policy violation |
| `stale_price_cost_increase_pct`| `0.10` (10%) | Supplier cost increase threshold triggering stale price check |
| `stale_price_days_window` | `45` days | Grace period for distributor sales prices to adjust |
| `thin_customer_margin_pct` | `0.12` (12%) | Aggregate customer margin threshold |
| `cargo_pct` | `0.02` (2%) | Inbound shipping landed cost adder |
| `returns_pct` | `0.01` (1%) | Spoilage / returns landed cost adder |
| `payment_terms_pct` | `0.02` (2%) | Cost of financing & terms adder |
