import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import { Sliders, RotateCcw, X, Sparkles, HelpCircle } from 'lucide-react';

/**
 * Airbnb-style Dual-Handle Price/Risk Range Slider with Soundwave Line Histogram
 * 
 * Features:
 * - 48 fine vertical lines (Soundwave style) representing density of findings
 * - Buttery-smooth 60fps dual-thumb slider with zero UI lag
 * - Instant visual feedback on lines and active track during drag
 * - Debounced/commit-based parent updates to prevent heavy table re-render jank
 * - Airbnb-style Min & Max editable currency boxes
 * - Centered, symmetrical executive ERP card with balanced margins
 */
export default function AirbnbRiskSlider({
  findings = [],
  maxBound = 60000,
  currentRange = [0, 60000],
  onRangeChange,
  onClose,
  initialPosition = 'center', // 'center' | 'corner'
}) {
  // Local instant slider state (ensures 60fps fluid dragging)
  const [localMin, setLocalMin] = useState(currentRange[0]);
  const [localMax, setLocalMax] = useState(currentRange[1]);
  const [positionMode, setPositionMode] = useState(initialPosition); // 'center' or 'corner'

  // Sync when external currentRange changes (e.g. from reset)
  useEffect(() => {
    setLocalMin(currentRange[0]);
    setLocalMax(currentRange[1]);
  }, [currentRange]);

  // Debounced notification to parent to avoid heavy table re-rendering on every mouse pixel
  const debounceTimerRef = useRef(null);
  const notifyParent = useCallback(
    (minVal, maxVal) => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
      debounceTimerRef.current = setTimeout(() => {
        onRangeChange([minVal, maxVal]);
      }, 40); // 40ms debounce gives silky 60fps feel
    },
    [onRangeChange]
  );

  // Immediate parent notification on drag release (pointer up)
  const handleCommit = () => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    onRangeChange([localMin, localMax]);
  };

  // Step resolution based on maxBound (e.g. 50 TL or 100 TL)
  const step = Math.max(50, Math.round(maxBound / 200));

  // Compute 48 fine vertical soundwave lines
  const numLines = 48;
  const soundwaveLines = useMemo(() => {
    if (!findings.length || maxBound <= 0) {
      return Array.from({ length: numLines }, (_, i) => ({
        id: i,
        bucketMin: 0,
        bucketMax: 0,
        count: 0,
        heightPct: 10,
      }));
    }

    const bucketWidth = maxBound / numLines;
    const rawBuckets = [];

    for (let i = 0; i < numLines; i++) {
      const bMin = i * bucketWidth;
      const bMax = (i + 1) * bucketWidth;
      const count = findings.filter((f) => {
        const val = f.impact_tl;
        return val >= bMin && (i === numLines - 1 ? val <= bMax : val < bMax);
      }).length;

      rawBuckets.push({
        id: i,
        bucketMin: Math.round(bMin),
        bucketMax: Math.round(bMax),
        count,
      });
    }

    const maxCount = Math.max(...rawBuckets.map((b) => b.count), 1);

    return rawBuckets.map((b) => {
      // Square-root scaling: preserves low frequency buckets while capping peaks gracefully
      let heightPct = 8;
      if (b.count > 0) {
        const scaled = Math.sqrt(b.count) / Math.sqrt(maxCount);
        heightPct = Math.round(scaled * 88) + 12; // between 12% and 100%
      }
      return {
        ...b,
        heightPct,
      };
    });
  }, [findings, maxBound]);

  // Count findings in current local range
  const matchedCount = useMemo(() => {
    return findings.filter((f) => f.impact_tl >= localMin && f.impact_tl <= localMax).length;
  }, [findings, localMin, localMax]);

  // Sliders percentage values for CSS positioning
  const minPercent = Math.min(100, Math.max(0, (localMin / maxBound) * 100));
  const maxPercent = Math.min(100, Math.max(0, (localMax / maxBound) * 100));

  // Handle min thumb change
  const handleMinChange = (e) => {
    const val = Math.min(Number(e.target.value), localMax - step);
    setLocalMin(val);
    notifyParent(val, localMax);
  };

  // Handle max thumb change
  const handleMaxChange = (e) => {
    const val = Math.max(Number(e.target.value), localMin + step);
    setLocalMax(val);
    notifyParent(localMin, val);
  };

  // Handle direct input change
  const handleDirectMinInput = (e) => {
    const raw = e.target.value.replace(/[^0-9]/g, '');
    const num = raw === '' ? 0 : Number(raw);
    const clamped = Math.min(Math.max(0, num), localMax - step);
    setLocalMin(clamped);
    notifyParent(clamped, localMax);
  };

  const handleDirectMaxInput = (e) => {
    const raw = e.target.value.replace(/[^0-9]/g, '');
    const num = raw === '' ? maxBound : Number(raw);
    const clamped = Math.max(Math.min(maxBound, num), localMin + step);
    setLocalMax(clamped);
    notifyParent(localMin, clamped);
  };

  // Set predefined ranges
  const applyPreset = (minVal, maxVal) => {
    const targetMin = Math.max(0, minVal);
    const targetMax = Math.min(maxBound, maxVal);
    setLocalMin(targetMin);
    setLocalMax(targetMax);
    onRangeChange([targetMin, targetMax]);
  };

  return (
    <div
      className={`transition-all duration-200 animate-fadeIn ${
        positionMode === 'center'
          ? 'max-w-xl mx-auto my-4'
          : 'max-w-md ml-auto mr-0 my-3'
      }`}
    >
      <div className="bg-white rounded-2xl border border-slate-200 shadow-md p-5 sm:p-6 space-y-4">
        {/* Card Header */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-100">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center gap-1.5">
                <Sliders className="h-3.5 w-3.5 text-sky-600" />
                <span>Risk Aralığı Filtresi</span>
              </span>
              <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-50 text-sky-700 border border-sky-200 font-mono">
                {matchedCount} bulgu
              </span>
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              İncelemek istediğiniz minimum ve maksimum TL risk tutarını ayarlayın.
            </p>
          </div>

          <div className="flex items-center gap-1.5">
            {/* Position Toggle: Ortala vs Köşeye Yerleştir */}
            <div className="hidden sm:flex items-center bg-slate-100 rounded-lg p-0.5 text-[10px] font-medium text-slate-600">
              <button
                type="button"
                onClick={() => setPositionMode('center')}
                className={`px-2 py-1 rounded-md transition ${
                  positionMode === 'center'
                    ? 'bg-white text-sky-700 font-semibold shadow-2xs'
                    : 'hover:text-slate-900'
                }`}
                title="Sayfayı Ortala"
              >
                Ortala
              </button>
              <button
                type="button"
                onClick={() => setPositionMode('corner')}
                className={`px-2 py-1 rounded-md transition ${
                  positionMode === 'corner'
                    ? 'bg-white text-sky-700 font-semibold shadow-2xs'
                    : 'hover:text-slate-900'
                }`}
                title="Sağ Köşeye Sabitle"
              >
                Köşeye Yerleştir
              </button>
            </div>

            {/* Reset Range */}
            <button
              type="button"
              onClick={() => applyPreset(0, maxBound)}
              className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition"
              title="Aralığı Sıfırla"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>

            {/* Close */}
            {onClose && (
              <button
                type="button"
                onClick={onClose}
                className="p-1.5 text-slate-400 hover:text-slate-700 rounded-lg hover:bg-slate-100 transition"
                title="Paneli Kapat"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>

        {/* ============================================================== */}
        {/* Airbnb-style Fine-Line Soundwave Histogram                     */}
        {/* ============================================================== */}
        <div className="pt-2 px-2">
          {/* 48 Thin Vertical Lines */}
          <div className="h-16 w-full flex items-end justify-between gap-[2px] sm:gap-[3px]">
            {soundwaveLines.map((line) => {
              const isInRange = line.bucketMax >= localMin && line.bucketMin <= localMax;
              return (
                <div
                  key={line.id}
                  onClick={() => {
                    setLocalMin(line.bucketMin);
                    setLocalMax(line.bucketMax);
                    onRangeChange([line.bucketMin, line.bucketMax]);
                  }}
                  title={`${line.count} bulgu (₺${line.bucketMin.toLocaleString('tr-TR')} - ₺${line.bucketMax.toLocaleString('tr-TR')})`}
                  className="flex-1 h-full flex items-end cursor-pointer group py-0.5"
                >
                  <div
                    className={`w-full rounded-full transition-all duration-75 group-hover:opacity-100 ${
                      isInRange
                        ? 'bg-sky-600 group-hover:bg-sky-700 shadow-2xs'
                        : 'bg-slate-200 group-hover:bg-slate-300'
                    }`}
                    style={{ height: `${line.heightPct}%` }}
                  />
                </div>
              );
            })}
          </div>

          {/* ============================================================ */}
          {/* Dual Thumb Slider Controls (Super responsive 60fps)          */}
          {/* ============================================================ */}
          <div className="relative w-full h-8 flex items-center mt-1">
            {/* Base Background Track */}
            <div className="absolute left-0 right-0 h-1.5 bg-slate-200 rounded-full" />

            {/* Active Colored Segment between Thumbs */}
            <div
              className="absolute h-1.5 bg-sky-600 rounded-full transition-all duration-75"
              style={{
                left: `${minPercent}%`,
                width: `${Math.max(0, maxPercent - minPercent)}%`,
              }}
            />

            {/* Left Thumb (Min Value) */}
            <input
              type="range"
              min={0}
              max={maxBound}
              step={step}
              value={localMin}
              onChange={handleMinChange}
              onPointerUp={handleCommit}
              onTouchEnd={handleCommit}
              className="absolute left-0 w-full appearance-none bg-transparent pointer-events-none z-20 cursor-grab active:cursor-grabbing
                [&::-webkit-slider-thumb]:pointer-events-auto [&::-webkit-slider-thumb]:appearance-none
                [&::-webkit-slider-thumb]:h-5 [&::-webkit-slider-thumb]:w-5 [&::-webkit-slider-thumb]:rounded-full
                [&::-webkit-slider-thumb]:bg-white [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-sky-600
                [&::-webkit-slider-thumb]:shadow-md [&::-webkit-slider-thumb]:transition-transform [&::-webkit-slider-thumb]:duration-75
                hover:[&::-webkit-slider-thumb]:scale-110 active:[&::-webkit-slider-thumb]:scale-125
                [&::-moz-range-thumb]:pointer-events-auto [&::-moz-range-thumb]:h-5 [&::-moz-range-thumb]:w-5
                [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:bg-white [&::-moz-range-thumb]:border-2
                [&::-moz-range-thumb]:border-sky-600 [&::-moz-range-thumb]:shadow-md"
            />

            {/* Right Thumb (Max Value) */}
            <input
              type="range"
              min={0}
              max={maxBound}
              step={step}
              value={localMax}
              onChange={handleMaxChange}
              onPointerUp={handleCommit}
              onTouchEnd={handleCommit}
              className="absolute left-0 w-full appearance-none bg-transparent pointer-events-none z-30 cursor-grab active:cursor-grabbing
                [&::-webkit-slider-thumb]:pointer-events-auto [&::-webkit-slider-thumb]:appearance-none
                [&::-webkit-slider-thumb]:h-5 [&::-webkit-slider-thumb]:w-5 [&::-webkit-slider-thumb]:rounded-full
                [&::-webkit-slider-thumb]:bg-white [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-sky-600
                [&::-webkit-slider-thumb]:shadow-md [&::-webkit-slider-thumb]:transition-transform [&::-webkit-slider-thumb]:duration-75
                hover:[&::-webkit-slider-thumb]:scale-110 active:[&::-webkit-slider-thumb]:scale-125
                [&::-moz-range-thumb]:pointer-events-auto [&::-moz-range-thumb]:h-5 [&::-moz-range-thumb]:w-5
                [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:bg-white [&::-moz-range-thumb]:border-2
                [&::-moz-range-thumb]:border-sky-600 [&::-moz-range-thumb]:shadow-md"
            />
          </div>
        </div>

        {/* ============================================================== */}
        {/* Airbnb-style Min & Max Price Inputs Side-by-Side               */}
        {/* ============================================================== */}
        <div className="grid grid-cols-11 items-center gap-2 pt-1">
          {/* Min Box */}
          <div className="col-span-5 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 focus-within:border-sky-500 focus-within:ring-1 focus-within:ring-sky-500 transition">
            <label className="block text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
              Minimum
            </label>
            <div className="flex items-center gap-1 mt-0.5">
              <span className="text-xs font-semibold text-slate-400">₺</span>
              <input
                type="text"
                value={Math.round(localMin).toLocaleString('tr-TR')}
                onChange={handleDirectMinInput}
                onBlur={handleCommit}
                className="w-full bg-transparent text-xs font-bold text-slate-800 font-mono focus:outline-none"
              />
            </div>
          </div>

          {/* Dash separator */}
          <div className="col-span-1 text-center text-slate-300 font-bold select-none text-sm">
            —
          </div>

          {/* Max Box */}
          <div className="col-span-5 bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 focus-within:border-sky-500 focus-within:ring-1 focus-within:ring-sky-500 transition">
            <label className="block text-[10px] font-semibold text-slate-500 uppercase tracking-wider">
              Maksimum
            </label>
            <div className="flex items-center gap-1 mt-0.5">
              <span className="text-xs font-semibold text-slate-400">₺</span>
              <input
                type="text"
                value={Math.round(localMax).toLocaleString('tr-TR')}
                onChange={handleDirectMaxInput}
                onBlur={handleCommit}
                className="w-full bg-transparent text-xs font-bold text-slate-800 font-mono focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* ============================================================== */}
        {/* Quick Filter Presets                                           */}
        {/* ============================================================== */}
        <div className="flex items-center justify-between pt-1 text-[11px]">
          <span className="text-slate-400 font-medium">Hızlı Seçim:</span>
          <div className="flex items-center gap-1.5 flex-wrap justify-end">
            <button
              type="button"
              onClick={() => applyPreset(0, maxBound)}
              className="px-2.5 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium transition"
            >
              Tümü
            </button>
            <button
              type="button"
              onClick={() => applyPreset(5000, maxBound)}
              className="px-2.5 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium transition"
            >
              &gt; ₺5.000
            </button>
            <button
              type="button"
              onClick={() => applyPreset(1000, 5000)}
              className="px-2.5 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium transition"
            >
              ₺1.000 - ₺5.000
            </button>
            <button
              type="button"
              onClick={() => applyPreset(0, 1000)}
              className="px-2.5 py-1 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium transition"
            >
              &lt; ₺1.000
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
