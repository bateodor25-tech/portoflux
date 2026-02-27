/**
 * StockChart.jsx
 *
 * Mod normal  → grafic simplu linie (foloseste /history care functioneaza)
 * Mod tehnic  → fullscreen: candle/line, MA, BB, EMA, RSI, MACD, Volume
 *
 * Requires: npm install lightweight-charts
 */

import { useState, useEffect, useRef, useCallback } from 'react';
import {
  createChart, CrosshairMode,
  AreaSeries, LineSeries, CandlestickSeries, HistogramSeries,
} from 'lightweight-charts';
import { stockService } from '../services/api.js';

// ─── Design tokens ─────────────────────────────────────────
const C = {
  bg:      '#030712',
  surface: '#0d1117',
  grid:    '#0f172a',
  border:  '#1e293b',
  muted:   '#475569',
  text:    '#94a3b8',
  up:      '#22c55e',
  down:    '#ef4444',
  blue:    '#3b82f6',
  ema9:    '#34d399',
  ma21:    '#f59e0b',
  ma50:    '#3b82f6',
  ma200:   '#a855f7',
  bb:      '#22d3ee',
  rsi:     '#f472b6',
  macd:    '#60a5fa',
  signal:  '#fbbf24',
  vol:     '#6366f1',
};

// ─── Chart base config ─────────────────────────────────────
const chartOpts = (extra = {}) => ({
  layout: {
    background: { type: 'solid', color: C.bg },
    textColor:   C.text,
    fontFamily:  "'JetBrains Mono', monospace",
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
    borderColor:      C.border,
    timeVisible:      true,
    secondsVisible:   false,
    fixLeftEdge:      false,
    fixRightEdge:     true,
  },
  handleScroll: true,
  handleScale:  true,
  ...extra,
});

// ─── Timeframes ────────────────────────────────────────────
const SIMPLE_TFS  = ['1mo','3mo','6mo','1y','2y','5y'];

const TECH_TFS = [
  { label:'1M',  resolution:'D', days:30   },
  { label:'3M',  resolution:'D', days:90   },
  { label:'6M',  resolution:'D', days:180  },
  { label:'1Y',  resolution:'D', days:365  },
  { label:'5Y',  resolution:'W', days:1825 },
  { label:'ALL', resolution:'M', days:5000 },
];

// ─── Helpers ───────────────────────────────────────────────
const fmt = (v, d=2) => v == null ? '—' : Number(v).toFixed(d);

function useChart(containerRef, opts) {
  const chartRef = useRef(null);
  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, { autoSize: true, ...opts });
    chartRef.current = chart;
    return () => { try { chart.remove(); } catch {} chartRef.current = null; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return chartRef;
}

// ─── Simple line chart (stock page) ────────────────────────

