import { useState, useEffect, useRef, useCallback } from 'react';
import { stockService } from '../services/api.js';

const PERIODS = [
  { label: '1D',  value: '1d'  },
  { label: '1W',  value: '1w'  },
  { label: '1M',  value: '1mo' },
  { label: '3M',  value: '3mo' },
  { label: '1Y',  value: '1y'  },
  { label: '5Y',  value: '5y'  },
  { label: 'ALL', value: 'all' },
];

const W = 800;
const H = 280;
const PAD = { top: 16, right: 16, bottom: 36, left: 62 };
const CW = W - PAD.left - PAD.right;
const CH = H - PAD.top - PAD.bottom;

function formatDate(dateStr, period) {
  if (!dateStr) return '';
  // For 1D, dateStr is already "MM/DD HH:MM"
  if (period === '1d') return dateStr;
  // For short periods show month/day, for long periods show month/year
  const parts = dateStr.split('-');
  if (parts.length < 2) return dateStr;
  const [year, month, day] = parts;
  const months = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const mLabel = months[parseInt(month, 10) - 1] || month;
  if (period === '1w' || period === '1mo') return `${mLabel} ${day}`;
  if (period === '3mo' || period === '6mo') return `${mLabel} ${day}`;
  return `${mLabel} '${year.slice(2)}`;
}

