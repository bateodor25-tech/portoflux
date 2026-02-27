/**
 * StockChart.jsx — TradingView-style chart (SimFin backend)
 * npm install lightweight-charts
 */

import { useState, useEffect, useRef, useCallback } from 'react';
import { createChart, CrosshairMode } from 'lightweight-charts';
import { stockService } from '../services/api.js';

// ─── Theme ─────────────────────────────────────────────────
const C = {
  bg:        '#030712',
  bgCard:    '#0d1117',
  grid:      '#0f172a',
  border:    '#1e293b',
  text:      '#94a3b8',
  up:        '#22c55e',
  down:      '#ef4444',
  blue:      '#3b82f6',
  blueAlpha: 'rgba(59,130,246,0.15)',
  ma21:      '#f59e0b',
  ma50:      '#3b82f6',
  ma200:     '#a855f7',
  bb:        '#22d3ee',
  rsi:       '#f472b6',
  macd:      '#60a5fa',
  signal:    '#fbbf24',
};

const BASE_OPTS = {
  layout: {
    background: { type: 'solid', color: C.bg },
    textColor: C.text,
    fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
  },
  grid: {
    vertLines: { color: C.grid },
    horzLines: { color: C.grid },
  },
  crosshair: {
    mode: CrosshairMode.Normal,
    vertLine: { color: '#334155', labelBackgroundColor: '#1e293b' },
    horzLine: { color: '#334155', labelBackgroundColor: '#1e293b' },
  },
  rightPriceScale: { borderColor: C.border },
  timeScale: {
    borderColor: C.border,
    timeVisible: true,
    secondsVisible: false,
    // SimFin timestamps sono Unix seconds (UTC) — forza UTC
    tickMarkFormatter: (time) => {
      const d = new Date(time * 1000);
      return `${d.getUTCFullYear()}-${String(d.getUTCMonth()+1).padStart(2,'0')}-${String(d.getUTCDate()).padStart(2,'0')}`;
    },
  },
  handleScroll: true,
  handleScale:  true,
};

// ─── Timeframes ────────────────────────────────────────────
// resolution: D=daily, W=weekly, M=monthly (aggregati server-side)

const CANDLE_TFS = [
  { label: '1M',  resolution: 'D', days: 30   },
  { label: '3M',  resolution: 'D', days: 90   },
  { label: '1Y',  resolution: 'D', days: 365  },
  { label: '5Y',  resolution: 'W', days: 1825 },
  { label: 'ALL', resolution: 'M', days: 5000 },
];

const LINE_TFS = [
  { label: '1M',  resolution: 'D', days: 30   },
  { label: '3M',  resolution: 'D', days: 90   },
  { label: '1Y',  resolution: 'D', days: 365  },
  { label: '5Y',  resolution: 'W', days: 1825 },
  { label: 'ALL', resolution: 'M', days: 5000 },
];

// ─── Utils ─────────────────────────────────────────────────
function fmt(v, d = 2) {
  if (v == null) return '—';
  return Number(v).toFixed(d);
}

// ─── Sub-components ────────────────────────────────────────

function ToggleRow({ items, active, toggle }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map(({ key, label, color }) => (
        <button
          key={key}
          onClick={() => toggle(key)}
          className="flex items-center gap-1.5 px-2.5 py-1 text-xs rounded-md border transition-all duration-150"
          style={
            active[key]
              ? { borderColor: color, color, backgroundColor: color + '18' }
              : { borderColor: '#1e293b', color: '#475569' }
          }
        >
          <span className="inline-block w-3 h-0.5 rounded-full" style={{ backgroundColor: active[key] ? color : '#475569' }} />
          {label}
        </button>
      ))}
    </div>
  );
}

function PaneLabel({ label, color, value }) {
  return (
    <div className="absolute top-1.5 left-3 z-10 flex items-center gap-2 pointer-events-none">
      <span className="text-xs font-mono" style={{ color }}>{label}</span>
      {value != null && <span className="text-xs font-mono text-slate-400">{fmt(value, 2)}</span>}
    </div>
  );
}

function Spinner() {
  return (
    <div className="absolute inset-0 flex items-center justify-center bg-gray-950/80 z-10 rounded-lg">
      <div className="flex items-center gap-2 text-slate-500 text-sm">
        <span className="w-4 h-4 border-2 border-slate-700 border-t-blue-500 rounded-full animate-spin inline-block" />
        Loading chart…
      </div>
    </div>
  );
}

// ─── Main ──────────────────────────────────────────────────

