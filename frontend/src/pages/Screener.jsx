import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import Navbar from '../components/Navbar.jsx';
import { screenerService, stockService } from '../services/api.js';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { ScrollReveal, StaggerContainer } from '../components/ScrollReveal.jsx';
import AnimatedNumber from '../components/AnimatedNumber.jsx';
import { 
  TrendingUp, TrendingDown, Search, Filter, Grid3X3, 
  Save, Trash2, RefreshCw, Zap, Layers, ChevronDown,
  ArrowUpDown, X, Loader2, Activity
} from 'lucide-react';

const ADMIN_EMAIL = 'gimihex@gmail.com';

// ─── FORMAT HELPERS ──────────────────────────────────────────
function fmt2(v)   { return v != null ? Number(v).toFixed(2) : '—'; }
function fmtPct(v) { return v != null ? `${Number(v).toFixed(1)}%` : '—'; }

function fmtCap(v) {
  if (v == null) return '—';
  const n = Number(v);
  if (n >= 1e12) return `$${(n / 1e12).toFixed(2)}T`;
  if (n >= 1e9)  return `$${(n / 1e9).toFixed(1)}B`;
  if (n >= 1e6)  return `$${(n / 1e6).toFixed(0)}M`;
  return `$${n.toFixed(0)}`;
}

// ─── ALL AVAILABLE COLUMNS ───────────────────────────────────
const ALL_COLUMNS = [
  { key: 'price', fmt: (v, row) => {
    if (v == null) return '—';
    const chg = row?._change_pct;
    return (
      <span>
        ${Number(v).toFixed(2)}
        {chg != null && (
          <span className={`ml-1.5 text-xs px-1.5 py-0.5 rounded ${chg >= 0 ? 'bg-emerald-500/20 text-emerald-400' : 'bg-rose-500/20 text-rose-400'}`}>
            {chg >= 0 ? '+' : ''}{chg.toFixed(2)}%
          </span>
        )}
      </span>
    );
  }, sortable: true },
  { key: 'market_cap',    fmt: fmtCap, sortable: true },
  { key: 'pe',            fmt: v => fmt2(v), color: v => v != null && v < 15 ? 'green' : v != null && v > 40 ? 'red' : 'gray', sortable: true },
  { key: 'pb',            fmt: v => fmt2(v), color: v => v != null && v < 2  ? 'green' : v != null && v > 8  ? 'red' : 'gray', sortable: true },
  { key: 'ps',            fmt: v => fmt2(v), color: v => v != null && v < 3  ? 'green' : v != null && v > 15 ? 'red' : 'gray', sortable: true },
  { key: 'peg',           fmt: v => fmt2(v), color: v => v != null && v < 1  ? 'green' : v != null && v > 2  ? 'red' : 'gray', sortable: true },
  { key: 'eps',           fmt: v => fmt2(v), color: v => v != null && v > 0  ? 'green' : 'red', sortable: true },
  { key: 'eps_growth1',   fmt: v => fmtPct(v), color: v => v != null && v > 10 ? 'green' : v != null && v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'rev_growth',    fmt: v => fmtPct(v), color: v => v != null && v > 10 ? 'green' : v != null && v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'roe',           fmt: v => fmtPct(v), color: v => v != null && v > 15 ? 'green' : v != null && v < 0 ? 'red' : 'gray', sortable: true },
  { key: 'gross_margin',  fmt: v => fmtPct(v), color: v => v != null && v > 40 ? 'green' : v != null && v < 10 ? 'red' : 'gray', sortable: true },
  { key: 'current_ratio', fmt: v => fmt2(v),   color: v => v != null && v > 1.5 ? 'green' : v != null && v < 1 ? 'red' : 'gray', sortable: true },
  { key: 'graham_upside', fmt: v => {
    if (v == null) return '—';
    return (
      <span className={v > 20 ? 'text-emerald-400 font-semibold' : v > 0 ? 'text-emerald-300' : 'text-rose-400'}>
        {v > 0 ? '+' : ''}{Number(v).toFixed(1)}%
      </span>
    );
  }, sortable: true },
];

const DEFAULT_COLUMNS = ['price', 'market_cap', 'pe', 'pb', 'ps', 'rev_growth', 'roe', 'graham_upside'];

const COLOR_CLASS = { green: 'text-emerald-400', red: 'text-rose-400', gray: 'text-gray-300' };

const BADGE_COLORS = {
  'Strong Buy': 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  'Bullish':    'bg-green-500/20 text-green-400 border-green-500/30',
  'Neutral':    'bg-gray-500/20 text-gray-400 border-gray-500/30',
  'Bearish':    'bg-orange-500/20 text-orange-400 border-orange-500/30',
  'Avoid':      'bg-rose-500/20 text-rose-400 border-rose-500/30',
};

