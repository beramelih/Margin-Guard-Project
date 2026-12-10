import React, { useState, useEffect, useMemo } from 'react';
import {
  ShieldAlert,
  AlertTriangle,
  TrendingDown,
  DollarSign,
  Download,
  Upload,
  RefreshCw,
  FileSpreadsheet,
  CheckCircle2,
  XCircle,
  Layers,
  Search,
  Filter,
  BarChart3,
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  SlidersHorizontal,
  FileText,
  Briefcase,
  UploadCloud,
  ArrowRight,
  ArrowLeft,
  Trash2,
  Check,
  FileCheck2,
  Sparkles,
  Info,
  Tag,
  Building2,
  RotateCcw,
  Sliders
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  AreaChart,
  Area
} from 'recharts';
import AirbnbRiskSlider from './AirbnbRiskSlider';

// Natural ERP Palette (Soft, executive, no neon)
const NATURAL_COLORS = ['#e11d48', '#d97706', '#0284c7', '#475569', '#059669', '#7c3aed'];

const SCHEMA_OPTIONS = {
  sales_lines: [
    { value: 'date', label: 'Tarih' },
    { value: 'invoice_no', label: 'Fatura No' },
    { value: 'customer', label: 'Cari / Müşteri' },
    { value: 'product_code', label: 'Stok Kodu' },
    { value: 'product_name', label: 'Ürün Adı' },
    { value: 'quantity', label: 'Miktar' },
    { value: 'unit_price', label: 'Birim Fiyat' },
    { value: 'discount_pct', label: 'İskonto %' },
    { value: 'line_total', label: 'Satır Tutarı' },
    { value: 'category', label: 'Kategori' },
  ],
  supplier_price_list: [
    { value: 'supplier', label: 'Tedarikçi' },
    { value: 'product_code', label: 'Stok Kodu' },
    { value: 'product_name', label: 'Ürün Adı' },
    { value: 'unit_cost', label: 'Alış / Liste Fiyatı' },
    { value: 'date', label: 'Yürürlük Tarihi' },
  ],
  purchase_lines: [
    { value: 'date', label: 'Fatura Tarihi' },
    { value: 'supplier', label: 'Tedarikçi' },
    { value: 'product_code', label: 'Stok Kodu' },
    { value: 'product_name', label: 'Ürün Adı' },
    { value: 'unit_cost', label: 'Birim Alış Fiyatı' },
  ],
  target_margins: [
    { value: 'category_or_code', label: 'Kategori veya Kod' },
    { value: 'target_margin_pct', label: 'Hedef Kar Marjı %' },
  ]
};

// Turkish translations for evidence keys (no underscores, clean business titles)
const EVIDENCE_LABELS = {
  invoice_no: 'Fatura No',
  date: 'Fatura Tarihi',
  customer: 'Cari / Müşteri',
  product_code: 'Stok Kodu',
  product_name: 'Ürün Adı',
  quantity: 'Satış Miktarı',
  unit_price: 'Birim Satış Fiyatı',
  discount_pct: 'Uygulanan İskonto',
  net_unit_price: 'Net Satış Fiyatı',
  base_cost: 'Ham Alış Maliyeti',
  true_cost: 'Nihai Maliyet (Landed)',
  cost_source: 'Maliyet Kaynağı',
  margin_pct: 'Gerçekleşen Kar Marjı',
  loss_per_unit: 'Birim Başına Zarar',
  actual_margin_pct: 'Gerçekleşen Kar Marjı',
  target_margin_pct: 'Hedef Kar Marjı',
  target_unit_price: 'Hedef Satış Fiyatı',
  price_gap_per_unit: 'Birim Fiyat Farkı',
  old_cost: 'Eski Alış Maliyeti',
  new_cost: 'Yeni Alış Maliyeti',
  cost_increase_pct: 'Maliyet Artış Oranı',
  increase_date: 'Maliyet Artış Tarihi',
  avg_sales_price_before: 'Artış Öncesi Fiyat',
  avg_sales_price_after: 'Artış Sonrası Fiyat',
  units_sold_after_increase: 'Sonraki Satış Adedi',
  suggested_price: 'Önerilen Satış Fiyatı',
  list_unit_price: 'Liste Satış Fiyatı',
  max_allowed_discount_pct: 'Azami İzinli İskonto',
  excess_discount_pct: 'Yetki Aşımı İskonto',
  line_total: 'Satır Satış Tutarı',
  total_revenue: 'Toplam Satış Cirosu',
  total_cost: 'Toplam Satış Maliyeti',
  threshold_margin_pct: 'Eşik Marj Oranı',
  invoice_count: 'Fatura Sayısı',
  line_count: 'Toplam Satır Sayısı',
};

// Format evidence values cleanly (percentages, currency, dates)
const formatEvidenceValue = (key, val) => {
  if (val === null || val === undefined) return '-';
  if (typeof val === 'number') {
    if (key.includes('pct') || key.includes('margin')) {
      return `%${(val * 100).toFixed(1)}`;
    }
    if (key.includes('price') || key.includes('cost') || key.includes('total') || key.includes('revenue') || key.includes('loss') || key.includes('gap')) {
      return `${val.toLocaleString('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} TL`;
    }
    return val.toLocaleString('tr-TR');
  }
  if (typeof val === 'string' && /^\d{4}-\d{2}-\d{2}/.test(val)) {
    const parts = val.slice(0, 10).split('-');
    return `${parts[2]}.${parts[1]}.${parts[0]}`;
  }
  return String(val);
};

// Turkish-aware string normalizer for search (handles İ/i, I/ı, ğ/g, etc.)
const normalizeSearchText = (text) => {
  if (!text) return '';
  return String(text)
    .replace(/İ/g, 'i')
    .replace(/I/g, 'ı')
    .replace(/ı/g, 'i')
    .replace(/ğ/g, 'g')
    .replace(/Ğ/g, 'g')
    .replace(/ü/g, 'u')
    .replace(/Ü/g, 'u')
    .replace(/ş/g, 's')
    .replace(/Ş/g, 's')
    .replace(/ö/g, 'o')
    .replace(/Ö/g, 'o')
    .replace(/ç/g, 'c')
    .replace(/Ç/g, 'c')
    .toLowerCase()
    .trim();
};

// Stable Custom Tooltip to eliminate flicker on hover
const StableChartTooltip = ({ active, payload, label, unit = 'TL' }) => {
  if (active && payload && payload.length) {
    const val = payload[0].value;
    const formatted = typeof val === 'number' ? val.toLocaleString('tr-TR', { minimumFractionDigits: 0, maximumFractionDigits: 2 }) : val;
    return (
      <div className="bg-white border border-slate-200 shadow-md rounded-lg p-2.5 text-xs text-slate-800 pointer-events-none select-none">
        <p className="font-semibold text-slate-600 mb-1">{label}</p>
        <p className="text-slate-900 font-bold">
          {formatted} <span className="font-normal text-slate-500">{unit}</span>
        </p>
      </div>
    );
  }
  return null;
};

// Helper for Turkish Severity Badges
const renderSeverityBadge = (severity) => {
  switch (severity) {
    case 'CRITICAL':
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
          Kritik
        </span>
      );
    case 'HIGH':
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
          Yüksek
        </span>
      );
    case 'MEDIUM':
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
          Orta
        </span>
      );
    case 'LOW':
    default:
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-semibold bg-slate-100 text-slate-600 border border-slate-200">
          Düşük
        </span>
      );
  }
};

const DEFAULT_CONFIG_PERCENTAGES = {
  default_target_margin_pct: 20,
  max_allowed_discount_pct: 15,
  stale_price_cost_increase_pct: 10,
  thin_customer_margin_pct: 12,
  landed_cost_pct: 5,
};