function SimpleChart({ ticker, onTechMode }) {
  const [period, setPeriod] = useState('1y');
  const [data,   setData  ] = useState([]);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef(null);

  // Fetch from /history (proven to work)
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    stockService.getHistory(ticker, period)
      .then(res => {
        if (cancelled) return;
        const rows = (res.data.data || [])
          .filter(r => r.close != null)
          .map(r => ({
            time:  r.date,   // YYYY-MM-DD string — lightweight-charts acepta direct
            value: r.close,
          }));
        setData(rows);
      })
      .catch(() => {})
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [ticker, period]);

  // Build/update chart
  useEffect(() => {
    if (!containerRef.current || !data.length) return;

    // Create chart if it doesn't exist
    if (!chartRef.current) {
      chartRef.current = createChart(containerRef.current, {
        ...chartOpts(),
        autoSize: true,
        rightPriceScale: { borderColor: C.border, scaleMargins: { top: 0.08, bottom: 0.04 } },
        timeScale: { borderColor: C.border, timeVisible: true, secondsVisible: false, fixRightEdge: true },
      });
    }

    // Remove old series
    if (seriesRef.current) {
      try { chartRef.current.removeSeries(seriesRef.current); } catch {}
      seriesRef.current = null;
    }

    const series = chartRef.current.addSeries(AreaSeries, {
      lineColor:   C.blue,
      topColor:    'rgba(59,130,246,0.2)',
      bottomColor: 'rgba(59,130,246,0)',
      lineWidth:   2,
      crosshairMarkerRadius:      4,
      crosshairMarkerBorderColor: C.blue,
      priceLineVisible: false,
    });
    series.setData(data);
    seriesRef.current = series;
    chartRef.current.timeScale().fitContent();
  }, [data]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (chartRef.current) { try { chartRef.current.remove(); } catch {} chartRef.current = null; }
    };
  }, []);

  return (
    <div className="bg-gray-900 rounded-2xl p-5 border border-gray-800 mb-6">
      {/* Header row */}
      <div className="flex items-center justify-between mb-4">
        {/* Period tabs */}
        <div className="flex items-center gap-1">
          {SIMPLE_TFS.map(p => (
            <button key={p} onClick={() => setPeriod(p)}
              className={`px-3 py-1.5 text-xs rounded-md font-medium uppercase transition-colors ${
                period === p ? 'bg-blue-600 text-white' : 'text-slate-500 hover:text-slate-200 hover:bg-slate-800'
              }`}>
              {p}
            </button>
          ))}
        </div>

        {/* Technical button */}
        <button onClick={onTechMode}
          className="flex items-center gap-2 px-3 py-1.5 text-xs rounded-md border border-slate-700 text-slate-400 hover:border-violet-500/60 hover:text-violet-300 hover:bg-violet-600/10 transition-all font-medium">
          <span>⊞</span>
          <span>Technical Analysis</span>
        </button>
      </div>

      {/* Chart container */}
      <div className="relative" style={{ height: 300 }}>
        {loading && (
          <div className="absolute inset-0 flex items-center justify-center bg-gray-950/70 z-10 rounded-lg">
            <span className="w-4 h-4 border-2 border-slate-700 border-t-blue-500 rounded-full animate-spin inline-block" />
          </div>
        )}
        <div ref={containerRef} className="w-full h-full rounded-lg" />
      </div>
    </div>
  );
}

// ─── Technical fullscreen chart ─────────────────────────────

const OVERLAY_CFG = [
  { key:'ema9',  label:'EMA 9',  color: C.ema9  },
  { key:'ma21',  label:'MA 21',  color: C.ma21  },
  { key:'ma50',  label:'MA 50',  color: C.ma50  },
  { key:'ma200', label:'MA 200', color: C.ma200 },
  { key:'bb',    label:'BB (20)',color: C.bb    },
];

const PANEL_CFG = [
  { key:'volume', label:'Volume',   color: C.vol  },
  { key:'rsi',    label:'RSI 14',   color: C.rsi  },
  { key:'macd',   label:'MACD',     color: C.macd },
];