function formatPrice(val) {
  if (val == null) return 'N/A';
  return `$${Number(val).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export default function LineChart({ ticker }) {
  const [period, setPeriod] = useState('1y');
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [hoverIdx, setHoverIdx] = useState(null);
  const svgRef = useRef(null);

  useEffect(() => {
    fetchData();
  }, [ticker, period]);

  const fetchData = async () => {
    setLoading(true);
    setError(false);
    setHoverIdx(null);
    try {
      let points = [];
      if (period === '1d') {
        const res = await stockService.getIntraday(ticker);
        points = (res.data?.data || []).map(d => ({ date: d.date, close: d.close }));
      } else {
        const res = await stockService.getHistory(ticker, period === 'all' ? 'all' : period);
        points = (res.data?.data || []).map(d => ({ date: d.date, close: d.close }));
      }
      setData(points.filter(d => d.close != null));
    } catch {
      setError(true);
      setData([]);
    } finally {
      setLoading(false);
    }
  };

  // ── Scale helpers ──────────────────────────────────────
  const closes = data.map(d => d.close);
  const minVal = closes.length ? Math.min(...closes) : 0;
  const maxVal = closes.length ? Math.max(...closes) : 1;
  const range  = maxVal - minVal || 1;
  const buf    = range * 0.06;
  const lo     = minVal - buf;
  const hi     = maxVal + buf;

  const xOf = (i) => PAD.left + (i / Math.max(data.length - 1, 1)) * CW;
  const yOf = (v) => PAD.top + CH - ((v - lo) / (hi - lo)) * CH;

  // ── Build SVG path ────────────────────────────────────
  const linePath = data.length < 2 ? '' :
    data.map((d, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)} ${yOf(d.close).toFixed(1)}`).join(' ');

  const areaPath = linePath
    ? `${linePath} L${xOf(data.length - 1).toFixed(1)} ${(PAD.top + CH).toFixed(1)} L${PAD.left} ${(PAD.top + CH).toFixed(1)} Z`
    : '';

  const isPositive = closes.length >= 2
    ? closes[closes.length - 1] >= closes[0]
    : true;
  const lineColor  = isPositive ? '#22c55e' : '#ef4444';
  const gradId     = `lg-${ticker}-${period}`;

  // ── Y-axis labels ──────────────────────────────────────
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map(t => ({
    y: PAD.top + CH - t * CH,
    val: lo + t * (hi - lo),
  }));

  // ── X-axis labels ─────────────────────────────────────
  const xTickIdxs = data.length > 0
    ? [0, 0.25, 0.5, 0.75, 1].map(t => Math.round(t * (data.length - 1)))
    : [];

  // ── Hover ─────────────────────────────────────────────
  const handleMouseMove = useCallback((e) => {
    if (!svgRef.current || data.length < 2) return;
    const rect = svgRef.current.getBoundingClientRect();
    const relX = (e.clientX - rect.left) / rect.width * W - PAD.left;
    const idx = Math.round((relX / CW) * (data.length - 1));
    setHoverIdx(Math.max(0, Math.min(data.length - 1, idx)));
  }, [data.length]);

  const hoverPoint = hoverIdx !== null ? data[hoverIdx] : null;
  const lastPoint  = data[data.length - 1];
  const firstClose = closes[0];
  const lastClose  = closes[closes.length - 1];
  const changePct  = firstClose && lastClose
    ? ((lastClose - firstClose) / firstClose * 100).toFixed(2)
    : null;

  return (
    <div className="bg-gray-900 rounded-2xl p-5 border border-gray-800 mb-6">

      {/* ── Header row ── */}
      <div className="flex items-start justify-between mb-4">
        {/* Period tabs */}
        <div className="flex items-center gap-0.5">
          {PERIODS.map(p => (
            <button
              key={p.value}
              onClick={() => setPeriod(p.value)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                period === p.value
                  ? 'bg-blue-600 text-white shadow'
                  : 'text-gray-400 hover:text-white hover:bg-gray-800'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>

        {/* Hover info or default summary */}
        <div className="text-right">
          {hoverPoint ? (
            <>
              <p className="text-white font-bold text-base">{formatPrice(hoverPoint.close)}</p>
              <p className="text-gray-500 text-xs">{formatDate(hoverPoint.date, period)}</p>
            </>
          ) : (
            lastPoint && (
              <>
                <p className="text-white font-bold text-base">{formatPrice(lastClose)}</p>
                {changePct !== null && (
                  <p className={`text-xs font-medium ${isPositive ? 'text-green-400' : 'text-red-400'}`}>
                    {isPositive ? '+' : ''}{changePct}% this period
                  </p>
                )}
              </>
            )
          )}
        </div>
      </div>

      {/* ── Chart body ── */}
      {loading ? (
        <div className="flex items-center justify-center h-56">
          <div className="w-7 h-7 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
        </div>
      ) : error || data.length === 0 ? (
        <div className="flex items-center justify-center h-56 text-gray-600 text-sm">
          No data available for this period
        </div>
      ) : (
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          className="w-full select-none"
          style={{ cursor: 'crosshair' }}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%"   stopColor={lineColor} stopOpacity="0.25" />
              <stop offset="100%" stopColor={lineColor} stopOpacity="0"    />
            </linearGradient>
            <clipPath id={`clip-${ticker}`}>
              <rect x={PAD.left} y={PAD.top} width={CW} height={CH} />
            </clipPath>
          </defs>

          {/* Grid lines + Y labels */}
          {yTicks.map(({ y, val }) => (
            <g key={val}>
              <line
                x1={PAD.left} x2={W - PAD.right}
                y1={y} y2={y}
                stroke="#1f2937" strokeWidth="1"
              />
              <text
                x={PAD.left - 8} y={y + 4}
                fill="#6b7280" fontSize="11" textAnchor="end"
              >
                {val >= 1000 ? `$${(val / 1000).toFixed(1)}k` : `$${val.toFixed(val < 10 ? 2 : 0)}`}
              </text>
            </g>
          ))}

          {/* Clipped area fill */}
          <path d={areaPath} fill={`url(#${gradId})`} clipPath={`url(#clip-${ticker})`} />

          {/* Price line */}
          <path
            d={linePath}
            fill="none"
            stroke={lineColor}
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
            clipPath={`url(#clip-${ticker})`}
          />

          {/* Hover crosshair + dot */}
          {hoverIdx !== null && hoverPoint && (
            <>
              <line
                x1={xOf(hoverIdx)} x2={xOf(hoverIdx)}
                y1={PAD.top} y2={PAD.top + CH}
                stroke="#4b5563" strokeWidth="1" strokeDasharray="4,3"
              />
              <circle
                cx={xOf(hoverIdx)} cy={yOf(hoverPoint.close)}
                r="5" fill={lineColor} stroke="#111827" strokeWidth="2"
              />
            </>
          )}

          {/* X labels */}
          {xTickIdxs.map((idx) => {
            const d = data[idx];
            if (!d) return null;
            return (
              <text
                key={idx}
                x={xOf(idx)} y={H - 8}
                fill="#6b7280" fontSize="11" textAnchor="middle"
              >
                {formatDate(d.date, period)}
              </text>
            );
          })}
        </svg>
      )}
    </div>
  );
}