export default function App() {
  // Screen views: 'upload' | 'mapping' | 'matching' | 'dashboard'
  const [viewMode, setViewMode] = useState('upload');

  // Upload & Pipeline Data
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const [uploadedSheets, setUploadedSheets] = useState([]);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadingMessage, setLoadingMessage] = useState('');

  // Dashboard Sub-Tab: 'overview' | 'prices' | 'matches'
  const [dashboardTab, setDashboardTab] = useState('overview');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedSeverity, setSelectedSeverity] = useState('ALL');
  const [selectedRule, setSelectedRule] = useState('ALL');
  const [expandedFinding, setExpandedFinding] = useState(null);
  const [dismissingId, setDismissingId] = useState(null);
  const [dismissReason, setDismissReason] = useState('');

  // Risk Range Slider State (Dual handles & Histogram)
  const [riskRange, setRiskRange] = useState([0, 60000]);
  const [maxRiskBound, setMaxRiskBound] = useState(60000);
  const [showRiskSlider, setShowRiskSlider] = useState(true);

  // Config parameters in whole integer percentages (eliminates IEEE-754 decimal drift like 28.000000000000004)
  const [paramForm, setParamForm] = useState(DEFAULT_CONFIG_PERCENTAGES);
  const [activeParams, setActiveParams] = useState(DEFAULT_CONFIG_PERCENTAGES);
  const [showConfigDrawer, setShowConfigDrawer] = useState(false);
  const [applyFeedback, setApplyFeedback] = useState(false);

  // Initialize Risk Range when Analysis Data is loaded
  useEffect(() => {
    if (analysisResult?.findings?.length) {
      const maxVal = Math.max(...analysisResult.findings.map((f) => f.impact_tl), 1000);
      const ceiling = Math.ceil(maxVal / 1000) * 1000;
      setMaxRiskBound(ceiling);
      setRiskRange([0, ceiling]);
    }
  }, [analysisResult]);

  // -------------------------------------------------------------
  // File Handling
  // -------------------------------------------------------------
  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const filesArray = Array.from(e.dataTransfer.files);
      setSelectedFiles((prev) => [...prev, ...filesArray]);
    }
  };

  const handleFileInputChange = (e) => {
    if (e.target.files && e.target.files.length > 0) {
      const filesArray = Array.from(e.target.files);
      setSelectedFiles((prev) => [...prev, ...filesArray]);
    }
  };

  const removeFile = (index) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
  };

  // Upload and Ingest Files -> Moves to Mapping review
  const handleScanFiles = async () => {
    if (selectedFiles.length === 0) return;
    setLoading(true);
    setLoadingMessage('Dosyalar okunuyor, başlık satırları ve ara toplamlar ayıklanıyor...');

    try {
      const formData = new FormData();
      selectedFiles.forEach((file) => formData.append('files', file));

      const res = await fetch('/api/upload?reset=true', {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) throw new Error('Yükleme başarısız.');
      const json = await res.json();
      setUploadedSheets(json.sheets || []);
      setViewMode('mapping');
    } catch (err) {
      console.error(err);
      alert('Dosyalar işlenirken bir hata oluştu.');
    } finally {
      setLoading(false);
    }
  };

  // 1-Click Demo Action -> Moves directly to Dashboard
  const handleLoadDemo = async () => {
    setLoading(true);
    setLoadingMessage('300 ürünlük kurumsal demo verisi yükleniyor ve denetleniyor...');
    try {
      const res = await fetch('/api/demo', { method: 'POST' });
      if (!res.ok) throw new Error('Demo yüklenemedi.');
      const json = await res.json();
      setAnalysisResult(json);
      setViewMode('dashboard');
    } catch (err) {
      console.error(err);
      alert('Demo verisi yüklenirken bir hata oluştu.');
    } finally {
      setLoading(false);
    }
  };

  // Run full analysis -> Moves to Dashboard
  const handleRunAnalysis = async () => {
    setLoading(true);
    setLoadingMessage('Kar marjı kuralları işletiliyor, TL kayıpları hesaplanıyor ve rapor hazırlanıyor...');
    try {
      const res = await fetch('/api/analyze', { method: 'POST' });
      if (!res.ok) throw new Error('Analiz tamamlanamadı.');
      const json = await res.json();
      setAnalysisResult(json);
      setViewMode('dashboard');
    } catch (err) {
      console.error(err);
      alert('Analiz çalıştırılırken bir hata oluştu.');
    } finally {
      setLoading(false);
    }
  };

  // Apply Parameter Settings with "Uygula" Button and re-run analysis
  const handleApplyParameters = async () => {
    setLoading(true);
    setLoadingMessage('Yeni parametre eşiklerine göre kurallar ve TL kayıpları yeniden hesaplanıyor...');
    try {
      const payload = {
        default_target_margin_pct: paramForm.default_target_margin_pct / 100,
        max_allowed_discount_pct: paramForm.max_allowed_discount_pct / 100,
        stale_price_cost_increase_pct: paramForm.stale_price_cost_increase_pct / 100,
        thin_customer_margin_pct: paramForm.thin_customer_margin_pct / 100,
        cargo_pct: (paramForm.landed_cost_pct * 0.4) / 100,
        returns_pct: (paramForm.landed_cost_pct * 0.2) / 100,
        payment_terms_pct: (paramForm.landed_cost_pct * 0.4) / 100,
      };

      const res = await fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      if (!res.ok) throw new Error('Parametreler uygulanamadı.');
      const updated = await res.json();
      if (updated.kpis) {
        setAnalysisResult(updated);
      }
      setActiveParams({ ...paramForm });
      setShowConfigDrawer(false);
      setApplyFeedback(true);
      setTimeout(() => setApplyFeedback(false), 3000);
    } catch (err) {
      console.error(err);
      alert('Parametreler uygulanırken bir hata oluştu.');
    } finally {
      setLoading(false);
    }
  };

  // Reset parameters to default values
  const handleResetParameters = () => {
    setParamForm(DEFAULT_CONFIG_PERCENTAGES);
  };

  // Reset Everything to Upload Page
  const handleReset = async () => {
    setLoading(true);
    setLoadingMessage('Oturum sıfırlanıyor...');
    try {
      await fetch('/api/reset', { method: 'POST' });
      setSelectedFiles([]);
      setUploadedSheets([]);
      setAnalysisResult(null);
      setViewMode('upload');
      setDashboardTab('overview');
      setSearchQuery('');
      setSelectedSeverity('ALL');
      setSelectedRule('ALL');
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  // Reset all findings filters
  const handleResetFilters = () => {
    setSearchQuery('');
    setSelectedSeverity('ALL');
    setSelectedRule('ALL');
    setRiskRange([0, maxRiskBound]);
  };

  // Dismiss a finding
  const handleDismiss = async (findingId) => {
    try {
      const res = await fetch('/api/dismiss', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          finding_id: findingId,
          reason: dismissReason || 'Kullanıcı tarafından onaylandı / kapatıldı'
        })
      });
      const updated = await res.json();
      if (updated.kpis) {
        setAnalysisResult(updated);
      }
      setDismissingId(null);
      setDismissReason('');
    } catch (err) {
      console.error('Dismiss error', err);
    }
  };

  // Confirm or reject an uncertain product match
  const handleMatchAction = async (salesCode, matchedCode, matchedName, action) => {
    try {
      const res = await fetch('/api/matching/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sales_code: salesCode,
          matched_code: matchedCode,
          matched_name: matchedName,
          action
        })
      });
      const updated = await res.json();
      if (updated.kpis) {
        setAnalysisResult(updated);
      }
    } catch (err) {
      console.error('Match action error', err);
    }
  };

  // Optimized, memoized search across entity, customer, product, description & risk range
  const filteredFindings = useMemo(() => {
    if (!analysisResult?.findings?.length) return [];
    const q = normalizeSearchText(searchQuery);

    return analysisResult.findings.filter((f) => {
      const matchesSearch =
        !q ||
        [
          f.title,
          f.entity_name,
          f.entity_id,
          f.description,
          f.explanation,
          f.evidence?.customer,
          f.evidence?.product_code,
          f.evidence?.product_name,
          f.evidence?.invoice_no,
        ].some((val) => normalizeSearchText(val).includes(q));

      const matchesSev = selectedSeverity === 'ALL' || f.severity === selectedSeverity;
      const matchesRule = selectedRule === 'ALL' || f.type === selectedRule;
      const matchesRisk = f.impact_tl >= riskRange[0] && f.impact_tl <= riskRange[1];

      return matchesSearch && matchesSev && matchesRule && matchesRisk;
    });
  }, [analysisResult, searchQuery, selectedSeverity, selectedRule, riskRange]);

  const hasActiveFilters =
    searchQuery.trim() !== '' ||
    selectedSeverity !== 'ALL' ||
    selectedRule !== 'ALL' ||
    riskRange[0] > 0 ||
    riskRange[1] < maxRiskBound;

  return (
    <div className="min-h-screen bg-[#f8fafc] text-slate-800 flex flex-col font-sans">
      {/* ----------------- Enterprise ERP Header ----------------- */}
      <header className="border-b border-slate-200 bg-white sticky top-0 z-40 shadow-xs">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-sky-50 border border-sky-200 flex items-center justify-center text-sky-700 shadow-xs">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-base tracking-tight text-slate-900">MARGIN GUARD</span>
                <span className="px-2 py-0.5 text-[10px] font-semibold rounded bg-sky-50 text-sky-700 border border-sky-200">
                  ERP SİSTEMİ
                </span>
              </div>
              <p className="text-[11px] text-slate-500">Logo • Netsis • Mikro Fiyatlandırma & Kar Marjı Denetimi</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {viewMode === 'dashboard' && (
              <>
                <a
                  href="/api/export/excel"
                  download
                  className="px-3 py-1.5 rounded-lg text-xs font-medium bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 shadow-xs flex items-center gap-1.5 transition"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
                  <span className="hidden sm:inline">Excel Raporu</span>
                </a>

                <a
                  href="/api/export/csv"
                  download
                  className="px-3 py-1.5 rounded-lg text-xs font-medium bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 shadow-xs flex items-center gap-1.5 transition"
                >
                  <Download className="h-3.5 w-3.5 text-sky-600" />
                  <span className="hidden sm:inline">Fiyat Listesi (CSV)</span>
                </a>

                <button
                  onClick={handleReset}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium bg-sky-50 hover:bg-sky-100 text-sky-700 border border-sky-200 transition flex items-center gap-1"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Yeni Analiz</span>
                </button>
              </>
            )}

            <button
              onClick={() => setShowConfigDrawer(!showConfigDrawer)}
              className={`p-2 rounded-lg border transition flex items-center gap-1.5 text-xs font-medium ${
                showConfigDrawer
                  ? 'bg-sky-50 text-sky-700 border-sky-300'
                  : 'text-slate-600 hover:text-slate-800 hover:bg-slate-100 border-slate-200'
              }`}
              title="Kural Parametreleri ve Eşikler"
            >
              <SlidersHorizontal className="h-4 w-4" />
              <span className="hidden md:inline">Parametreler</span>
            </button>
          </div>
        </div>
      </header>

      {/* ----------------- Parameter Settings Panel with Info Tooltips ----------------- */}
      {showConfigDrawer && (
        <div className="bg-white border-b border-slate-200 px-4 py-5 shadow-sm animate-fadeIn">
          <div className="max-w-7xl mx-auto space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
                  <SlidersHorizontal className="h-3.5 w-3.5 text-sky-600" />
                  <span>Kar Marjı Denetim Parametreleri & Eşikler</span>
                </h4>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  Aşağıdaki eşikleri güncelledikten sonra "Uygula ve Yeniden Analiz Et" butonuna basarak tüm denetim kurallarını güncelleyebilirsiniz.
                </p>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleResetParameters}
                  className="px-2.5 py-1.5 rounded-lg text-xs text-slate-600 hover:text-slate-900 hover:bg-slate-100 border border-slate-200 transition flex items-center gap-1"
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>Varsayılanlara Sıfırla</span>
                </button>
                <button
                  type="button"
                  onClick={handleApplyParameters}
                  className="px-4 py-1.5 rounded-lg text-xs font-semibold bg-sky-600 hover:bg-sky-700 text-white shadow-xs transition flex items-center gap-1.5"
                >
                  <Check className="h-3.5 w-3.5" />
                  <span>Parametreleri Uygula ve Yeniden Analiz Et</span>
                </button>
              </div>
            </div>

            {/* Inputs Grid with Info Popovers (Extra details moved into sleek tooltips) */}
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 text-xs">
              {/* Param 1 */}
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-700 font-semibold text-xs">
                    Varsayılan Hedef Kar Marjı (%)
                  </label>
                  <div className="relative group">
                    <button
                      type="button"
                      className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                      title="Bilgi"
                    >
                      <Info className="h-3.5 w-3.5" />
                    </button>
                    <div className="absolute right-0 top-5 z-50 hidden group-hover:block w-56 p-2.5 bg-slate-900 text-white rounded-lg shadow-xl text-[11px] pointer-events-none transition-opacity duration-150">
                      <p className="font-semibold text-slate-200 mb-0.5">Hedef Kar Marjı</p>
                      <p className="text-slate-300 leading-relaxed">
                        Özel hedef tablosunda karşılığı bulunmayan ürün ve kategoriler için geçerli olan varsayılan asgari brüt kar marjı oranıdır.
                      </p>
                    </div>
                  </div>
                </div>
                <div className="relative">
                  <input
                    type="number"
                    step="1"
                    min="0"
                    max="100"
                    value={paramForm.default_target_margin_pct}
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      setParamForm({
                        ...paramForm,
                        default_target_margin_pct: isNaN(val) ? 0 : val
                      });
                    }}
                    className="w-full bg-white border border-slate-300 rounded-lg p-2 pr-7 text-slate-800 font-semibold focus:outline-none focus:border-sky-500"
                  />
                  <span className="absolute right-2.5 top-2 text-slate-400 font-bold">%</span>
                </div>
              </div>

              {/* Param 2 */}
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-700 font-semibold text-xs">
                    Azami İzinli İskonto (%)
                  </label>
                  <div className="relative group">
                    <button
                      type="button"
                      className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                      title="Bilgi"
                    >
                      <Info className="h-3.5 w-3.5" />
                    </button>
                    <div className="absolute right-0 top-5 z-50 hidden group-hover:block w-56 p-2.5 bg-slate-900 text-white rounded-lg shadow-xl text-[11px] pointer-events-none transition-opacity duration-150">
                      <p className="font-semibold text-slate-200 mb-0.5">Azami İskonto Limiti</p>
                      <p className="text-slate-300 leading-relaxed">
                        Satış temsilcilerinin veya bayilerin yetki dahilinde uygulayabileceği azami iskonto oranıdır. Bu oranı aşan satırlar 'Yetkisiz İskonto' kaçağı olarak denetlenir.
                      </p>
                    </div>
                  </div>
                </div>
                <div className="relative">
                  <input
                    type="number"
                    step="1"
                    min="0"
                    max="100"
                    value={paramForm.max_allowed_discount_pct}
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      setParamForm({
                        ...paramForm,
                        max_allowed_discount_pct: isNaN(val) ? 0 : val
                      });
                    }}
                    className="w-full bg-white border border-slate-300 rounded-lg p-2 pr-7 text-slate-800 font-semibold focus:outline-none focus:border-sky-500"
                  />
                  <span className="absolute right-2.5 top-2 text-slate-400 font-bold">%</span>
                </div>
              </div>

              {/* Param 3 */}
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-700 font-semibold text-xs">
                    Eski Fiyat Artış Eşiği (%)
                  </label>
                  <div className="relative group">
                    <button
                      type="button"
                      className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                      title="Bilgi"
                    >
                      <Info className="h-3.5 w-3.5" />
                    </button>
                    <div className="absolute right-0 top-5 z-50 hidden group-hover:block w-56 p-2.5 bg-slate-900 text-white rounded-lg shadow-xl text-[11px] pointer-events-none transition-opacity duration-150">
                      <p className="font-semibold text-slate-200 mb-0.5">Maliyet Artış Eşiği</p>
                      <p className="text-slate-300 leading-relaxed">
                        Tedarikçi alış maliyeti bu eşikten fazla arttığı halde satış fiyatı yukarı yönlü güncellenmeyen ürünleri tespit eder.
                      </p>
                    </div>
                  </div>
                </div>
                <div className="relative">
                  <input
                    type="number"
                    step="1"
                    min="0"
                    max="100"
                    value={paramForm.stale_price_cost_increase_pct}
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      setParamForm({
                        ...paramForm,
                        stale_price_cost_increase_pct: isNaN(val) ? 0 : val
                      });
                    }}
                    className="w-full bg-white border border-slate-300 rounded-lg p-2 pr-7 text-slate-800 font-semibold focus:outline-none focus:border-sky-500"
                  />
                  <span className="absolute right-2.5 top-2 text-slate-400 font-bold">%</span>
                </div>
              </div>

              {/* Param 4 */}
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-200">
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-slate-700 font-semibold text-xs">
                    Ek Landed Cost (%)
                  </label>
                  <div className="relative group">
                    <button
                      type="button"
                      className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                      title="Bilgi"
                    >
                      <Info className="h-3.5 w-3.5" />
                    </button>
                    <div className="absolute right-0 top-5 z-50 hidden group-hover:block w-56 p-2.5 bg-slate-900 text-white rounded-lg shadow-xl text-[11px] pointer-events-none transition-opacity duration-150">
                      <p className="font-semibold text-slate-200 mb-0.5">Landed Cost Payları</p>
                      <p className="text-slate-300 leading-relaxed">
                        Ham ürün alış maliyetinin üzerine eklenen fiili navlun (%2), iade payı (%1) ve vade finansman maliyeti (%2) toplamıdır.
                      </p>
                    </div>
                  </div>
                </div>
                <div className="relative">
                  <input
                    type="number"
                    step="1"
                    min="0"
                    max="100"
                    value={paramForm.landed_cost_pct}
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      setParamForm({
                        ...paramForm,
                        landed_cost_pct: isNaN(val) ? 0 : val
                      });
                    }}
                    className="w-full bg-white border border-slate-300 rounded-lg p-2 pr-7 text-slate-800 font-semibold focus:outline-none focus:border-sky-500"
                  />
                  <span className="absolute right-2.5 top-2 text-slate-400 font-bold">%</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Notification Toast when parameters applied */}
      {applyFeedback && (
        <div className="bg-emerald-50 border-b border-emerald-200 px-4 py-2 text-center text-xs font-semibold text-emerald-800 flex items-center justify-center gap-1.5 animate-fadeIn">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <span>Yeni parametreler başarıyla uygulandı ve kar kaçağı analizi güncellendi.</span>
        </div>
      )}

      {/* ----------------- Main Content Body ----------------- */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-7">
        {loading && (
          <div className="flex flex-col items-center justify-center py-28 text-center bg-white rounded-xl border border-slate-200 shadow-xs">
            <RefreshCw className="h-10 w-10 text-sky-600 animate-spin mb-4" />
            <h3 className="text-sm font-bold text-slate-900 mb-1">İşlem Gerçekleştiriliyor</h3>
            <p className="text-xs text-slate-500 max-w-md">{loadingMessage}</p>
          </div>
        )}

        {/* ============================================================= */}
        {/* VIEW 1: FILE DROPZONE & IMPORT (Clean, Professional ERP look) */}
        {/* ============================================================= */}
        {!loading && viewMode === 'upload' && (
          <div className="max-w-4xl mx-auto space-y-6">
            {/* Title */}
            <div className="space-y-1">
              <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
                Veri Aktarımı ve Fiyat Denetimi
              </h1>
              <p className="text-xs text-slate-500">
                Logo, Netsis, Mikro ve Excel fatura dökümlerinizi yükleyin. Sistem başlık satırlarını ve ara toplamları otomatik arındırır, maliyetlerle eşleştirir ve kar kaçaklarını tespit eder.
              </p>
            </div>

            {/* Dropzone Box */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragOver(true);
              }}
              onDragLeave={() => setIsDragOver(false)}
              onDrop={handleDrop}
              className={`border-2 border-dashed rounded-xl p-8 sm:p-12 text-center transition cursor-pointer relative bg-white ${
                isDragOver
                  ? 'border-sky-500 bg-sky-50/50'
                  : 'border-slate-300 hover:border-slate-400 hover:bg-slate-50/50'
              }`}
            >
              <input
                type="file"
                multiple
                accept=".xlsx,.xls,.csv"
                onChange={handleFileInputChange}
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
              />

              <div className="h-14 w-14 mx-auto rounded-xl bg-sky-50 border border-sky-200 flex items-center justify-center mb-3">
                <UploadCloud className="h-7 w-7 text-sky-700" />
              </div>

              <h3 className="text-sm font-semibold text-slate-900 mb-1">
                Dosyaları buraya sürükleyip bırakın
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                veya bilgisayarınızdan seçmek için tıklayın
              </p>

              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-100 border border-slate-200 text-[11px] text-slate-600 font-mono">
                <span>Desteklenen: .xlsx, .xls, .csv (UTF-8, CP1254)</span>
              </div>
            </div>

            {/* Selected Files List */}
            {selectedFiles.length > 0 && (
              <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                    Yüklenecek Dosyalar ({selectedFiles.length})
                  </h4>
                  <button
                    onClick={() => setSelectedFiles([])}
                    className="text-xs text-rose-600 hover:text-rose-700 font-medium transition"
                  >
                    Tümünü Temizle
                  </button>
                </div>

                <div className="divide-y divide-slate-100">
                  {selectedFiles.map((file, idx) => (
                    <div key={idx} className="py-2.5 flex items-center justify-between text-xs">
                      <div className="flex items-center gap-3">
                        <FileSpreadsheet className="h-4 w-4 text-sky-600" />
                        <div>
                          <p className="font-medium text-slate-800">{file.name}</p>
                          <span className="text-[11px] text-slate-500 font-mono">
                            {(file.size / 1024).toFixed(1)} KB
                          </span>
                        </div>
                      </div>
                      <button
                        onClick={() => removeFile(idx)}
                        className="p-1 text-slate-400 hover:text-rose-600 transition"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>

                <button
                  onClick={handleScanFiles}
                  className="w-full py-2.5 bg-sky-600 hover:bg-sky-700 text-white font-semibold rounded-lg text-xs flex items-center justify-center gap-2 shadow-xs transition"
                >
                  <span>Dosyaları İncele ve İlerle</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            )}

            {/* Information Cards */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-xs">
                <div className="text-sky-700 font-semibold text-xs uppercase mb-1">1. Satış Faturaları</div>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Fatura No, Tarih, Cari Ünvan, Stok Kodu, Miktar, Birim Fiyat ve İskonto dökümü.
                </p>
              </div>

              <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-xs">
                <div className="text-slate-700 font-semibold text-xs uppercase mb-1">2. Alış / Fiyat Listesi</div>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Tedarikçi güncel fiyat listeleri veya geçmiş alış faturaları (Stok Kodu, Birim Maliyet).
                </p>
              </div>

              <div className="p-4 bg-white border border-slate-200 rounded-xl shadow-xs">
                <div className="text-emerald-700 font-semibold text-xs uppercase mb-1">3. Hedef Marjlar (Opsiyonel)</div>
                <p className="text-xs text-slate-500 leading-relaxed">
                  Kategori veya ürün grubu bazında beklenen asgari brüt kar marjları (Örn: Hırdavat %22).
                </p>
              </div>
            </div>

            {/* Quick Demo Option */}
            <div className="p-4 bg-sky-50 border border-sky-200 rounded-xl flex flex-col sm:flex-row items-center justify-between gap-4">
              <div>
                <h4 className="text-xs font-bold text-sky-900 flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-sky-700" />
                  <span>Hazır dosyanız yok mu? Demo verisiyle anında test edin.</span>
                </h4>
                <p className="text-[11px] text-sky-800 mt-0.5">
                  Logo formatında 300 ürün, 40 müşteri ve 28 enjekte edilmiş gerçekçi kar kaçağı örneği.
                </p>
              </div>
              <button
                onClick={handleLoadDemo}
                className="px-4 py-2 bg-sky-600 hover:bg-sky-700 text-white text-xs font-semibold rounded-lg shrink-0 shadow-xs transition"
              >
                Demo Verisini Yükle
              </button>
            </div>
          </div>
        )}

        {/* ============================================================= */}
        {/* VIEW 2: COLUMN MAPPING & CLEANING REVIEW (No Stepper)         */}
        {/* ============================================================= */}
        {!loading && viewMode === 'mapping' && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Kolon Eşleştirme ve Veri Temizliği</h2>
                <p className="text-xs text-slate-500">
                  Dosyalarınızdan ayıklanan başlıklar ve standart şema eşleşmeleri aşağıdadır.
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => setViewMode('upload')}
                  className="px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 rounded-lg text-xs font-medium flex items-center gap-1.5 transition"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  <span>Geri</span>
                </button>
                <button
                  onClick={() => setViewMode('matching')}
                  className="px-4 py-1.5 bg-sky-600 hover:bg-sky-700 text-white rounded-lg text-xs font-semibold flex items-center gap-1.5 shadow-xs transition"
                >
                  <span>Ürün Eşleşmelerine Geç</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div className="space-y-5">
              {uploadedSheets.map((sheet, sIdx) => (
                <div key={sIdx} className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-xs">
                  {/* Sheet Header */}
                  <div className="p-4 bg-slate-50 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-3">
                      <FileSpreadsheet className="h-5 w-5 text-sky-700" />
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900 text-xs sm:text-sm">{sheet.file_name}</span>
                          <span className="text-xs text-slate-500">[{sheet.sheet_name}]</span>
                          <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-sky-50 text-sky-700 border border-sky-200">
                            {sheet.inferred_type}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-500 mt-0.5">
                          {sheet.clean_rows} temiz satır • Başlık satırı {sheet.header_row_index + 1}. satır • {sheet.subtotals_removed} ara toplam satırı temizlendi
                        </p>
                      </div>
                    </div>

                    {sheet.is_memory_reused && (
                      <span className="text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded flex items-center gap-1">
                        <Check className="h-3 w-3" />
                        <span>Hafızadan Hatırlandı</span>
                      </span>
                    )}
                  </div>

                  {/* Mapping Grid */}
                  <div className="p-4">
                    <h5 className="text-xs font-semibold text-slate-700 mb-3">Kolon Eşleşmeleri:</h5>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                      {sheet.columns.map((colName) => {
                        const target = sheet.proposed_mapping[colName];
                        const conf = sheet.confidences[colName] || 0;
                        const options = SCHEMA_OPTIONS[sheet.inferred_type] || SCHEMA_OPTIONS.sales_lines;

                        return (
                          <div key={colName} className="p-3 bg-slate-50 border border-slate-200 rounded-lg">
                            <div className="flex items-center justify-between mb-1.5">
                              <span className="text-xs font-semibold text-slate-800 truncate" title={colName}>
                                {colName}
                              </span>
                              {conf > 0 && (
                                <span className="text-[10px] font-mono text-sky-700 bg-sky-50 px-1.5 py-0.2 rounded border border-sky-200">
                                  %{conf.toFixed(0)}
                                </span>
                              )}
                            </div>
                            <select
                              value={target || ''}
                              onChange={(e) => {
                                const newTarget = e.target.value || null;
                                const updated = [...uploadedSheets];
                                updated[sIdx].proposed_mapping[colName] = newTarget;
                                setUploadedSheets(updated);
                              }}
                              className="w-full text-xs bg-white border border-slate-300 rounded p-1.5 text-slate-800 focus:outline-none focus:border-sky-500"
                            >
                              <option value="">(Eşleme Yok)</option>
                              {options.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label} ({opt.value})
                                </option>
                              ))}
                            </select>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            <div className="flex justify-end pt-2">
              <button
                onClick={() => setViewMode('matching')}
                className="px-5 py-2.5 bg-sky-600 hover:bg-sky-700 text-white font-semibold rounded-lg text-xs flex items-center gap-2 shadow-xs transition"
              >
                <span>Ürün Eşleşmelerine Geç</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* ============================================================= */}
        {/* VIEW 3: PRODUCT MATCHING REVIEW (No Stepper)                  */}
        {/* ============================================================= */}
        {!loading && viewMode === 'matching' && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-slate-900">Ürün Eşleştirme Kontrolü</h2>
                <p className="text-xs text-slate-500">
                  Satış faturalarındaki stoklar tedarikçi maliyet kayıtlarıyla kaskad usulü eşleştirilir.
                </p>
              </div>
              <button
                onClick={() => setViewMode('mapping')}
                className="px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 rounded-lg text-xs font-medium flex items-center gap-1.5 transition"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Geri</span>
              </button>
            </div>

            {/* Status Card */}
            <div className="p-6 bg-white border border-slate-200 rounded-xl space-y-4 shadow-xs">
              <div className="flex items-center gap-3">
                <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-700">
                  <CheckCircle2 className="h-6 w-6" />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-slate-900">Eşleştirme Motoru Hazır</h4>
                  <p className="text-xs text-slate-500">
                    Yüksek güvenli ürünler otomatik bağlanır, şüpheli fuzzy benzerlikteki ürünler onayınıza sunulur.
                  </p>
                </div>
              </div>

              <div className="p-4 bg-slate-50 rounded-lg border border-slate-200 text-xs text-slate-700 space-y-2">
                <div className="flex items-center justify-between">
                  <span>1. Kademe: Birebir Stok Kodu Eşleşmesi</span>
                  <span className="text-emerald-700 font-mono font-bold">%100 Güven (Otomatik)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>2. Kademe: Normalize Kod (Tire, boşluk, ön sıfır temizlenmiş)</span>
                  <span className="text-emerald-700 font-mono font-bold">%95 Güven (Otomatik)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>3. Kademe: RapidFuzz İsim Benzerliği (&ge; %88)</span>
                  <span className="text-sky-700 font-mono font-bold">Yüksek Güven (Otomatik)</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>4. Kademe: Orta ve Düşük Güven (%70 - %87)</span>
                  <span className="text-amber-700 font-mono font-bold">İnceleme Listesine Alınır</span>
                </div>
              </div>

              <button
                onClick={handleRunAnalysis}
                className="w-full py-3 bg-sky-600 hover:bg-sky-700 text-white font-semibold rounded-lg text-xs flex items-center justify-center gap-2 shadow-xs transition"
              >
                <span>Analizi Çalıştır ve Sonuçları Göster</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}

        {/* ============================================================= */}
        {/* VIEW 4: EXECUTIVE RESULTS DASHBOARD                           */}
        {/* ============================================================= */}
        {!loading && viewMode === 'dashboard' && analysisResult && (
          <div className="space-y-6">
            {/* Dashboard Sub-Tabs Header */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-3">
              <div className="flex items-center gap-6">
                <button
                  onClick={() => setDashboardTab('overview')}
                  className={`text-xs sm:text-sm font-semibold pb-1 border-b-2 transition flex items-center gap-2 ${
                    dashboardTab === 'overview'
                      ? 'border-sky-600 text-sky-700'
                      : 'border-transparent text-slate-500 hover:text-slate-800'
                  }`}
                >
                  <BarChart3 className="h-4 w-4" />
                  <span>Yönetici Paneli</span>
                </button>

                <button
                  onClick={() => setDashboardTab('prices')}
                  className={`text-xs sm:text-sm font-semibold pb-1 border-b-2 transition flex items-center gap-2 ${
                    dashboardTab === 'prices'
                      ? 'border-sky-600 text-sky-700'
                      : 'border-transparent text-slate-500 hover:text-slate-800'
                  }`}
                >
                  <ArrowUpRight className="h-4 w-4" />
                  <span>Fiyat Revizyon Önerileri</span>
                  {analysisResult.price_recommendations && (
                    <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-100 text-slate-600">
                      {analysisResult.price_recommendations.length}
                    </span>
                  )}
                </button>

                <button
                  onClick={() => setDashboardTab('matches')}
                  className={`text-xs sm:text-sm font-semibold pb-1 border-b-2 transition flex items-center gap-2 ${
                    dashboardTab === 'matches'
                      ? 'border-sky-600 text-sky-700'
                      : 'border-transparent text-slate-500 hover:text-slate-800'
                  }`}
                >
                  <Layers className="h-4 w-4" />
                  <span>Şüpheli Eşleşmeler</span>
                  {analysisResult.uncertain_matches?.length > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-amber-50 text-amber-700 border border-amber-200">
                      {analysisResult.uncertain_matches.length}
                    </span>
                  )}
                </button>
              </div>

              <div className="flex items-center gap-2">
                <button
                  onClick={handleReset}
                  className="px-3 py-1.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 rounded-lg text-xs font-medium flex items-center gap-1.5 transition"
                >
                  <Upload className="h-3.5 w-3.5 text-sky-600" />
                  <span>Yeni Dosya Aktar</span>
                </button>
              </div>
            </div>

            {/* TAB: Overview & Charts */}
            {dashboardTab === 'overview' && (
              <div className="space-y-6">
                {/* 4 Executive KPI Cards with Sleek Corner Info Icons */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  {/* KPI 1 */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs relative">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                        Arındırılmış Risk Tutarı
                      </span>
                      {/* Hover Info Tooltip */}
                      <div className="relative group">
                        <button
                          type="button"
                          className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                          title="Detaylı Bilgi"
                        >
                          <Info className="h-4 w-4" />
                        </button>
                        <div className="absolute right-0 top-6 z-50 hidden group-hover:block w-64 p-3 bg-slate-900 text-white rounded-lg shadow-xl text-xs pointer-events-none transition-opacity duration-150">
                          <p className="font-semibold text-slate-100 mb-1">Arındırılmış Risk Tutarı</p>
                          <p className="text-slate-300 text-[11px] leading-relaxed">
                            Mükerrerlikten arındırılmış doğrudan kar kaçağı toplamıdır. Aynı fatura satırına birden fazla kural denk geldiğinde çift sayımı önlemek için yalnızca en yüksek etki tekil olarak sayılır.
                          </p>
                        </div>
                      </div>
                    </div>
                    <div className="text-2xl font-bold text-rose-600 tracking-tight">
                      {analysisResult.kpis.total_deduplicated_risk_tl.toLocaleString('tr-TR', { minimumFractionDigits: 2 })} TL
                    </div>
                    <div className="mt-2 text-[11px] font-medium text-slate-500 flex items-center gap-1">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-rose-500" />
                      <span>Doğrudan brüt kardan eksilen net tutar</span>
                    </div>
                  </div>

                  {/* KPI 2 */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs relative">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                        Brüt Kaçak Potansiyeli
                      </span>
                      {/* Hover Info Tooltip */}
                      <div className="relative group">
                        <button
                          type="button"
                          className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                          title="Detaylı Bilgi"
                        >
                          <Info className="h-4 w-4" />
                        </button>
                        <div className="absolute right-0 top-6 z-50 hidden group-hover:block w-64 p-3 bg-slate-900 text-white rounded-lg shadow-xl text-xs pointer-events-none transition-opacity duration-150">
                          <p className="font-semibold text-slate-100 mb-1">Brüt Kaçak Potansiyeli</p>
                          <p className="text-slate-300 text-[11px] leading-relaxed">
                            Tespit edilen tüm iş kurallarının (negatif marj, hedef altı marj, eski fiyat, aşırı iskonto vb.) ham toplamıdır. Çakışan satırlar ayrıştırılmadan önceki genel kaçak büyüklüğüdür.
                          </p>
                        </div>
                      </div>
                    </div>
                    <div className="text-2xl font-bold text-amber-600 tracking-tight">
                      {analysisResult.kpis.total_raw_risk_tl.toLocaleString('tr-TR', { minimumFractionDigits: 2 })} TL
                    </div>
                    <div className="mt-2 text-[11px] font-medium text-slate-500 flex items-center gap-1">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-amber-500" />
                      <span>{analysisResult.kpis.total_leaks_count} işlem noktasındaki ham toplam</span>
                    </div>
                  </div>

                  {/* KPI 3 */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs relative">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                        Öncelikli Kaçaklar
                      </span>
                      {/* Hover Info Tooltip */}
                      <div className="relative group">
                        <button
                          type="button"
                          className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                          title="Detaylı Bilgi"
                        >
                          <Info className="h-4 w-4" />
                        </button>
                        <div className="absolute right-0 top-6 z-50 hidden group-hover:block w-64 p-3 bg-slate-900 text-white rounded-lg shadow-xl text-xs pointer-events-none transition-opacity duration-150">
                          <p className="font-semibold text-slate-100 mb-1">Öncelikli Kaçaklar</p>
                          <p className="text-slate-300 text-[11px] leading-relaxed">
                            Acil fiyat müdahalesi gerektiren negatif marjlı (zararına satılan) ve yüksek risk seviyesine sahip bulguların toplam adedidir.
                          </p>
                        </div>
                      </div>
                    </div>
                    <div className="text-2xl font-bold text-slate-900 tracking-tight">
                      {analysisResult.kpis.critical_count + analysisResult.kpis.high_count}{' '}
                      <span className="text-xs font-normal text-slate-500">/ {analysisResult.kpis.total_leaks_count}</span>
                    </div>
                    <div className="mt-2 text-[11px] font-medium text-slate-500 flex items-center gap-1">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-sky-500" />
                      <span>{analysisResult.kpis.critical_count} kritik + {analysisResult.kpis.high_count} yüksek öncelikli</span>
                    </div>
                  </div>

                  {/* KPI 4 */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs relative">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                        Gerçekleşen Kar Marjı
                      </span>
                      {/* Hover Info Tooltip */}
                      <div className="relative group">
                        <button
                          type="button"
                          className="text-slate-400 hover:text-sky-600 transition p-0.5 rounded"
                          title="Detaylı Bilgi"
                        >
                          <Info className="h-4 w-4" />
                        </button>
                        <div className="absolute right-0 top-6 z-50 hidden group-hover:block w-64 p-3 bg-slate-900 text-white rounded-lg shadow-xl text-xs pointer-events-none transition-opacity duration-150">
                          <p className="font-semibold text-slate-100 mb-1">Gerçekleşen Kar Marjı</p>
                          <p className="text-slate-300 text-[11px] leading-relaxed">
                            İncelenen dönemde satış faturalarından toplanan net ciro ile satılan malların maliyeti arasındaki ağırlıklı ortalama gerçekleşen kar marjı oranıdır.
                          </p>
                        </div>
                      </div>
                    </div>
                    <div className="text-2xl font-bold text-emerald-700 tracking-tight">
                      %{analysisResult.kpis.average_actual_margin_pct.toFixed(1)}
                    </div>
                    <div className="mt-2 text-[11px] font-medium text-slate-500 flex items-center gap-1">
                      <span className="inline-block w-1.5 h-1.5 rounded-full bg-emerald-500" />
                      <span>Toplam Ciro: {analysisResult.kpis.total_sales_revenue_tl.toLocaleString('tr-TR')} TL</span>
                    </div>
                  </div>
                </div>

                {/* Charts Grid (Stable hover, no flicker) */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  {/* Category Loss Chart */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
                    <div className="flex items-center justify-between mb-3">
                      <div>
                        <h3 className="font-semibold text-slate-900 text-xs sm:text-sm">Kategori Bazında Kar Kaçağı Dağılımı</h3>
                        <p className="text-[11px] text-slate-500">Hangi ürün gruplarında marj kaybı yoğunlaşıyor?</p>
                      </div>
                      <span className="text-xs text-slate-500 font-mono">TL Kayıp</span>
                    </div>
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={analysisResult.charts.category_loss}
                          margin={{ top: 10, right: 10, left: 10, bottom: 20 }}
                          maxBarSize={36}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                          <XAxis
                            dataKey="category"
                            stroke="#64748b"
                            tick={{ fontSize: 11 }}
                            interval={0}
                            angle={-15}
                            textAnchor="end"
                          />
                          <YAxis
                            stroke="#64748b"
                            tick={{ fontSize: 11 }}
                            tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`}
                          />
                          <Tooltip
                            isAnimationActive={false}
                            animationDuration={150}
                            cursor={{ fill: 'rgba(241, 245, 249, 0.7)' }}
                            content={<StableChartTooltip />}
                          />
                          <Bar dataKey="loss_tl" fill="#e11d48" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Monthly Trend Area Chart */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
                    <div className="flex items-center justify-between mb-3">
                      <div>
                        <h3 className="font-semibold text-slate-900 text-xs sm:text-sm">Aylık Kar Kaçağı Zaman Serisi (Trend)</h3>
                        <p className="text-[11px] text-slate-500">Yıl içinde kaçakların pik yaptığı dönemler</p>
                      </div>
                      <span className="text-xs text-slate-500 font-mono">12 Ay</span>
                    </div>
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart
                          data={analysisResult.charts.monthly_trend}
                          margin={{ top: 10, right: 10, left: 10, bottom: 20 }}
                        >
                          <defs>
                            <linearGradient id="colorLossLight" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#d97706" stopOpacity={0.25} />
                              <stop offset="95%" stopColor="#d97706" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                          <XAxis dataKey="month" stroke="#64748b" tick={{ fontSize: 11 }} />
                          <YAxis
                            stroke="#64748b"
                            tick={{ fontSize: 11 }}
                            tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`}
                          />
                          <Tooltip
                            isAnimationActive={false}
                            animationDuration={150}
                            cursor={{ stroke: '#cbd5e1', strokeWidth: 1 }}
                            content={<StableChartTooltip />}
                          />
                          <Area
                            type="monotone"
                            dataKey="loss_tl"
                            stroke="#d97706"
                            strokeWidth={2}
                            fillOpacity={1}
                            fill="url(#colorLossLight)"
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Supplier Stale Price Chart */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs">
                    <div className="flex items-center justify-between mb-3">
                      <div>
                        <h3 className="font-semibold text-slate-900 text-xs sm:text-sm">Tedarikçi Maliyet Artışı & Eski Fiyat Etkisi</h3>
                        <p className="text-[11px] text-slate-500">Alış maliyeti artıp satışa yansıtılmayan tedarikçiler</p>
                      </div>
                      <span className="text-xs text-slate-500 font-mono">Tedarikçiler</span>
                    </div>
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          layout="vertical"
                          data={analysisResult.charts.supplier_loss}
                          margin={{ top: 10, right: 10, left: 45, bottom: 10 }}
                          maxBarSize={28}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" horizontal={false} />
                          <XAxis
                            type="number"
                            stroke="#64748b"
                            tick={{ fontSize: 11 }}
                            tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`}
                          />
                          <YAxis
                            type="category"
                            dataKey="supplier"
                            stroke="#64748b"
                            tick={{ fontSize: 11 }}
                            width={110}
                          />
                          <Tooltip
                            isAnimationActive={false}
                            animationDuration={150}
                            cursor={{ fill: 'rgba(241, 245, 249, 0.7)' }}
                            content={<StableChartTooltip />}
                          />
                          <Bar dataKey="loss_tl" fill="#0284c7" radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  {/* Rule Breakdown Cards */}
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-xs flex flex-col justify-between">
                    <div>
                      <h3 className="font-semibold text-slate-900 text-xs sm:text-sm mb-1">Kaçak Türü & Kural Dağılımı</h3>
                      <p className="text-[11px] text-slate-500 mb-4">Risklerin tespit edildiği 5 kuralın etki hacimleri</p>
                    </div>

                    <div className="space-y-2.5">
                      {analysisResult.charts.rule_breakdown.map((r, i) => (
                        <div
                          key={r.rule}
                          className="p-2.5 bg-slate-50 border border-slate-200 rounded-lg flex items-center justify-between"
                        >
                          <div className="flex items-center gap-2.5">
                            <span
                              className="h-2.5 w-2.5 rounded-full shrink-0"
                              style={{ backgroundColor: NATURAL_COLORS[i % NATURAL_COLORS.length] }}
                            />
                            <div>
                              <p className="text-xs font-semibold text-slate-800">{r.label}</p>
                              <span className="text-[10px] text-slate-500">{r.count} tespit</span>
                            </div>
                          </div>
                          <div className="text-right">
                            <span className="text-xs font-bold font-mono text-slate-900">
                              {r.impact_tl.toLocaleString('tr-TR', { minimumFractionDigits: 2 })} TL
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Findings Table Section with Side-by-Side Toolbar & Dynamic Risk Histogram Slider */}
                <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
                  {/* Top Bar: Title & Side-by-Side Filter Toolbar */}
                  <div className="p-4 sm:p-5 border-b border-slate-200 bg-white">
                    <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-3">
                      <div>
                        <h3 className="font-bold text-slate-900 text-base flex items-center gap-2">
                          <span>Sıralı Kar Kaçağı Bulguları</span>
                          <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-sky-50 text-sky-700 border border-sky-200">
                            {filteredFindings.length} bulgu
                          </span>
                        </h3>
                        <p className="text-xs text-slate-500 mt-0.5">
                          TL etkisi en yüksekten en düşüğe göre sıralanmıştır.
                        </p>
                      </div>

                      {/* Active Filter Clear Button */}
                      {hasActiveFilters && (
                        <button
                          onClick={handleResetFilters}
                          className="text-xs text-sky-700 hover:text-sky-800 font-medium flex items-center gap-1 self-start lg:self-auto bg-sky-50 hover:bg-sky-100 px-2.5 py-1.5 rounded-lg border border-sky-200 transition"
                        >
                          <RotateCcw className="h-3 w-3" />
                          <span>Filtreleri Temizle</span>
                        </button>
                      )}
                    </div>

                    {/* Yan Yana (Side-by-Side) Filter Controls */}
                    <div className="flex items-center gap-2.5 overflow-x-auto pb-1 flex-wrap sm:flex-nowrap">
                      {/* Arama Kutusu */}
                      <div className="relative min-w-[200px] flex-1">
                        <Search className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          type="text"
                          placeholder="Müşteri, ürün, fatura ara..."
                          value={searchQuery}
                          onChange={(e) => setSearchQuery(e.target.value)}
                          className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-300 rounded-lg text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:border-sky-500 font-medium"
                        />
                      </div>

                      {/* Şiddet Filtresi */}
                      <div className="shrink-0">
                        <select
                          value={selectedSeverity}
                          onChange={(e) => setSelectedSeverity(e.target.value)}
                          className="py-1.5 px-3 bg-slate-50 border border-slate-300 rounded-lg text-xs text-slate-800 focus:outline-none focus:border-sky-500 font-medium cursor-pointer"
                        >
                          <option value="ALL">Tüm Şiddetler</option>
                          <option value="CRITICAL">Kritik</option>
                          <option value="HIGH">Yüksek</option>
                          <option value="MEDIUM">Orta</option>
                          <option value="LOW">Düşük</option>
                        </select>
                      </div>

                      {/* Kural Filtresi */}
                      <div className="shrink-0">
                        <select
                          value={selectedRule}
                          onChange={(e) => setSelectedRule(e.target.value)}
                          className="py-1.5 px-3 bg-slate-50 border border-slate-300 rounded-lg text-xs text-slate-800 focus:outline-none focus:border-sky-500 font-medium cursor-pointer"
                        >
                          <option value="ALL">Tüm Kurallar</option>
                          <option value="NEGATIVE_MARGIN">Negatif Marj</option>
                          <option value="BELOW_TARGET_MARGIN">Hedef Altı Marj</option>
                          <option value="STALE_PRICE">Eski Fiyat (Maliyet Artışı)</option>
                          <option value="DISCOUNT_ABOVE_POLICY">Yetkisiz İskonto</option>
                          <option value="THIN_CUSTOMER">Düşük Karlı Müşteri</option>
                        </select>
                      </div>

                      {/* Risk Aralığı Aç/Kapat Butonu */}
                      <div className="shrink-0">
                        <button
                          onClick={() => setShowRiskSlider(!showRiskSlider)}
                          className={`px-3 py-1.5 rounded-lg text-xs font-medium border flex items-center gap-1.5 transition ${
                            showRiskSlider
                              ? 'bg-sky-50 text-sky-700 border-sky-300 font-semibold'
                              : 'bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100'
                          }`}
                        >
                          <Sliders className="h-3.5 w-3.5 text-sky-600" />
                          <span>Risk Aralığı</span>
                          <span className="text-[11px] font-mono text-slate-500">
                            (₺{Math.round(riskRange[0] / 1000)}k - ₺{Math.round(riskRange[1] / 1000)}k)
                          </span>
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Dynamic TL Risk Soundwave Histogram & Dual-Handle Slider (Airbnb Style) */}
                  {showRiskSlider && (
                    <div className="p-4 sm:p-6 bg-slate-50/70 border-b border-slate-200 animate-fadeIn">
                      <AirbnbRiskSlider
                        findings={analysisResult?.findings || []}
                        maxBound={maxRiskBound}
                        currentRange={riskRange}
                        onRangeChange={(newRange) => setRiskRange(newRange)}
                        onClose={() => setShowRiskSlider(false)}
                        initialPosition="center"
                      />
                    </div>
                  )}

                  {/* Table Body */}
                  <div className="divide-y divide-slate-100">
                    {filteredFindings.length === 0 ? (
                      <div className="p-12 text-center text-slate-400">
                        <AlertTriangle className="h-8 w-8 text-slate-300 mx-auto mb-2" />
                        <p className="text-xs font-semibold text-slate-600">Seçilen filtrelere uygun kar kaçağı bulunamadı.</p>
                        <button
                          onClick={handleResetFilters}
                          className="mt-2 text-xs text-sky-600 hover:text-sky-700 underline font-medium"
                        >
                          Filtreleri Sıfırla
                        </button>
                      </div>
                    ) : (
                      filteredFindings.map((f, idx) => {
                        const isExpanded = expandedFinding === f.id;
                        const isDismissing = dismissingId === f.id;
                        const isProductEntity = f.entity_type === 'product';

                        return (
                          <div key={f.id} className="hover:bg-slate-50/70 transition-colors">
                            <div className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
                              <div className="flex items-start gap-3 flex-1">
                                <span className="text-xs font-mono text-slate-400 w-6 pt-1">#{idx + 1}</span>

                                <div className="space-y-1 flex-1">
                                  <div className="flex items-center gap-2 flex-wrap">
                                    {renderSeverityBadge(f.severity)}
                                    <span className="text-xs font-bold text-slate-900">{f.title}</span>
                                  </div>

                                  {/* Clean Context Badges (Distinguishes Customer vs Product cleanly) */}
                                  <div className="flex items-center gap-2.5 flex-wrap text-[11px] text-slate-500">
                                    {isProductEntity ? (
                                      <>
                                        <span className="inline-flex items-center gap-1 font-mono text-slate-700 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                                          <Tag className="h-3 w-3 text-sky-600" />
                                          <span>Stok: {f.entity_id}</span>
                                        </span>
                                        {f.evidence?.customer && (
                                          <span className="inline-flex items-center gap-1 text-slate-600 font-medium">
                                            <Building2 className="h-3 w-3 text-slate-400" />
                                            <span>Cari: {f.evidence.customer}</span>
                                          </span>
                                        )}
                                        {f.evidence?.invoice_no && (
                                          <span className="font-mono text-slate-400 text-[10px]">
                                            Fatura: {f.evidence.invoice_no}
                                          </span>
                                        )}
                                      </>
                                    ) : (
                                      <>
                                        <span className="inline-flex items-center gap-1 font-semibold text-slate-800 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200">
                                          <Building2 className="h-3 w-3 text-sky-600" />
                                          <span>Cari: {f.entity_name}</span>
                                        </span>
                                        {f.evidence?.product_code && (
                                          <span className="inline-flex items-center gap-1 font-mono text-slate-600">
                                            <Tag className="h-3 w-3 text-slate-400" />
                                            <span>Stok: {f.evidence.product_code} ({f.evidence.product_name})</span>
                                          </span>
                                        )}
                                        {f.evidence?.invoice_no && (
                                          <span className="font-mono text-slate-400 text-[10px]">
                                            Fatura: {f.evidence.invoice_no}
                                          </span>
                                        )}
                                      </>
                                    )}
                                  </div>

                                  <p className="text-xs text-slate-600 mt-0.5 line-clamp-1">{f.description}</p>
                                </div>
                              </div>

                              <div className="flex items-center justify-between md:justify-end gap-4 pl-9 md:pl-0 shrink-0">
                                <div className="text-right">
                                  <span className="text-sm font-bold font-mono text-rose-600">
                                    {f.impact_tl.toLocaleString('tr-TR', { minimumFractionDigits: 2 })} TL
                                  </span>
                                  <p className="text-[10px] text-slate-500">Tahmini Risk</p>
                                </div>

                                <div className="flex items-center gap-2">
                                  <button
                                    onClick={() => setExpandedFinding(isExpanded ? null : f.id)}
                                    className="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs flex items-center gap-1 transition"
                                  >
                                    <span>{isExpanded ? 'Gizle' : 'Kanıt'}</span>
                                    {isExpanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                                  </button>

                                  <button
                                    onClick={() => setDismissingId(isDismissing ? null : f.id)}
                                    className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-slate-100 text-slate-600 hover:text-rose-600 border border-slate-300 text-xs transition"
                                  >
                                    Kapat
                                  </button>
                                </div>
                              </div>
                            </div>

                            {/* Dismiss Prompt */}
                            {isDismissing && (
                              <div className="mx-4 mb-4 p-3 bg-slate-50 border border-slate-300 rounded-lg flex flex-col sm:flex-row items-center gap-3">
                                <input
                                  type="text"
                                  placeholder="Kapatma gerekçesi (Örn: Yetkili özel kampanya)..."
                                  value={dismissReason}
                                  onChange={(e) => setDismissReason(e.target.value)}
                                  className="flex-1 w-full px-3 py-1.5 bg-white border border-slate-300 rounded text-xs text-slate-800 focus:outline-none focus:border-rose-500"
                                />
                                <div className="flex gap-2">
                                  <button
                                    onClick={() => handleDismiss(f.id)}
                                    className="px-3 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded text-xs font-semibold"
                                  >
                                    Onayla ve Kapat
                                  </button>
                                  <button
                                    onClick={() => setDismissingId(null)}
                                    className="px-3 py-1.5 bg-slate-200 hover:bg-slate-300 text-slate-700 rounded text-xs"
                                  >
                                    İptal
                                  </button>
                                </div>
                              </div>
                            )}

                            {/* Expanded Evidence & Traceability (Formatted in Turkish without raw underscores) */}
                            {isExpanded && (
                              <div className="px-4 pb-4 pt-1 bg-slate-50/80 border-t border-slate-200 space-y-3">
                                {/* Business Analysis Banner */}
                                <div className="p-3 bg-sky-50 border border-sky-200 rounded-lg text-xs text-sky-900 flex items-start gap-2">
                                  <Briefcase className="h-4 w-4 text-sky-700 shrink-0 mt-0.5" />
                                  <div>
                                    <strong className="text-sky-950 font-semibold">İş Analizi & Gerekçe: </strong>
                                    {f.explanation}
                                  </div>
                                </div>

                                {/* Evidence Grid with Turkish Labels & Formatted Values */}
                                <div>
                                  <span className="text-[11px] font-semibold text-slate-700 block mb-1.5">
                                    Hesaplama Kanıtı & Veri Detayları:
                                  </span>
                                  <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
                                    {Object.entries(f.evidence).map(([k, v]) => {
                                      const titleLabel = EVIDENCE_LABELS[k] || k.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
                                      const formattedVal = formatEvidenceValue(k, v);

                                      return (
                                        <div key={k} className="p-2.5 bg-white border border-slate-200 rounded-lg shadow-2xs">
                                          <p className="text-[10px] text-slate-500 font-medium">
                                            {titleLabel}
                                          </p>
                                          <p className="text-xs font-bold text-slate-800 mt-0.5 truncate" title={String(v)}>
                                            {formattedVal}
                                          </p>
                                        </div>
                                      );
                                    })}
                                  </div>
                                </div>

                                {/* Traceability */}
                                <div className="text-[11px] text-slate-500 flex items-center gap-2 pt-1 border-t border-slate-200">
                                  <span>📍 Kaynak İzlenebilirlik:</span>
                                  <span className="font-mono text-slate-700">{f.source_traces.join(' | ')}</span>
                                </div>
                              </div>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* TAB: Price Revamp Station */}
            {dashboardTab === 'prices' && (
              <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
                <div className="p-4 sm:p-5 border-b border-slate-200 flex items-center justify-between">
                  <div>
                    <h3 className="font-bold text-slate-900 text-sm sm:text-base">Güncellenmiş Fiyat Listesi Önerileri</h3>
                    <p className="text-xs text-slate-500">
                      Hedef marjı yakalamak için önerilen yeni satış fiyatları ve birim başına TL iyileşme potansiyeli.
                    </p>
                  </div>
                  <a
                    href="/api/export/csv"
                    download
                    className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-sky-600 hover:bg-sky-700 text-white flex items-center gap-1.5 shadow-xs transition"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>CSV İndir</span>
                  </a>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs text-slate-700">
                    <thead className="bg-slate-50 text-slate-500 uppercase border-b border-slate-200 text-[11px]">
                      <tr>
                        <th className="py-3 px-4 font-semibold">Ürün Kodu</th>
                        <th className="py-3 px-4 font-semibold">Ürün Adı</th>
                        <th className="py-3 px-4 font-semibold text-right">Mevcut Ortalama Fiyat</th>
                        <th className="py-3 px-4 font-semibold text-right">Nihai Maliyet</th>
                        <th className="py-3 px-4 font-semibold">Maliyet Kaynağı</th>
                        <th className="py-3 px-4 font-semibold text-right">Hedef Marj %</th>
                        <th className="py-3 px-4 font-semibold text-right text-sky-700">Önerilen Yeni Fiyat</th>
                        <th className="py-3 px-4 font-semibold text-right text-emerald-700">Birim Fark (TL)</th>
                        <th className="py-3 px-4 font-semibold">Gerekçe</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {analysisResult.price_recommendations.map((p) => (
                        <tr key={p.product_code} className="hover:bg-slate-50/70 transition-colors">
                          <td className="py-3 px-4 font-mono font-medium text-slate-900">{p.product_code}</td>
                          <td className="py-3 px-4">{p.product_name}</td>
                          <td className="py-3 px-4 text-right font-mono">{p.current_price.toFixed(2)} TL</td>
                          <td className="py-3 px-4 text-right font-mono text-slate-600">{p.true_cost.toFixed(2)} TL</td>
                          <td className="py-3 px-4">
                            <span className="px-2 py-0.5 rounded text-[10px] bg-slate-100 border border-slate-200 text-slate-700">
                              {p.cost_source}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-right font-mono">%{ (p.target_margin_pct * 100).toFixed(0) }</td>
                          <td className="py-3 px-4 text-right font-mono font-bold text-sky-700">
                            {p.suggested_price.toFixed(2)} TL
                          </td>
                          <td className="py-3 px-4 text-right font-mono font-bold text-emerald-700">
                            +{p.delta_tl.toFixed(2)} TL
                          </td>
                          <td className="py-3 px-4 text-slate-500 text-[11px]">{p.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* TAB: Uncertain Matches */}
            {dashboardTab === 'matches' && (
              <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
                <div className="p-4 sm:p-5 border-b border-slate-200">
                  <h3 className="font-bold text-slate-900 text-sm sm:text-base">
                    İnceleme Bekleyen Ürün Eşleşmeleri ({analysisResult.uncertain_matches.length})
                  </h3>
                  <p className="text-xs text-slate-500">
                    Fuzzy algoritmasının orta veya düşük güvenle yakaladığı adaylar. Onaylanan eşleşmeler kalıcı belleğe kaydedilir.
                  </p>
                </div>

                {analysisResult.uncertain_matches.length === 0 ? (
                  <div className="p-12 text-center text-slate-500">
                    <CheckCircle2 className="h-10 w-10 text-emerald-600 mx-auto mb-2" />
                    <p className="text-sm font-medium">Tüm ürünler yüksek güvenle otomatik olarak eşleştirildi!</p>
                  </div>
                ) : (
                  <div className="divide-y divide-slate-100">
                    {analysisResult.uncertain_matches.map((m) => (
                      <div key={m.sales_code} className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-slate-50/70 transition-colors">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-slate-900 text-xs">{m.sales_code}</span>
                            <span className="text-xs text-slate-600">— {m.sales_name}</span>
                          </div>
                          <div className="mt-1 flex items-center gap-2 text-xs text-slate-500">
                            <span>Aday Eşleşme:</span>
                            <span className="font-mono text-sky-700">{m.matched_code}</span>
                            <span>({m.matched_name})</span>
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-amber-700 border border-slate-200">
                              Skor: %{m.score}
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => handleMatchAction(m.sales_code, m.matched_code, m.matched_name, 'confirm')}
                            className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-700 text-white flex items-center gap-1 transition"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            <span>Onayla</span>
                          </button>
                          <button
                            onClick={() => handleMatchAction(m.sales_code, m.matched_code, m.matched_name, 'reject')}
                            className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-white hover:bg-rose-50 text-slate-700 hover:text-rose-600 border border-slate-300 hover:border-rose-200 flex items-center gap-1 transition"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                            <span>Reddet</span>
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