// ─── FLUX SCORE CELL ─────────────────────────────────────────
function FluxCell({ ticker, fluxScores, loadingFlux, onCalculate, t }) {
  const score   = fluxScores[ticker];
  const loading = loadingFlux[ticker];
  if (loading) return (
    <div className="flex items-center gap-1.5">
      <Loader2 className="w-3 h-3 text-purple-500 animate-spin" />
      <span className="text-gray-500 text-xs">...</span>
    </div>
  );
  if (score?.flux_score != null) {
    const cls = BADGE_COLORS[score.badge?.label] ?? BADGE_COLORS['Neutral'];
    return (
      <div className="flex items-center gap-1.5">
        <span className="text-white font-semibold text-sm">{score.flux_score.toFixed(0)}</span>
        <span className={`text-xs px-2 py-0.5 rounded-full border ${cls}`}>{score.badge?.label}</span>
      </div>
    );
  }
  return (
    <button onClick={e => { e.stopPropagation(); onCalculate(ticker); }}
      className="text-xs text-purple-400 hover:text-purple-300 border border-purple-500/30 hover:border-purple-400/50 
        px-3 py-1.5 rounded-lg transition-all duration-200 whitespace-nowrap hover:bg-purple-500/10">
      {t('screener.calculate')}
    </button>
  );
}