function TechChart({ ticker, onClose }) {
  const [chartType, setChartType] = useState('candle');
  const [tf, setTf]               = useState(TECH_TFS[3]);   // 1Y
  const [overlays, setOverlays]   = useState({ ema9:false, ma21:false, ma50:true, ma200:true, bb:false });
  const [panels, setPanels]       = useState({ volume:true, rsi:true, macd:false });
  const [candles, setCandles]     = useState([]);
  const [loading, setLoading]     = useState(false);
  const [error,   setError]       = useState('');
  const [hover,   setHover]       = useState(null);

  const mainRef = useRef(null);
  const volRef  = useRef(null);
  const rsiRef  = useRef(null);
  const macdRef = useRef(null);

  // chart instances + cleanup
  const instances = useRef([]);
  const syncUnsubs = useRef([]);

  const destroyAll = useCallback(() => {
    syncUnsubs.current.forEach(fn => { try { fn(); } catch {} });
    syncUnsubs.current = [];
    instances.current.forEach(c => { try { c.remove(); } catch {} });
    instances.current = [];
  }, []);

  // Fetch candles
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    stockService.getCandles(ticker, tf.resolution, tf.days)
      .then(res => { if (!cancelled) setCandles(res.data.candles || []); })
      .catch(err => { if (!cancelled) setError(err?.response?.data?.detail || 'Failed to load'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [ticker, tf]);

  // Build charts
  useEffect(() => {
    if (!candles.length) return;
    const timer = setTimeout(() => {
      if (!mainRef.current) return;
      destroyAll();

      const mkChart = (ref, extraOpts = {}) => {
        if (!ref?.current) return null;
        const c = createChart(ref.current, {
          ...chartOpts(),
          autoSize: true,
          ...extraOpts,
        });
        instances.current.push(c);
        return c;
      };

      // ── Main chart ────────────────────────────────────
      const main = mkChart(mainRef, {
        rightPriceScale: { borderColor: C.border, scaleMargins: { top: 0.07, bottom: 0.05 } },
        timeScale: { borderColor: C.border, timeVisible: true, secondsVisible: false, fixRightEdge: true, visible: true },
      });
      if (!main) return;

      // Price series
      let priceSeries;
      if (chartType === 'candle') {
        priceSeries = main.addSeries(CandlestickSeries, {
          upColor:      C.up,
          downColor:    C.down,
          borderVisible: false,
          wickUpColor:  C.up,
          wickDownColor:C.down,
        });
        priceSeries.setData(
          candles.filter(c => c.close != null)
            .map(c => ({ time:c.time, open:c.open, high:c.high, low:c.low, close:c.close }))
        );
      } else {
        priceSeries = main.addSeries(LineSeries, {
          color: C.blue, lineWidth: 2,
          crosshairMarkerRadius: 4,
          crosshairMarkerBorderColor: C.blue,
          priceLineVisible: false,
        });
        priceSeries.setData(
          candles.filter(c => c.close != null).map(c => ({ time:c.time, value:c.close }))
        );
      }

      // MA / EMA overlays
      OVERLAY_CFG.filter(o => o.key !== 'bb').forEach(({ key, color }) => {
        if (!overlays[key]) return;
        const s = main.addSeries(LineSeries, {
          color, lineWidth: 1,
          crosshairMarkerVisible: false,
          lastValueVisible: true,
          priceLineVisible: false,
        });
        s.setData(candles.filter(c => c[key] != null).map(c => ({ time:c.time, value:c[key] })));
      });

      // Bollinger Bands
      if (overlays.bb) {
        [
          { key:'bb_upper', dash:false },
          { key:'bb_mid',   dash:true  },
          { key:'bb_lower', dash:false },
        ].forEach(({ key, dash }) => {
          const s = main.addSeries(LineSeries, {
            color: C.bb, lineWidth: 1,
            lineStyle: dash ? 2 : 0,
            crosshairMarkerVisible: false,
            lastValueVisible: false,
            priceLineVisible: false,
          });
          s.setData(candles.filter(c => c[key] != null).map(c => ({ time:c.time, value:c[key] })));
        });
      }

      // Hover crosshair data
      main.subscribeCrosshairMove(param => {
        if (!param.time || !param.point) { setHover(null); return; }
        const bar = param.seriesData?.get(priceSeries);
        if (!bar) return;
        setHover({ open:bar.open, high:bar.high, low:bar.low, close:bar.close??bar.value, value:bar.value });
      });

      main.timeScale().fitContent();

      // ── Sub-panes ─────────────────────────────────────
      const subCharts = [];

      const subOpts = (height, timeVisible) => ({
        height,
        rightPriceScale: { borderColor: C.border, scaleMargins: { top: 0.1, bottom: 0.05 } },
        timeScale: { borderColor: C.border, timeVisible, secondsVisible:false, fixRightEdge:true, visible: timeVisible },
      });

      // Volume
      if (panels.volume && volRef.current) {
        const vc = mkChart(volRef, subOpts(80, false));
        if (vc) {
          subCharts.push(vc);
          const vs = vc.addSeries(HistogramSeries, { priceFormat:{ type:'volume' }, priceScaleId:'vol' });
          vc.priceScale('vol').applyOptions({ scaleMargins:{ top:0.1, bottom:0 } });
          vs.setData(
            candles.filter(c => c.volume != null).map(c => ({
              time:  c.time,
              value: c.volume,
              color: (c.close??0) >= (c.open??0) ? C.up+'80' : C.down+'80',
            }))
          );
        }
      }

      // RSI
      if (panels.rsi && rsiRef.current) {
        const rc = mkChart(rsiRef, subOpts(100, false));
        if (rc) {
          subCharts.push(rc);
          const rs = rc.addSeries(LineSeries, {
            color: C.rsi, lineWidth: 1.5,
            priceLineVisible: false, lastValueVisible: true,
          });
          const rsiData = candles.filter(c => c.rsi != null).map(c => ({ time:c.time, value:c.rsi }));
          rs.setData(rsiData);
          if (rsiData.length > 1) {
            [70, 30].forEach(lvl => {
              const ls = rc.addSeries(LineSeries, {
                color:'#334155', lineWidth:1, lineStyle:2,
                priceLineVisible:false, lastValueVisible:false, crosshairMarkerVisible:false,
              });
              ls.setData([{ time:rsiData[0].time, value:lvl }, { time:rsiData.at(-1).time, value:lvl }]);
            });
          }
        }
      }

      // MACD
      if (panels.macd && macdRef.current) {
        const mc = mkChart(macdRef, subOpts(100, true));
        if (mc) {
          subCharts.push(mc);
          const hist = mc.addSeries(HistogramSeries, { priceScaleId:'' });
          hist.setData(
            candles.filter(c => c.macd_hist != null).map(c => ({
              time:c.time, value:c.macd_hist,
              color: c.macd_hist >= 0 ? C.up+'bb' : C.down+'bb',
            }))
          );
          const ml = mc.addSeries(LineSeries, { color:C.macd, lineWidth:1.5, priceLineVisible:false, lastValueVisible:true });
          ml.setData(candles.filter(c => c.macd != null).map(c => ({ time:c.time, value:c.macd })));
          const sl = mc.addSeries(LineSeries, { color:C.signal, lineWidth:1, priceLineVisible:false, lastValueVisible:true });
          sl.setData(candles.filter(c => c.macd_signal != null).map(c => ({ time:c.time, value:c.macd_signal })));
        }
      }

      // Sync all timescales
      const allCharts = [main, ...subCharts];
      allCharts.forEach(src => {
        const handler = range => {
          if (!range) return;
          allCharts.forEach(dst => {
            if (dst !== src) try { dst.timeScale().setVisibleLogicalRange(range); } catch {}
          });
        };
        src.timeScale().subscribeVisibleLogicalRangeChange(handler);
        syncUnsubs.current.push(() => {
          try { src.timeScale().unsubscribeVisibleLogicalRangeChange(handler); } catch {}
        });
      });

    }, 40);

    return () => { clearTimeout(timer); destroyAll(); };
  }, [candles, chartType, overlays, panels, destroyAll]);

  useEffect(() => () => destroyAll(), [destroyAll]);

  const isUp = hover ? (hover.close ?? hover.value ?? 0) >= (hover.open ?? hover.close ?? 0) : true;

  // ── Sidebar checkbox ──────────────────────────────────────
  const SideCheck = ({ cfg, state, toggle }) => (
    <div className="space-y-2">
      {cfg.map(({ key, label, color }) => (
        <div key={key} className="flex items-center gap-2 cursor-pointer group" onClick={() => toggle(key)}>
          <div className="w-4 h-4 rounded flex items-center justify-center border flex-shrink-0 transition-all"
            style={state[key]
              ? { backgroundColor: color+'28', border:`1px solid ${color}` }
              : { border:'1px solid #334155' }}>
            {state[key] && <span className="text-white text-[10px] leading-none font-bold">✓</span>}
          </div>
          <span className="w-5 h-px rounded-full flex-shrink-0" style={{ backgroundColor: state[key] ? color : '#334155' }} />
          <span className={`text-xs select-none ${state[key] ? 'text-slate-200' : 'text-slate-600 group-hover:text-slate-400'}`}>
            {label}
          </span>
        </div>
      ))}
    </div>
  );

  return (
    <div className="fixed inset-0 z-50 flex flex-col" style={{ background: C.bg, fontFamily:"'JetBrains Mono',monospace" }}>

      {/* ── Top bar ──────────────────────────────────────── */}
      <div className="flex items-center gap-3 px-4 py-2.5 border-b border-slate-800 flex-shrink-0 min-h-0">
        {/* Ticker */}
        <span className="text-white font-bold text-sm">{ticker}</span>
        <span className="text-slate-700">·</span>
        <span className="text-slate-500 text-xs">Technical Analysis</span>

        {/* OHLC hover bar */}
        {hover && (
          <div className={`flex items-center gap-3 text-xs font-mono ml-2 ${isUp ? 'text-emerald-400' : 'text-red-400'}`}>
            {chartType === 'candle'
              ? [['O',hover.open],['H',hover.high],['L',hover.low],['C',hover.close]].map(([l,v])=>(
                  <span key={l}><span className="text-slate-700 mr-0.5">{l}</span>{fmt(v)}</span>
                ))
              : <span>{fmt(hover.value)}</span>
            }
          </div>
        )}

        <div className="flex-1" />

        {/* Chart type */}
        <div className="flex rounded-md overflow-hidden border border-slate-800">
          {[{val:'line',icon:'∿'},{val:'candle',icon:'⊟'}].map(({val,icon})=>(
            <button key={val} onClick={()=>setChartType(val)}
              className={`px-3 py-1.5 text-xs font-medium transition-colors flex items-center gap-1.5 ${
                chartType===val ? 'bg-blue-600 text-white' : 'bg-slate-900 text-slate-500 hover:text-slate-200'
              }`}>
              <span className="text-sm">{icon}</span><span className="capitalize">{val}</span>
            </button>
          ))}
        </div>

        {/* Timeframes */}
        <div className="flex items-center gap-0.5">
          {TECH_TFS.map(t=>(
            <button key={t.label} onClick={()=>setTf(t)}
              className={`px-2.5 py-1.5 text-xs rounded font-medium transition-colors ${
                tf.label===t.label ? 'bg-blue-600 text-white' : 'text-slate-500 hover:text-slate-200 hover:bg-slate-800'
              }`}>
              {t.label}
            </button>
          ))}
        </div>

        {/* Close */}
        <button onClick={onClose}
          className="ml-1 w-7 h-7 flex items-center justify-center rounded text-slate-500 hover:text-white hover:bg-slate-800 transition-colors">
          ✕
        </button>
      </div>

      {/* ── Body ─────────────────────────────────────────── */}
      <div className="flex flex-1 overflow-hidden min-h-0">

        {/* Sidebar */}
        <div className="w-40 flex-shrink-0 border-r border-slate-800 p-4 overflow-y-auto space-y-5">
          <div>
            <p className="text-slate-600 text-[10px] uppercase tracking-widest mb-3 font-sans">Overlays</p>
            <SideCheck
              cfg={OVERLAY_CFG}
              state={overlays}
              toggle={k => setOverlays(p=>({...p,[k]:!p[k]}))}
            />
          </div>
          <div className="border-t border-slate-800" />
          <div>
            <p className="text-slate-600 text-[10px] uppercase tracking-widest mb-3 font-sans">Panels</p>
            <SideCheck
              cfg={PANEL_CFG}
              state={panels}
              toggle={k => setPanels(p=>({...p,[k]:!p[k]}))}
            />
          </div>
        </div>

        {/* Charts */}
        <div className="flex-1 flex flex-col min-w-0 p-2 gap-1 overflow-hidden relative">
          {loading && (
            <div className="absolute inset-0 flex items-center justify-center bg-gray-950/80 z-10">
              <span className="w-5 h-5 border-2 border-slate-700 border-t-blue-500 rounded-full animate-spin" />
            </div>
          )}
          {error && !loading && (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-600">
              <span className="text-3xl mb-2">⚠</span>
              <span className="text-sm">{error}</span>
              <button onClick={()=>setError('')} className="mt-3 text-xs text-blue-400 hover:text-blue-300">Retry</button>
            </div>
          )}
          {!error && (
            <>
              {/* Main price pane — flex-1 takes remaining space */}
              <div ref={mainRef} className="flex-1 min-h-0 rounded-sm" />

              {panels.volume && (
                <div className="flex-shrink-0 relative rounded-sm" style={{height:80}}>
                  <span className="absolute top-1 left-2 z-10 text-[10px] font-mono" style={{color:C.vol}}>VOL</span>
                  <div ref={volRef} className="w-full h-full" />
                </div>
              )}

              {panels.rsi && (
                <div className="flex-shrink-0 relative rounded-sm" style={{height:100}}>
                  <span className="absolute top-1 left-2 z-10 text-[10px] font-mono" style={{color:C.rsi}}>
                    RSI 14 {candles.at(-1)?.rsi != null ? `· ${fmt(candles.at(-1).rsi)}` : ''}
                  </span>
                  <div ref={rsiRef} className="w-full h-full" />
                </div>
              )}

              {panels.macd && (
                <div className="flex-shrink-0 relative rounded-sm" style={{height:100}}>
                  <span className="absolute top-1 left-2 z-10 text-[10px] font-mono" style={{color:C.macd}}>MACD 12·26·9</span>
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

// ─── Root export ───────────────────────────────────────────

export default function StockChart({ ticker }) {
  const [techMode, setTechMode] = useState(false);
  return (
    <>
      <SimpleChart ticker={ticker} onTechMode={() => setTechMode(true)} />
      {techMode && <TechChart ticker={ticker} onClose={() => setTechMode(false)} />}
    </>
  );
}