export default function StockChart({ ticker }) {
  const [chartType, setChartType] = useState('line');
  const [tf, setTf]               = useState(LINE_TFS[2]);   // 1Y default
  const [overlays, setOverlays]   = useState({ ma21: false, ma50: true, ma200: false, bb: false });
  const [techMode, setTechMode]   = useState(false);
  const [panels, setPanels]       = useState({ volume: true, rsi: true, macd: false });
  const [candles, setCandles]     = useState([]);
  const [loading, setLoading]     = useState(false);
  const [error, setError]         = useState('');
  const [hover, setHover]         = useState(null);

  const mainRef = useRef(null);
  const volRef  = useRef(null);
  const rsiRef  = useRef(null);
  const macdRef = useRef(null);
  const chartsRef = useRef({});
  const seriesRef = useRef({});
  const syncRef   = useRef([]);   // unsub functions for time scale sync

  const timeframes = chartType === 'candle' ? CANDLE_TFS : LINE_TFS;

  // ── Fetch ─────────────────────────────────────────────────
  const fetchCandles = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await stockService.getCandles(ticker, tf.resolution, tf.days);
      setCandles(res.data.candles || []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Could not load chart data');
    } finally {
      setLoading(false);
    }
  }, [ticker, tf]);

  useEffect(() => { fetchCandles(); }, [fetchCandles]);

  // Reset tf when chart type changes
  useEffect(() => {
    const tfs = chartType === 'candle' ? CANDLE_TFS : LINE_TFS;
    setTf(tfs[2] ?? tfs[0]);
  }, [chartType]);

  // ── Destroy all charts ────────────────────────────────────
  const destroyCharts = useCallback(() => {
    syncRef.current.forEach(fn => { try { fn(); } catch {} });
    syncRef.current = [];
    Object.values(chartsRef.current).forEach(c => { try { c.remove(); } catch {} });
    chartsRef.current = {};
    seriesRef.current = {};
  }, []);

  // ── Build charts ──────────────────────────────────────────
  const buildCharts = useCallback(() => {
    if (!candles.length || !mainRef.current) return;

    destroyCharts();

    // ── Main chart ───────────────────────────────────────
    const mainChart = createChart(mainRef.current, {
      ...BASE_OPTS,
      autoSize: true,
      rightPriceScale: { ...BASE_OPTS.rightPriceScale, scaleMargins: { top: 0.08, bottom: 0.06 } },
      timeScale: { ...BASE_OPTS.timeScale, visible: !techMode },
    });
    chartsRef.current.main = mainChart;

    // Price series
    let priceSeries;
    if (chartType === 'candle') {
      priceSeries = mainChart.addCandlestickSeries({
        upColor: C.up, downColor: C.down,
        borderVisible: false,
        wickUpColor: C.up, wickDownColor: C.down,
      });
      priceSeries.setData(
        candles.filter(c => c.close != null)
          .map(c => ({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close }))
      );
    } else {
      priceSeries = mainChart.addAreaSeries({
        lineColor: C.blue,
        topColor:  C.blueAlpha,
        bottomColor: 'rgba(59,130,246,0)',
        lineWidth: 2,
        crosshairMarkerRadius: 4,
        crosshairMarkerBorderColor: C.blue,
      });
      priceSeries.setData(
        candles.filter(c => c.close != null).map(c => ({ time: c.time, value: c.close }))
      );
    }
    seriesRef.current.price = priceSeries;

    // MA overlays
    [
      { key: 'ma21',  color: C.ma21,  title: 'MA 21'  },
      { key: 'ma50',  color: C.ma50,  title: 'MA 50'  },
      { key: 'ma200', color: C.ma200, title: 'MA 200' },
    ].forEach(({ key, color, title }) => {
      if (!overlays[key]) return;
      const s = mainChart.addLineSeries({
        color, lineWidth: 1, title,
        crosshairMarkerVisible: false,
        lastValueVisible: true,
        priceLineVisible: false,
      });
      s.setData(candles.filter(c => c[key] != null).map(c => ({ time: c.time, value: c[key] })));
      seriesRef.current[key] = s;
    });

    // Bollinger Bands
    if (overlays.bb) {
      const addBand = (key, isDashed) => {
        const s = mainChart.addLineSeries({
          color: C.bb, lineWidth: 1,
          lineStyle: isDashed ? 2 : 0,
          crosshairMarkerVisible: false,
          lastValueVisible: false,
          priceLineVisible: false,
        });
        s.setData(candles.filter(c => c[key] != null).map(c => ({ time: c.time, value: c[key] })));
        return s;
      };
      seriesRef.current.bb_upper = addBand('bb_upper', false);
      seriesRef.current.bb_mid   = addBand('bb_mid',   true);
      seriesRef.current.bb_lower = addBand('bb_lower', false);
    }

    // Hover
    mainChart.subscribeCrosshairMove((param) => {
      if (!param.time || !param.point) { setHover(null); return; }
      const bar = param.seriesData?.get(priceSeries);
      if (!bar) return;
      setHover({ time: param.time, open: bar.open, high: bar.high, low: bar.low, close: bar.close ?? bar.value, value: bar.value });
    });

    if (!techMode) {
      mainChart.timeScale().fitContent();
      return;
    }

    // ── Sub-panes (techMode only) ────────────────────────
    const subCharts = [];

    const createSub = (ref, height, timeVisible) => {
      if (!ref?.current) return null;
      const chart = createChart(ref.current, {
        ...BASE_OPTS,
        autoSize: true,
        height,
        rightPriceScale: { borderColor: C.border, scaleMargins: { top: 0.1, bottom: 0.1 } },
        timeScale: { ...BASE_OPTS.timeScale, visible: timeVisible },
      });
      subCharts.push(chart);
      return chart;
    };

    // Volume
    if (panels.volume) {
      const vc = createSub(volRef, 90, false);
      if (vc) {
        chartsRef.current.volume = vc;
        const vs = vc.addHistogramSeries({ priceFormat: { type: 'volume' }, priceScaleId: 'vol' });
        vc.priceScale('vol').applyOptions({ scaleMargins: { top: 0.1, bottom: 0 } });
        vs.setData(
          candles.filter(c => c.volume != null).map(c => ({
            time: c.time, value: c.volume,
            color: (c.close ?? 0) >= (c.open ?? 0) ? C.up + '80' : C.down + '80',
          }))
        );
        seriesRef.current.volume = vs;
      }
    }

    // RSI
    if (panels.rsi) {
      const rc = createSub(rsiRef, 110, false);
      if (rc) {
        chartsRef.current.rsi = rc;
        const rs = rc.addLineSeries({ color: C.rsi, lineWidth: 1, title: 'RSI', lastValueVisible: true, priceLineVisible: false });
        const rsiData = candles.filter(c => c.rsi != null).map(c => ({ time: c.time, value: c.rsi }));
        rs.setData(rsiData);
        seriesRef.current.rsi = rs;
        if (rsiData.length > 1) {
          [70, 30].forEach(lvl => {
            const ls = rc.addLineSeries({ color: '#334155', lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
            ls.setData([{ time: rsiData[0].time, value: lvl }, { time: rsiData[rsiData.length - 1].time, value: lvl }]);
          });
        }
      }
    }

    // MACD
    if (panels.macd) {
      const mc = createSub(macdRef, 110, true);
      if (mc) {
        chartsRef.current.macd = mc;
        const hist = mc.addHistogramSeries({ priceScaleId: '' });
        hist.setData(candles.filter(c => c.macd_hist != null).map(c => ({ time: c.time, value: c.macd_hist, color: c.macd_hist >= 0 ? C.up + 'aa' : C.down + 'aa' })));
        const ml = mc.addLineSeries({ color: C.macd, lineWidth: 1, title: 'MACD', priceLineVisible: false, lastValueVisible: true });
        ml.setData(candles.filter(c => c.macd != null).map(c => ({ time: c.time, value: c.macd })));
        const sl = mc.addLineSeries({ color: C.signal, lineWidth: 1, title: 'Signal', priceLineVisible: false, lastValueVisible: true });
        sl.setData(candles.filter(c => c.macd_signal != null).map(c => ({ time: c.time, value: c.macd_signal })));
      }
    }

    // Sync timescales
    const allCharts = [mainChart, ...subCharts];
    allCharts.forEach(src => {
      const handler = (range) => {
        if (!range) return;
        allCharts.forEach(dst => { if (dst !== src) { try { dst.timeScale().setVisibleLogicalRange(range); } catch {} } });
      };
      src.timeScale().subscribeVisibleLogicalRangeChange(handler);
      syncRef.current.push(() => { try { src.timeScale().unsubscribeVisibleLogicalRangeChange(handler); } catch {} });
    });

    mainChart.timeScale().fitContent();
  }, [candles, chartType, overlays, techMode, panels, destroyCharts]);

  useEffect(() => {
    if (!candles.length) return;
    // small defer to let DOM mount
    const t = setTimeout(buildCharts, 30);
    return () => { clearTimeout(t); destroyCharts(); };
  }, [candles, chartType, overlays, techMode, panels]);

  useEffect(() => () => destroyCharts(), [destroyCharts]);

  const toggleOverlay = k => setOverlays(p => ({ ...p, [k]: !p[k] }));
  const togglePanel   = k => setPanels(p  => ({ ...p, [k]: !p[k] }));

  const isUp = hover ? (hover.close ?? hover.value ?? 0) >= (hover.open ?? hover.close ?? 0) : true;

  const OVERLAY_ITEMS = [
    { key: 'ma21',  label: 'MA 21',  color: C.ma21  },
    { key: 'ma50',  label: 'MA 50',  color: C.ma50  },
    { key: 'ma200', label: 'MA 200', color: C.ma200 },
    { key: 'bb',    label: 'BB',     color: C.bb    },
  ];

  const PANEL_ITEMS = [
    { key: 'volume', label: 'Volume',    color: '#818cf8' },
    { key: 'rsi',    label: 'RSI (14)',  color: C.rsi    },
    { key: 'macd',   label: 'MACD',      color: C.macd   },
  ];

  // ── Toolbar ───────────────────────────────────────────────
  const Toolbar = ({ compact = false }) => (
    <div className={`flex items-center flex-wrap gap-2 ${compact ? 'mb-0' : 'mb-4'}`}>
      {/* Chart type */}
      <div className="flex rounded-lg overflow-hidden border border-slate-800">
        {[{ val: 'line', icon: '∿', label: 'Line' }, { val: 'candle', icon: '⊟', label: 'Candle' }].map(({ val, icon, label }) => (
          <button key={val} onClick={() => setChartType(val)}
            className={`px-3 py-1.5 text-xs font-medium transition-colors flex items-center gap-1.5 ${chartType === val ? 'bg-blue-600 text-white' : 'bg-slate-900 text-slate-500 hover:text-slate-200'}`}>
            <span>{icon}</span>
            {!compact && <span>{label}</span>}
          </button>
        ))}
      </div>

      {/* Timeframes */}
      <div className="flex items-center gap-1">
        {timeframes.map(t => (
          <button key={t.label} onClick={() => setTf(t)}
            className={`px-2.5 py-1.5 text-xs rounded-md font-medium transition-colors ${tf.label === t.label ? 'bg-blue-600 text-white' : 'text-slate-500 hover:text-slate-200 hover:bg-slate-800'}`}>
            {t.label}
          </button>
        ))}
      </div>

      <div className="flex-1 min-w-[1rem]" />

      {/* Overlays */}
      <ToggleRow items={OVERLAY_ITEMS} active={overlays} toggle={toggleOverlay} />

      {/* Technical toggle */}
      {!compact && (
        <button onClick={() => setTechMode(v => !v)}
          className={`flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-md border font-medium transition-all ${techMode ? 'bg-violet-600/20 border-violet-500/60 text-violet-300' : 'bg-transparent border-slate-700 text-slate-400 hover:border-slate-500 hover:text-slate-200'}`}>
          <span className="text-base leading-none">⊞</span>
          <span>{techMode ? 'Simple' : 'Technical'}</span>
        </button>
      )}
    </div>
  );

  // ── Normal mode ───────────────────────────────────────────
  if (!techMode) {
    return (
      <div className="bg-gray-900 rounded-2xl p-5 border border-gray-800 mb-6">
        <Toolbar />
        {/* Hover OHLC bar for candle mode */}
        {hover && chartType === 'candle' && (
          <div className={`flex items-center gap-4 text-xs font-mono mb-2 ${isUp ? 'text-emerald-400' : 'text-red-400'}`}>
            {[['O', hover.open], ['H', hover.high], ['L', hover.low], ['C', hover.close]].map(([l, v]) => (
              <span key={l}><span className="text-slate-600 mr-1">{l}</span>{fmt(v)}</span>
            ))}
          </div>
        )}
        <div className="relative">
          {loading && <Spinner />}
          {error && !loading && (
            <div className="h-72 flex flex-col items-center justify-center text-slate-600">
              <span className="text-2xl mb-2">⚠</span>
              <span className="text-sm">{error}</span>
            </div>
          )}
          {!error && <div ref={mainRef} style={{ height: 320 }} className="rounded-lg" />}
        </div>
      </div>
    );
  }

  // ── Technical mode (fullscreen) ───────────────────────────
  return (
    <div className="fixed inset-0 z-50 flex flex-col" style={{ background: C.bg, fontFamily: "'JetBrains Mono', monospace" }}>

      {/* Header */}
      <div className="flex items-center gap-3 px-5 py-3 border-b border-slate-800 flex-shrink-0">
        <span className="text-white font-bold tracking-tight">{ticker}</span>
        <span className="text-slate-600 text-xs">·</span>
        <span className="text-slate-500 text-xs">Technical Analysis</span>

        {hover && (
          <div className={`flex items-center gap-3 text-xs font-mono ml-4 ${isUp ? 'text-emerald-400' : 'text-red-400'}`}>
            {chartType === 'candle'
              ? [['O', hover.open], ['H', hover.high], ['L', hover.low], ['C', hover.close]].map(([l, v]) => (
                  <span key={l}><span className="text-slate-700 mr-0.5">{l}</span>{fmt(v)}</span>
                ))
              : <span>{fmt(hover.value)}</span>
            }
          </div>
        )}

        <div className="flex-1" />
        <Toolbar compact />

        <button onClick={() => setTechMode(false)}
          className="ml-2 w-8 h-8 flex items-center justify-center rounded-md text-slate-500 hover:text-white hover:bg-slate-800 transition-colors text-lg">
          ✕
        </button>
      </div>

      {/* Body */}
      <div className="flex flex-1 overflow-hidden min-h-0">

        {/* Sidebar */}
        <div className="w-44 flex-shrink-0 border-r border-slate-800 p-4 space-y-5 overflow-y-auto">
          <div>
            <p className="text-slate-600 text-xs uppercase tracking-wider mb-2.5 font-sans">Overlays</p>
            <div className="space-y-2">
              {OVERLAY_ITEMS.map(({ key, label, color }) => (
                <label key={key} className="flex items-center gap-2 cursor-pointer group" onClick={() => toggleOverlay(key)}>
                  <div className="w-4 h-4 rounded flex items-center justify-center border flex-shrink-0 transition-all"
                    style={overlays[key] ? { backgroundColor: color + '30', border: `1px solid ${color}` } : { border: '1px solid #334155' }}>
                    {overlays[key] && <span className="text-white text-xs leading-none">✓</span>}
                  </div>
                  <span className="w-4 h-0.5 rounded-full flex-shrink-0" style={{ backgroundColor: overlays[key] ? color : '#334155' }} />
                  <span className={`text-xs ${overlays[key] ? 'text-slate-200' : 'text-slate-600 group-hover:text-slate-400'}`}>{label}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="border-t border-slate-800" />

          <div>
            <p className="text-slate-600 text-xs uppercase tracking-wider mb-2.5 font-sans">Panels</p>
            <div className="space-y-2">
              {PANEL_ITEMS.map(({ key, label, color }) => (
                <label key={key} className="flex items-center gap-2 cursor-pointer group" onClick={() => togglePanel(key)}>
                  <div className="w-4 h-4 rounded flex items-center justify-center border flex-shrink-0 transition-all"
                    style={panels[key] ? { backgroundColor: color + '30', border: `1px solid ${color}` } : { border: '1px solid #334155' }}>
                    {panels[key] && <span className="text-white text-xs leading-none">✓</span>}
                  </div>
                  <span className="w-4 h-0.5 rounded-full flex-shrink-0" style={{ backgroundColor: panels[key] ? color : '#334155' }} />
                  <span className={`text-xs ${panels[key] ? 'text-slate-200' : 'text-slate-600 group-hover:text-slate-400'}`}>{label}</span>
                </label>
              ))}
            </div>
          </div>
        </div>

        {/* Charts */}
        <div className="flex-1 flex flex-col min-w-0 p-3 gap-1 relative overflow-hidden">
          {loading && <Spinner />}
          {error && !loading && (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-600">
              <span className="text-2xl mb-2">⚠</span>
              <span className="text-sm">{error}</span>
            </div>
          )}
          {!error && (
            <>
              <div className="flex-1 min-h-0 relative rounded-md overflow-hidden" style={{ minHeight: 220 }}>
                <div ref={mainRef} className="w-full h-full" />
              </div>
              {panels.volume && (
                <div className="relative flex-shrink-0 rounded-md overflow-hidden" style={{ height: 90 }}>
                  <PaneLabel label="VOL" color="#818cf8" />
                  <div ref={volRef} className="w-full h-full" />
                </div>
              )}
              {panels.rsi && (
                <div className="relative flex-shrink-0 rounded-md overflow-hidden" style={{ height: 110 }}>
                  <PaneLabel label="RSI (14)" color={C.rsi} value={candles.length ? candles[candles.length - 1]?.rsi : null} />
                  <div ref={rsiRef} className="w-full h-full" />
                </div>
              )}
              {panels.macd && (
                <div className="relative flex-shrink-0 rounded-md overflow-hidden" style={{ height: 110 }}>
                  <PaneLabel label="MACD (12,26,9)" color={C.macd} />
                  <div ref={macdRef} className="w-full h-full" />
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}