// ─── COLUMN PICKER ───────────────────────────────────────────
function ColumnPicker({ visible, activeKeys, onToggle, onClose, onReset, t }) {
  if (!visible) return null;

  const groups = [
    { label: 'Price & Size',     keys: ['price', 'market_cap'] },
    { label: 'Valuation',        keys: ['pe', 'pb', 'ps', 'peg', 'eps', 'graham_upside'] },
    { label: 'Growth',           keys: ['rev_growth', 'eps_growth1'] },
    { label: 'Profitability',    keys: ['roe', 'gross_margin'] },
    { label: 'Financial Health', keys: ['current_ratio'] },
  ];

  return (
    <div className="absolute right-0 top-12 z-50 bg-gray-900/95 backdrop-blur-xl border border-gray-700/50 
      rounded-2xl shadow-2xl p-4 w-72 animate-in fade-in zoom-in-95 duration-200">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-white text-sm font-semibold flex items-center gap-2">
          <Grid3X3 className="w-4 h-4 text-emerald-400" />
          {t('screener.columnsVisible')}
        </h3>
        <div className="flex items-center gap-2">
          <button onClick={onReset} className="text-xs text-emerald-400 hover:text-emerald-300 transition-colors">
            {t('screener.resetFilters')}
          </button>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors">
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>
      <div className="space-y-4 max-h-80 overflow-y-auto pr-1 custom-scrollbar">
        {groups.map(g => (
          <div key={g.label}>
            <p className="text-gray-500 text-xs uppercase tracking-wider mb-2 font-medium">{g.label}</p>
            <div className="space-y-1.5">
              {g.keys.map(k => {
                const col    = ALL_COLUMNS.find(c => c.key === k);
                if (!col) return null;
                const active = activeKeys.includes(k);
                return (
                  <label key={k} className="flex items-center gap-3 cursor-pointer group p-1.5 rounded-lg hover:bg-white/5 transition-colors">
                    <div className="relative">
                      <input type="checkbox" checked={active} onChange={() => onToggle(k)}
                        className="w-4 h-4 accent-emerald-500 rounded border-gray-600" />
                    </div>
                    <span className={`text-sm ${active ? 'text-white' : 'text-gray-400'} group-hover:text-gray-200 transition-colors`}>
                      {t(`screener.colLabels.${k}`, k)}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>
        ))}
      </div>
      <p className="text-gray-500 text-xs mt-4 pt-3 border-t border-gray-800">
        <span className="text-emerald-400 font-medium">{activeKeys.length}</span> {t('screener.activeColumns')}
      </p>
    </div>
  );
}

// ─── SAVE MODAL ──────────────────────────────────────────────
function SaveModal({ visible, onSave, onClose, t }) {
  const [name, setName] = useState('');
  if (!visible) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm
      animate-in fade-in duration-200">
      <div className="bg-gray-900/95 backdrop-blur-xl border border-gray-700/50 rounded-2xl p-6 w-80
        shadow-2xl animate-in zoom-in-95 duration-200">
        <h3 className="text-white font-semibold mb-4 flex items-center gap-2">
          <Save className="w-4 h-4 text-emerald-400" />
          {t('screener.saveModalTitle')}
        </h3>
        <input autoFocus value={name} onChange={e => setName(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && name.trim() && onSave(name.trim())}
          placeholder={t('screener.saveModalPlaceholder')}
          className="w-full bg-gray-800/80 border border-gray-700 rounded-xl px-4 py-3 text-white text-sm 
            focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20 mb-4 transition-all" />
        <div className="flex gap-2">
          <button onClick={() => name.trim() && onSave(name.trim())} disabled={!name.trim()}
            className="flex-1 bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
              disabled:opacity-50 text-white text-sm py-2.5 rounded-xl transition-all duration-200 font-medium
              shadow-lg shadow-emerald-500/20">
            {t('screener.save')}
          </button>
          <button onClick={onClose}
            className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 text-sm py-2.5 rounded-xl transition-all duration-200">
            {t('screener.cancel')}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── FILTER RANGE ────────────────────────────────────────────
function FilterRange({ label, min, max, onMin, onMax }) {
  return (
    <div>
      <label className="text-gray-400 text-xs block mb-1.5 font-medium">{label}</label>
      <div className="flex gap-2">
        <input type="number" value={min} onChange={e => onMin(e.target.value)} placeholder="Min"
          className="w-full bg-gray-800/60 border border-gray-700 rounded-lg px-3 py-2 text-white text-xs 
            focus:outline-none focus:border-emerald-500/50 focus:ring-1 focus:ring-emerald-500/20 transition-all" />
        <input type="number" value={max} onChange={e => onMax(e.target.value)} placeholder="Max"
          className="w-full bg-gray-800/60 border border-gray-700 rounded-lg px-3 py-2 text-white text-xs 
            focus:outline-none focus:border-emerald-500/50 focus:ring-1 focus:ring-emerald-500/20 transition-all" />
      </div>
    </div>
  );
}

// ─── ADMIN REFRESH BUTTON ────────────────────────────────────
function AdminRefreshButton({ onRefresh, refreshing, dbCount, elapsed, t }) {
  const [toast, setToast] = useState('');
  const handleClick = async () => {
    if (refreshing) return;
    try {
      await onRefresh();
      setToast(t('screener.refreshStarted'));
      setTimeout(() => setToast(''), 3000);
    } catch {
      setToast(t('screener.refreshError'));
      setTimeout(() => setToast(''), 3000);
    }
  };
  return (
    <div className="relative">
      <button onClick={handleClick} disabled={refreshing}
        className={`flex items-center gap-2 text-sm px-4 py-2.5 rounded-xl border transition-all duration-200 ${
          refreshing
            ? 'bg-orange-500/10 border-orange-500/30 text-orange-400 cursor-not-allowed'
            : 'bg-rose-500/10 border-rose-500/30 text-rose-400 hover:bg-rose-500/20 hover:border-rose-400/50'
        }`}>
        {refreshing ? (
          <>
            <Loader2 className="w-4 h-4 animate-spin" />
            <span>
              {t('screener.syncing')} {dbCount > 0 ? `${dbCount.toLocaleString()} ${t('screener.companies')}` : ''}
              {elapsed ? ` · ${Math.floor(elapsed / 60)}m${elapsed % 60}s` : ''}
            </span>
          </>
        ) : (
          <><Zap className="w-4 h-4" /><span>Force Refresh</span></>
        )}
      </button>
      {toast && (
        <div className="absolute top-12 right-0 bg-gray-800 border border-gray-700 text-white text-xs px-4 py-2 
          rounded-xl shadow-2xl whitespace-nowrap z-50 animate-in fade-in slide-in-from-top-2">
          {toast}
        </div>
      )}
    </div>
  );
}

// ─── FILTERS INITIAL STATE ───────────────────────────────────
const FILTERS_INITIAL = {
  search: '', sector: '',
  peMin: '', peMax: '', pbMin: '', pbMax: '', psMin: '', psMax: '',
  pegMin: '', pegMax: '', capMin: '', capMax: '',
  revMin: '', revMax: '',
  roeMin: '', roeMax: '',
  grossMarginMin: '', grossMarginMax: '',
  grahamMin: '', grahamMax: '',
  onlyPositiveEps: false, onlyUnderGraham: false,
  hideUnknownSector: false,
};

// ─── MAIN COMPONENT ──────────────────────────────────────────
export default function Screener() {
  const navigate  = useNavigate();
  const { t }     = useTranslation();
  const { user }  = useAuth();
  const isAdmin   = user?.email === ADMIN_EMAIL;

  const [stocks, setStocks]         = useState([]);
  const [loading, setLoading]       = useState(true);
  const [error, setError]           = useState('');
  const [cached, setCached]         = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [dbCount, setDbCount]       = useState(0);
  const [elapsed, setElapsed]       = useState(null);
  const [updatedAt, setUpdatedAt]   = useState(null);
  const [sectors, setSectors]       = useState([]);

  const [activeColumns, setActiveColumns] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('screener_cols')) || DEFAULT_COLUMNS;
      const validKeys = ALL_COLUMNS.map(c => c.key);
      return saved.filter(k => validKeys.includes(k));
    } catch { return DEFAULT_COLUMNS; }
  });
  const [showColPicker, setShowColPicker] = useState(false);

  const [savedScreeners, setSavedScreeners] = useState([]);
  const [showSaveModal, setShowSaveModal]   = useState(false);
  const [showSavedList, setShowSavedList]   = useState(false);
  const isLoggedIn = !!user;

  const [filters, setFilters] = useState(FILTERS_INITIAL);
  const [sortCol, setSortCol] = useState('market_cap');
  const [sortDir, setSortDir] = useState('desc');

  const [fluxScores, setFluxScores]   = useState({});
  const [loadingFlux, setLoadingFlux] = useState({});
  const [livePrices, setLivePrices]   = useState({});

  const pickerRef = useRef(null);

  // ── Poll refresh status ───────────────────────────────────
  useEffect(() => {
    if (!refreshing) return;
    const iv = setInterval(async () => {
      try {
        const res = await screenerService.getRefreshStatus();
        const s = res.data;
        setDbCount(s.companies_in_db || 0);
        setElapsed(s.elapsed_seconds || null);
        if (!s.running && s.companies_in_db > 0) {
          setRefreshing(false);
          setElapsed(null);
          clearInterval(iv);
          screenerService.getStocks().then(r => {
            const data = r.data.stocks || [];
            setStocks(data);
            setDbCount(r.data.count || 0);
            setUpdatedAt(r.data.updated_at);
            setSectors(buildSectors(data));
          });
        }
      } catch {}
    }, 5000);
    return () => clearInterval(iv);
  }, [refreshing]);

  const buildSectors = (data) =>
    [...new Set(data.map(s => s.sector).filter(Boolean).filter(s => s !== 'Unknown'))].sort();

  useEffect(() => {
    setLoading(true);
    screenerService.getStocks()
      .then(res => {
        const data = res.data.stocks || [];
        setStocks(data);
        setCached(res.data.cached);
        setRefreshing(res.data.refreshing || false);
        setDbCount(res.data.count || 0);
        setUpdatedAt(res.data.updated_at);
        setSectors(buildSectors(data));
      })
      .catch(() => setError(t('common.error')))
      .finally(() => setLoading(false));

    if (isLoggedIn) {
      screenerService.getSaved().then(res => setSavedScreeners(res.data)).catch(() => {});
    }
  }, []);

  useEffect(() => {
    localStorage.setItem('screener_cols', JSON.stringify(activeColumns));
  }, [activeColumns]);

  useEffect(() => {
    if (stocks.length === 0) return;
    const tickers = stocks.map(s => s.ticker);
    const BATCH   = 50;
    const fetchBatch = async (batch) => {
      try {
        const headers = {};
        const token = localStorage.getItem('token');
        if (token) headers['Authorization'] = `Bearer ${token}`;
        const res = await fetch(
          `${import.meta.env.VITE_API_URL}/screener/prices-live?tickers=${batch.join(',')}`,
          { headers }
        );
        if (!res.ok) return;
        const data = await res.json();
        setLivePrices(prev => ({ ...prev, ...data.prices }));
      } catch {}
    };
    const batches = [];
    for (let i = 0; i < tickers.length; i += BATCH) batches.push(tickers.slice(i, i + BATCH));
    batches.forEach((b, i) => setTimeout(() => fetchBatch(b), i * 200));
  }, [stocks]);

  useEffect(() => {
    const handler = e => {
      if (pickerRef.current && !pickerRef.current.contains(e.target))
        setShowColPicker(false);
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const handleRefresh = async () => {
    await screenerService.triggerRefresh();
    setRefreshing(true);
  };

  const toggleColumn = key => setActiveColumns(prev =>
    prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]
  );
  const resetColumns  = () => { setActiveColumns(DEFAULT_COLUMNS); setShowColPicker(false); };
  const setFilter     = (key, val) => setFilters(f => ({ ...f, [key]: val }));
  const resetFilters  = () => setFilters(FILTERS_INITIAL);

  const calculateFlux = useCallback(async (ticker) => {
    setLoadingFlux(p => ({ ...p, [ticker]: true }));
    try {
      const res = await stockService.getFluxScore(ticker);
      setFluxScores(p => ({ ...p, [ticker]: res.data }));
    } catch {
      setFluxScores(p => ({ ...p, [ticker]: { error: true } }));
    } finally {
      setLoadingFlux(p => ({ ...p, [ticker]: false }));
    }
  }, []);

  const handleSort = col => {
    if (sortCol === col) setSortDir(d => d === 'asc' ? 'desc' : 'asc');
    else { setSortCol(col); setSortDir('desc'); }
  };

  const handleSaveScreener = async (name) => {
    try {
      await screenerService.saveScreener({ name, filters, columns: activeColumns });
      const res = await screenerService.getSaved();
      setSavedScreeners(res.data);
      setShowSaveModal(false);
    } catch {}
  };

  const handleLoadScreener = (s) => {
    setFilters({ ...FILTERS_INITIAL, ...s.filters });
    const validKeys = ALL_COLUMNS.map(c => c.key);
    setActiveColumns(s.columns.filter(k => validKeys.includes(k)).length
      ? s.columns.filter(k => validKeys.includes(k))
      : DEFAULT_COLUMNS);
    setShowSavedList(false);
  };

  const handleDeleteScreener = async (id) => {
    try {
      await screenerService.deleteScreener(id);
      setSavedScreeners(p => p.filter(s => s.id !== id));
    } catch {}
  };

  const passRange = (val, min, max) => {
    if (min === '' && max === '') return true;
    if (val == null) return false;
    if (min !== '' && val < Number(min)) return false;
    if (max !== '' && val > Number(max)) return false;
    return true;
  };

  const stocksWithLive = useMemo(() => {
    if (Object.keys(livePrices).length === 0) return stocks;
    return stocks.map(s => {
      const live = livePrices[s.ticker];
      if (!live) return s;
      return { ...s, price: live.price, _change_pct: live.change_pct };
    });
  }, [stocks, livePrices]);

  const filtered = useMemo(() => {
    const f = filters;
    return stocksWithLive.filter(s => {
      if (f.hideUnknownSector && (!s.sector || s.sector === 'Unknown')) return false;
      if (f.search) {
        const q = f.search.toUpperCase();
        if (!s.ticker.includes(q) && !s.name?.toLowerCase().includes(f.search.toLowerCase())) return false;
      }
      if (f.sector && s.sector !== f.sector) return false;
      if (!passRange(s.pe,           f.peMin,  f.peMax))  return false;
      if (!passRange(s.pb,           f.pbMin,  f.pbMax))  return false;
      if (!passRange(s.ps,           f.psMin,  f.psMax))  return false;
      if (!passRange(s.peg,          f.pegMin, f.pegMax)) return false;
      if (!passRange(s.market_cap,
        f.capMin !== '' ? Number(f.capMin) * 1e9 : '',
        f.capMax !== '' ? Number(f.capMax) * 1e9 : '')) return false;
      if (!passRange(s.rev_growth,   f.revMin,         f.revMax))         return false;
      if (!passRange(s.roe,          f.roeMin,         f.roeMax))         return false;
      if (!passRange(s.gross_margin, f.grossMarginMin, f.grossMarginMax)) return false;
      if (!passRange(s.graham_upside,f.grahamMin,      f.grahamMax))      return false;
      if (f.onlyPositiveEps  && !(s.eps > 0))           return false;
      if (f.onlyUnderGraham  && !(s.graham_upside > 0)) return false;
      return true;
    });
  }, [stocksWithLive, filters]);

  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      const av = a[sortCol], bv = b[sortCol];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      return sortDir === 'asc' ? av - bv : bv - av;
    });
  }, [filtered, sortCol, sortDir]);

  const activeFiltersCount = Object.entries(filters).filter(([k, v]) => {
    if (k === 'hideUnknownSector') return false;
    if (typeof v === 'boolean') return v;
    return v !== '' && v !== FILTERS_INITIAL[k];
  }).length;

  const visibleCols = ALL_COLUMNS.filter(c => activeColumns.includes(c.key));

  const SortTH = ({ col, label }) => (
    <th
      className="px-4 py-4 text-left text-xs font-medium text-gray-400 uppercase tracking-wider 
        cursor-pointer hover:text-white select-none whitespace-nowrap group transition-colors"
      onClick={() => handleSort(col)}
    >
      <div className="flex items-center gap-1.5">
        {label}
        <ArrowUpDown className={`w-3 h-3 transition-colors ${sortCol === col ? 'text-emerald-400' : 'text-gray-600 group-hover:text-gray-400'}`} />
        {sortCol === col && (
          <span className="text-emerald-400 text-[10px]">{sortDir === 'asc' ? '↑' : '↓'}</span>
        )}
      </div>
    </th>
  );

  const quickFilters = [
    { key: 'onlyPositiveEps',   labelKey: 'screener.onlyPositiveEps' },
    { key: 'onlyUnderGraham',   labelKey: 'screener.onlyUnderGraham' },
    { key: 'hideUnknownSector', labelKey: 'screener.hideUnknownSector' },
  ];

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {showSaveModal && isLoggedIn && (
        <SaveModal visible onSave={handleSaveScreener} onClose={() => setShowSaveModal(false)} t={t} />
      )}
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-screen-2xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {/* ── HEADER ─────────────────────────────────────── */}
        <ScrollReveal animation="slide-up">
          <div className="flex items-center justify-between mb-8 flex-wrap gap-4">
            <div>
              <h1 className="text-3xl font-bold text-white flex items-center gap-3">
                <Layers className="w-8 h-8 text-emerald-400" />
                {t('screener.title')}
              </h1>
              <p className="text-gray-500 text-sm mt-1 flex items-center gap-2 flex-wrap">
                {stocks.length > 0
                  ? `${stocks.length} ${t('screener.subtitle')}`
                  : t('screener.subtitleLoading')}
                {Object.keys(livePrices).length > 0 && (
                  <span className="text-emerald-400 flex items-center gap-1 bg-emerald-500/10 px-2 py-0.5 rounded-full">
                    <Activity className="w-3 h-3" />
                    {t('screener.livePricesCount', { count: Object.keys(livePrices).length })}
                  </span>
                )}
                {updatedAt && (
                  <span className="text-gray-600">
                    {t('screener.dataFrom')} {new Date(updatedAt).toLocaleDateString('ro-RO', { day: '2-digit', month: 'short', year: 'numeric' })}
                  </span>
                )}
              </p>
            </div>
            <div className="flex items-center gap-3 flex-wrap">
              {isLoggedIn && (
                <>
                  <div className="relative">
                    <button onClick={() => setShowSavedList(p => !p)}
                      className="bg-gray-800/80 hover:bg-gray-700 border border-gray-700/50 text-gray-300 
                        text-sm px-4 py-2.5 rounded-xl transition-all duration-200 flex items-center gap-2">
                      <Save className="w-4 h-4" />
                      {t('screener.saved')} 
                      {savedScreeners.length > 0 && <span className="text-emerald-400 font-medium">({savedScreeners.length})</span>}
                    </button>
                    {showSavedList && (
                      <div className="absolute right-0 top-12 z-50 bg-gray-900/95 backdrop-blur-xl border border-gray-700/50 
                        rounded-2xl shadow-2xl w-72 p-3 animate-in fade-in zoom-in-95 duration-200">
                        {savedScreeners.length === 0 ? (
                          <p className="text-gray-500 text-sm p-4 text-center">{t('screener.noSaved')}</p>
                        ) : (
                          <div className="space-y-1">
                            {savedScreeners.map(s => (
                              <div key={s.id} className="flex items-center gap-2 p-2 rounded-xl hover:bg-white/5 group transition-colors">
                                <button onClick={() => handleLoadScreener(s)}
                                  className="flex-1 text-left text-sm text-gray-300 hover:text-white truncate font-medium">
                                  {s.name}
                                </button>
                                <button onClick={() => handleDeleteScreener(s.id)}
                                  className="text-gray-600 hover:text-rose-400 p-1.5 rounded-lg hover:bg-rose-500/10 transition-colors opacity-0 group-hover:opacity-100">
                                  <Trash2 className="w-4 h-4" />
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                  <button onClick={() => setShowSaveModal(true)}
                    className="bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                      text-white text-sm px-4 py-2.5 rounded-xl transition-all duration-200 font-medium
                      shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 flex items-center gap-2">
                    <Save className="w-4 h-4" />
                    {t('screener.saveScreener')}
                  </button>
                </>
              )}
              {isAdmin && (
                <AdminRefreshButton
                  onRefresh={handleRefresh}
                  refreshing={refreshing}
                  dbCount={dbCount}
                  elapsed={elapsed}
                  t={t}
                />
              )}
            </div>
          </div>
        </ScrollReveal>

        <div className="flex flex-col lg:flex-row gap-4 sm:gap-6">
          {/* ── FILTER PANEL ───────────────────────────── */}
          <ScrollReveal animation="slide-right" className="w-full lg:w-60 shrink-0">
            <div className="bg-gray-900/50 backdrop-blur-sm rounded-2xl border border-gray-700/50 p-4 sm:p-5 
              lg:sticky lg:top-24 max-h-[calc(100vh-140px)] overflow-y-auto custom-scrollbar">
              <div className="flex items-center justify-between mb-5">
                <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                  <Filter className="w-4 h-4 text-emerald-400" />
                  {t('screener.filters')}
                </h2>
                {activeFiltersCount > 0 && (
                  <button onClick={resetFilters} className="text-xs text-rose-400 hover:text-rose-300 transition-colors flex items-center gap-1">
                    <X className="w-3 h-3" />
                    {activeFiltersCount}
                  </button>
                )}
              </div>

              <div className="space-y-5">
                {/* Search */}
                <div>
                  <label className="text-gray-400 text-xs block mb-1.5 font-medium">{t('screener.search')}</label>
                  <div className="relative">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-gray-500" />
                    <input type="text" value={filters.search} onChange={e => setFilter('search', e.target.value)}
                      placeholder={t('screener.searchPlaceholder')}
                      className="w-full bg-gray-800/60 border border-gray-700 rounded-xl pl-9 pr-3 py-2.5 
                        text-white text-xs focus:outline-none focus:border-emerald-500/50 focus:ring-1 
                        focus:ring-emerald-500/20 transition-all" />
                  </div>
                </div>

                {/* Sector */}
                <div>
                  <label className="text-gray-400 text-xs block mb-1.5 font-medium">{t('screener.sector')}</label>
                  <div className="relative">
                    <select value={filters.sector} onChange={e => setFilter('sector', e.target.value)}
                      className="w-full bg-gray-800/60 border border-gray-700 rounded-xl px-3 py-2.5 
                        text-white text-xs focus:outline-none focus:border-emerald-500/50 focus:ring-1 
                        focus:ring-emerald-500/20 transition-all appearance-none cursor-pointer">
                      <option value="">{t('screener.allSectors')}</option>
                      {sectors.map(s => <option key={s} value={s}>{s}</option>)}
                    </select>
                    <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500 pointer-events-none" />
                  </div>
                </div>

                {/* Size */}
                <p className="text-gray-500 text-xs uppercase tracking-wider pt-2 font-semibold">{t('screener.size')}</p>
                <FilterRange label={t('screener.marketCapB')} min={filters.capMin} max={filters.capMax}
                  onMin={v => setFilter('capMin', v)} onMax={v => setFilter('capMax', v)} />

                {/* Valuation */}
                <p className="text-gray-500 text-xs uppercase tracking-wider pt-2 font-semibold">{t('screener.valuation')}</p>
                <FilterRange label="P/E"  min={filters.peMin}  max={filters.peMax}
                  onMin={v => setFilter('peMin', v)}  onMax={v => setFilter('peMax', v)} />
                <FilterRange label="P/B"  min={filters.pbMin}  max={filters.pbMax}
                  onMin={v => setFilter('pbMin', v)}  onMax={v => setFilter('pbMax', v)} />
                <FilterRange label="P/S"  min={filters.psMin}  max={filters.psMax}
                  onMin={v => setFilter('psMin', v)}  onMax={v => setFilter('psMax', v)} />
                <FilterRange label="PEG"  min={filters.pegMin} max={filters.pegMax}
                  onMin={v => setFilter('pegMin', v)} onMax={v => setFilter('pegMax', v)} />
                <FilterRange label={t('screener.grahamUpsidePct')} min={filters.grahamMin} max={filters.grahamMax}
                  onMin={v => setFilter('grahamMin', v)} onMax={v => setFilter('grahamMax', v)} />

                {/* Growth */}
                <p className="text-gray-500 text-xs uppercase tracking-wider pt-2 font-semibold">{t('screener.growth2')}</p>
                <FilterRange label={t('screener.revGrowthPct')} min={filters.revMin} max={filters.revMax}
                  onMin={v => setFilter('revMin', v)} onMax={v => setFilter('revMax', v)} />

                {/* Profitability */}
                <p className="text-gray-500 text-xs uppercase tracking-wider pt-2 font-semibold">{t('screener.profitability2')}</p>
                <FilterRange label="ROE (%)" min={filters.roeMin} max={filters.roeMax}
                  onMin={v => setFilter('roeMin', v)} onMax={v => setFilter('roeMax', v)} />
                <FilterRange label={t('screener.grossMarginPct')} min={filters.grossMarginMin} max={filters.grossMarginMax}
                  onMin={v => setFilter('grossMarginMin', v)} onMax={v => setFilter('grossMarginMax', v)} />

                {/* Quick Filters */}
                <p className="text-gray-500 text-xs uppercase tracking-wider pt-2 font-semibold">{t('screener.quickFilters')}</p>
                {quickFilters.map(({ key, labelKey }) => (
                  <label key={key} className="flex items-center gap-3 cursor-pointer group p-1.5 rounded-lg hover:bg-white/5 transition-colors">
                    <div className="relative">
                      <input type="checkbox" checked={filters[key]} onChange={e => setFilter(key, e.target.checked)}
                        className="w-4 h-4 accent-emerald-500 rounded border-gray-600" />
                    </div>
                    <span className="text-gray-400 text-xs group-hover:text-gray-300 transition-colors">{t(labelKey)}</span>
                  </label>
                ))}
              </div>

              <div className="mt-6 pt-5 border-t border-gray-800">
                <p className="text-gray-500 text-sm">
                  <span className="text-white font-semibold text-lg">{sorted.length}</span>
                  <span className="text-gray-600 ml-1">{t('screener.results')}</span>
                  {activeFiltersCount > 0 && (
                    <span className="text-gray-600"> {t('screener.of')} {stocks.length}</span>
                  )}
                </p>
              </div>
            </div>
          </ScrollReveal>

          {/* ── TABLE AREA ────────────────────────────── */}
          <ScrollReveal animation="slide-up" delay={100} className="flex-1 min-w-0">
            <div className="flex items-center justify-end mb-4 relative" ref={pickerRef}>
              <button onClick={() => setShowColPicker(p => !p)}
                className={`flex items-center gap-2 text-sm px-4 py-2.5 rounded-xl border transition-all duration-200 ${
                  showColPicker
                    ? 'bg-emerald-600 border-emerald-500 text-white shadow-lg shadow-emerald-500/20'
                    : 'bg-gray-800/80 border-gray-700/50 text-gray-400 hover:text-white hover:border-gray-600'
                }`}>
                <Grid3X3 className="w-4 h-4" />
                {t('screener.columns')} ({activeColumns.length})
              </button>
              <ColumnPicker
                visible={showColPicker}
                activeKeys={activeColumns}
                onToggle={toggleColumn}
                onClose={() => setShowColPicker(false)}
                onReset={resetColumns}
                t={t}
              />
            </div>

            {refreshing && (
              <div className="bg-amber-500/10 border border-amber-500/20 rounded-2xl p-4 mb-4 flex items-center gap-4">
                <Loader2 className="w-5 h-5 text-amber-400 animate-spin" />
                <div>
                  <p className="text-amber-300 text-sm font-medium">
                    {t('screener.syncingData')}
                    {dbCount > 0 ? ` (${dbCount.toLocaleString()} ${t('screener.companies')})` : ''}
                    {elapsed ? ` · ${Math.floor(elapsed / 60)}m${elapsed % 60}s` : ''}
                  </p>
                  <p className="text-amber-500/70 text-xs">{t('screener.pageAutoUpdate')}</p>
                </div>
              </div>
            )}

            {loading && stocks.length === 0 && (
              <div className="bg-gray-900/50 rounded-3xl border border-gray-700/50 p-20 flex flex-col items-center gap-4">
                <Loader2 className="w-10 h-10 text-emerald-500 animate-spin" />
                <p className="text-gray-400 text-sm">{t('screener.loading')}</p>
              </div>
            )}

            {error && (
              <div className="bg-rose-500/10 border border-rose-500/20 rounded-2xl p-6 text-rose-400 flex items-center gap-3">
                <X className="w-5 h-5" />
                {error}
              </div>
            )}

            {!loading && !error && (
              <div className="bg-gray-900/50 backdrop-blur-sm rounded-2xl border border-gray-700/50 overflow-hidden">
                <div className="overflow-x-auto overflow-y-auto max-h-[calc(100vh-280px)] custom-scrollbar">
                  <table className="min-w-max w-full">
                    <thead className="bg-gray-800/50 border-b border-gray-800 sticky top-0 z-20">
                      <tr>
                        <th className="px-4 py-4 text-left text-xs font-medium text-gray-400 uppercase tracking-wider 
                          sticky left-0 bg-gray-800 z-30 whitespace-nowrap min-w-[180px]">
                          Ticker
                        </th>
                        {visibleCols.map(col => (
                          <SortTH
                            key={col.key}
                            col={col.key}
                            label={t(`screener.colLabels.${col.key}`, col.key)}
                          />
                        ))}
                        <th className="px-4 py-4 text-left text-xs font-medium text-purple-400 uppercase tracking-wider whitespace-nowrap">
                          {t('screener.fluxScore')}
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-800/50">
                      {sorted.length === 0 ? (
                        <tr>
                          <td colSpan={visibleCols.length + 2} className="px-6 py-20 text-center text-gray-500">
                            <div className="flex flex-col items-center gap-3">
                              <Search className="w-12 h-12 text-gray-600" />
                              {t('screener.noResults')}
                            </div>
                          </td>
                        </tr>
                      ) : sorted.map((s, idx) => (
                        <tr key={s.ticker}
                          onClick={() => navigate(`/stock/${s.ticker}`)}
                          className="hover:bg-white/5 cursor-pointer transition-colors group"
                          style={{ animationDelay: `${idx * 10}ms` }}>

                          <td className="px-4 py-4 sticky left-0 bg-gray-900 group-hover:bg-gray-800/50 transition-colors z-10 min-w-[180px]">
                            <p className="text-white font-semibold text-sm group-hover:text-emerald-400 transition-colors">{s.ticker}</p>
                            <p className="text-gray-500 text-xs truncate max-w-[160px]">{s.name !== s.ticker ? s.name : ''}</p>
                            <p className="text-emerald-400/70 text-xs">{s.sector !== 'Unknown' ? s.sector : ''}</p>
                          </td>

                          {visibleCols.map(col => {
                            const val       = s[col.key];
                            const formatted = col.fmt(val, s);
                            const colorKey  = col.color ? col.color(val) : 'gray';
                            const cls       = COLOR_CLASS[colorKey] || 'text-gray-300';

                            if (col.key === 'graham_upside') {
                              return (
                                <td key={col.key} className="px-4 py-4 text-sm whitespace-nowrap">
                                  {val != null ? (
                                    <div>
                                      <span className={val > 20 ? 'text-emerald-400 font-semibold' : val > 0 ? 'text-emerald-300' : 'text-rose-400'}>
                                        {val > 0 ? '+' : ''}{Number(val).toFixed(1)}%
                                      </span>
                                      {s.graham_iv && (
                                        <p className="text-gray-500 text-xs">IV: ${Number(s.graham_iv).toFixed(0)}</p>
                                      )}
                                    </div>
                                  ) : <span className="text-gray-600">—</span>}
                                </td>
                              );
                            }

                            return (
                              <td key={col.key} className={`px-4 py-4 text-sm whitespace-nowrap ${typeof formatted === 'string' ? cls : ''}`}>
                                {formatted}
                              </td>
                            );
                          })}

                          <td className="px-4 py-4 whitespace-nowrap" onClick={e => e.stopPropagation()}>
                            <FluxCell ticker={s.ticker} fluxScores={fluxScores}
                              loadingFlux={loadingFlux} onCalculate={calculateFlux} t={t} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {sorted.length > 0 && (
                  <div className="px-6 py-4 border-t border-gray-800/50 text-xs text-gray-500 flex justify-between items-center bg-gray-900/30">
                    <span>
                      {sorted.length} {t('screener.results')}
                      {activeFiltersCount > 0 && ` (${t('screener.filteredFrom')} ${stocks.length})`}
                    </span>
                    <span className="flex items-center gap-2">
                      <Activity className="w-3 h-3" />
                      {t('screener.footer')}
                    </span>
                  </div>
                )}
              </div>
            )}
          </ScrollReveal>
        </div>
      </div>
    </div>
  );
}
