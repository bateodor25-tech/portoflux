import { useState, useEffect, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis,
  Tooltip, CartesianGrid, PieChart, Pie, Cell, Legend,
  ReferenceLine, BarChart, Bar,
} from 'recharts';
import { useAuth } from '../context/AuthContext.jsx';
import Navbar from '../components/Navbar.jsx';
import { portfolioService, analysisService } from '../services/api.js';
import { useTranslation } from '../context/LanguageContext.jsx';
import { BarChart3 } from 'lucide-react';
import { DEMO_PORTFOLIO } from '../App.jsx';

// Three.js imports for 3D correlation matrix
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, Billboard, Text } from '@react-three/drei';
import { EffectComposer, Bloom } from '@react-three/postprocessing';
import * as THREE from 'three';

const COLORS = ['#3b82f6', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#f97316'];

// ═══════════════════════════════════════════════════════════════
// 3D CORRELATION MATRIX COMPONENTS (from FluxField)
// ═══════════════════════════════════════════════════════════════

function CorrelationBar3D({ x, z, height, color, ticker1, ticker2, correlation, onHover }) {
  const meshRef = useRef();
  const [hovered, setHovered] = useState(false);
  
  const isNegative = correlation < 0;
  const absHeight = Math.max(height, 0.1);
  
  useFrame((state) => {
    if (meshRef.current) {
      const wave = Math.sin(state.clock.elapsedTime * 2 + x * 0.5 + z * 0.5) * 0.05;
      if (isNegative) {
        meshRef.current.position.y = -absHeight / 2 + wave;
      } else {
        meshRef.current.position.y = absHeight / 2 + wave;
      }
      const targetScale = hovered ? 1.15 : 1;
      meshRef.current.scale.setScalar(THREE.MathUtils.lerp(meshRef.current.scale.x, targetScale, 0.1));
    }
  });
  
  const handlePointerOver = () => {
    setHovered(true);
    onHover?.({ ticker1, ticker2, correlation, x, z });
  };
  
  const handlePointerOut = () => {
    setHovered(false);
    onHover?.(null);
  };
  
  return (
    <group position={[x, 0, z]}>
      <mesh 
        ref={meshRef}
        onPointerOver={handlePointerOver}
        onPointerOut={handlePointerOut}
      >
        <boxGeometry args={[0.7, absHeight, 0.7]} />
        <meshStandardMaterial 
          color={color} 
          emissive={color}
          emissiveIntensity={hovered ? 0.6 : 0.25}
          roughness={0.3}
          metalness={0.7}
        />
      </mesh>
      
      {hovered && (
        <Billboard position={[0, isNegative ? -absHeight - 0.6 : absHeight + 0.6, 0]}>
          <Text
            fontSize={0.28}
            color="white"
            anchorX="center"
            anchorY="middle"
            outlineWidth={0.02}
            outlineColor="#000000"
          >
            {correlation.toFixed(2)}
          </Text>
        </Billboard>
      )}
    </group>
  );
}

function CorrelationMatrix3D({ correlations, tickers, t }) {
  const [hoveredCell, setHoveredCell] = useState(null);
  
  const getColor = (val) => {
    if (val >= 0.7) return '#ef4444';
    if (val >= 0.4) return '#f97316';
    if (val >= 0) return '#3b82f6';
    return '#10b981';
  };
  
  const getHeight = (val) => {
    const absVal = Math.abs(val);
    return 0.2 + absVal * 1.8;
  };
  
  const bars = useMemo(() => {
    const result = [];
    const spacing = 1.2;
    const offset = ((tickers.length - 1) * spacing) / 2;
    
    tickers.forEach((t1, i) => {
      tickers.forEach((t2, j) => {
        const cell = correlations.find(d => d.ticker1 === t1 && d.ticker2 === t2);
        const val = i === j ? 1 : (cell?.correlation ?? 0);
        
        result.push({
          key: `${t1}-${t2}`,
          x: i * spacing - offset,
          z: j * spacing - offset,
          height: getHeight(val),
          color: i === j ? '#4b5563' : getColor(val),
          ticker1: t1,
          ticker2: t2,
          correlation: val,
          isDiagonal: i === j
        });
      });
    });
    
    return result;
  }, [correlations, tickers]);
  
  return (
    <div className="relative w-full h-[400px] md:h-[500px] rounded-2xl overflow-hidden bg-gradient-to-b from-gray-900 to-gray-950 border border-gray-800">
      {/* Info panel */}
      {hoveredCell && (
        <div className="absolute top-4 left-4 z-10 bg-gray-900/90 backdrop-blur-xl rounded-xl p-4 border border-gray-800 min-w-[200px]">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-white font-bold">{hoveredCell.ticker1}</span>
            <span className="text-gray-500">↔</span>
            <span className="text-white font-bold">{hoveredCell.ticker2}</span>
          </div>
          <div className="flex items-center gap-2">
            <span 
              className="text-2xl font-bold"
              style={{ color: hoveredCell.correlation >= 0 ? '#3b82f6' : '#10b981' }}
            >
              {(hoveredCell.correlation * 100).toFixed(0)}%
            </span>
            <span className="text-gray-500 text-sm">
              {hoveredCell.correlation >= 0.7 ? t('analysis.highCorr') : 
               hoveredCell.correlation >= 0.4 ? t('analysis.medCorr') : 
               hoveredCell.correlation >= 0 ? t('analysis.lowCorr') : t('analysis.negCorr')}
            </span>
          </div>
        </div>
      )}
      
      <Canvas camera={{ position: [12, 10, 12], fov: 50 }}>
        <color attach="background" args={['#0f172a']} />
        
        <ambientLight intensity={0.4} />
        <directionalLight position={[5, 10, 5]} intensity={1} />
        <pointLight position={[-5, 5, -5]} intensity={0.5} color="#6366f1" />
        
        <gridHelper args={[20, 20, '#1f293b', '#1f293b']} position={[0, 0, 0]} />
        
        {/* Axis labels */}
        {tickers.map((ticker, i) => {
          const spacing = 1.2;
          const offset = ((tickers.length - 1) * spacing) / 2;
          const pos = i * spacing - offset;
          
          return (
            <group key={ticker}>
              <Billboard position={[pos, 0.1, offset + 1]}>
                <Text fontSize={0.25} color="#94a3b8" anchorX="center">
                  {ticker}
                </Text>
              </Billboard>
              <Billboard position={[offset + 1, 0.1, pos]}>
                <Text fontSize={0.25} color="#94a3b8" anchorX="center">
                  {ticker}
                </Text>
              </Billboard>
            </group>
          );
        })}
        
        {/* Correlation bars */}
        {bars.map(bar => (
          <CorrelationBar3D
            key={bar.key}
            x={bar.x}
            z={bar.z}
            height={bar.height}
            color={bar.color}
            ticker1={bar.ticker1}
            ticker2={bar.ticker2}
            correlation={bar.correlation}
            onHover={setHoveredCell}
          />
        ))}
        
        <OrbitControls 
          enablePan={true}
          enableZoom={true}
          enableRotate={true}
          autoRotate={false}
          minDistance={8}
          maxDistance={25}
          maxPolarAngle={Math.PI / 2.2}
        />
        
        <EffectComposer>
          <Bloom intensity={0.8} luminanceThreshold={0.3} />
        </EffectComposer>
      </Canvas>
    </div>
  );
}

// ─── METRIC CARD ────────────────────────────────────────────
function MetricCard({ label, value, interpretation, positive }) {
  return (
    <div className="bg-gray-800 rounded-xl p-4">
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className="text-white font-semibold text-lg">{value ?? 'N/A'}</p>
      {interpretation && (
        <p className={`text-xs mt-1 ${positive === true ? 'text-green-400' : positive === false ? 'text-red-400' : 'text-gray-500'}`}>
          {interpretation}
        </p>
      )}
    </div>
  );
}

// ─── TOOLTIPS ────────────────────────────────────────────────
function EvoTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs">
      <p className="text-gray-400 mb-1">{label}</p>
      <p className="text-white font-semibold">{(payload[0]?.value * 100 - 100).toFixed(2)}% return</p>
    </div>
  );
}

function MCTooltip({ active, payload, dayLabel }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-gray-900 border border-gray-700 rounded-lg px-3 py-2 text-xs space-y-1">
      <p className="text-gray-400">{dayLabel} {payload[0]?.payload?.day}</p>
      {payload.map((p) => (
        <p key={p.dataKey} style={{ color: p.color }}>
          {p.name}: ${Number(p.value).toLocaleString('en-US', { maximumFractionDigits: 0 })}
        </p>
      ))}
    </div>
  );
}

// ─── CORRELATION MATRIX (2D Table) ───────────────────────────
function CorrelationMatrix({ correlations, tickers, t }) {
  // DEBUG: Log to see what we receive
  console.log('[CorrelationMatrix] tickers:', tickers);
  console.log('[CorrelationMatrix] correlations count:', correlations?.length);
  console.log('[CorrelationMatrix] sample correlations:', correlations?.slice(0, 3));
  
  if (!tickers || tickers.length < 2) {
    console.log('[CorrelationMatrix] Not enough tickers');
    return null;
  }
  
  // Build a lookup map for O(1) access
  const corrMap = {};
  correlations.forEach(c => {
    if (!corrMap[c.ticker1]) corrMap[c.ticker1] = {};
    corrMap[c.ticker1][c.ticker2] = c.correlation;
  });
  
  const getColor = (val) => {
    if (val >= 0.7) return 'bg-red-500/60';
    if (val >= 0.4) return 'bg-orange-500/40';
    if (val >= 0)   return 'bg-blue-500/30';
    return 'bg-green-500/30';
  };
  
  return (
    <div className="overflow-x-auto">
      <table className="text-xs">
        <thead>
          <tr>
            <th className="w-16" />
            {tickers.map(tk => (
              <th key={tk} className="text-gray-400 font-medium px-2 py-1 text-center w-16">{tk}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tickers.map(t1 => (
            <tr key={t1}>
              <td className="text-gray-400 font-medium px-2 py-1 text-right">{t1}</td>
              {tickers.map(t2 => {
                // Get correlation value - default to 0 if not found
                let val = 0;
                if (corrMap[t1] && corrMap[t1][t2] !== undefined) {
                  val = corrMap[t1][t2];
                } else if (t1 === t2) {
                  val = 1; // Self correlation is always 1
                }
                
                return (
                  <td key={`${t1}-${t2}`} className={`px-2 py-1 text-center rounded ${getColor(val)}`}>
                    <span className="text-white">{val?.toFixed(2) ?? '0.00'}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex gap-4 mt-3 text-xs text-gray-500">
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-red-500/60 inline-block" /> {t('analysis.highCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-orange-500/40 inline-block" /> {t('analysis.medCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-blue-500/30 inline-block" /> {t('analysis.lowCorr')}</span>
        <span className="flex items-center gap-1"><span className="w-3 h-3 rounded bg-green-500/30 inline-block" /> {t('analysis.negCorr')}</span>
      </div>
    </div>
  );
}

// ─── WEIGHTS TABLE ────────────────────────────────────────────
function WeightsTable({ label, weights, color, tickers }) {
  if (!weights) return null;
  return (
    <div>
      <p className={`text-xs font-semibold mb-2 ${color}`}>{label}</p>
      <div className="space-y-1.5">
        {tickers.map(tk => (
          <div key={tk} className="flex items-center gap-2">
            <span className="text-gray-400 text-xs w-12 shrink-0">{tk}</span>
            <div className="flex-1 bg-gray-700 rounded-full h-1.5">
              <div className="bg-blue-500 h-1.5 rounded-full" style={{ width: `${weights[tk] ?? 0}%` }} />
            </div>
            <span className="text-gray-300 text-xs w-10 text-right">{(weights[tk] ?? 0).toFixed(1)}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ─── MARKOWITZ SVG CHART ──────────────────────────────────────
function MarkowitzChart({ scatter, frontier, current, maxSharpe, minVol, t }) {
  const [tooltip, setTooltip] = useState(null);

  // Canvas dimensions
  const W  = 920, H  = 430;
  const ML = 64,  MR = 140, MT = 20, MB = 54;
  const IW = W - ML - MR;
  const IH = H - MT - MB;

  // Domain from all data
  const allPts = [...(scatter || []), ...(frontier || []), current, maxSharpe, minVol].filter(Boolean);
  const xVals  = allPts.map(p => p.volatility).filter(v => v != null && isFinite(v));
  const yVals  = allPts.map(p => p.return).filter(v => v != null && isFinite(v));
  if (!xVals.length || !yVals.length) return null;

  const xRng = Math.max(...xVals) - Math.min(...xVals) || 1;
  const yRng = Math.max(...yVals) - Math.min(...yVals) || 1;
  const xMin = Math.min(...xVals) - xRng * 0.05;
  const xMax = Math.max(...xVals) + xRng * 0.05;
  const yMin = Math.min(...yVals) - yRng * 0.05;
  const yMax = Math.max(...yVals) + yRng * 0.08;

  const sx = v => ((v - xMin) / (xMax - xMin)) * IW;
  const sy = r => IH - ((r - yMin) / (yMax - yMin)) * IH;

  const dotColor = s => s > 1.5 ? '#10b981' : s > 0.8 ? '#3b82f6' : s > 0 ? '#f59e0b' : '#ef4444';

  // Efficient frontier path
  const fSorted = [...(frontier || [])].sort((a, b) => a.volatility - b.volatility);
  const fPath   = fSorted.length > 1
    ? fSorted.map((p, i) => `${i === 0 ? 'M' : 'L'}${sx(p.volatility).toFixed(1)},${sy(p.return).toFixed(1)}`).join(' ')
    : '';

  // Axis ticks
  const xTicks = Array.from({ length: 7 }, (_, i) => xMin + (i / 6) * (xMax - xMin));
  const yTicks = Array.from({ length: 6 }, (_, i) => yMin + (i / 5) * (yMax - yMin));

  // Special point coords
  const C  = current   ? { x: sx(current.volatility),   y: sy(current.return)   } : null;
  const MS = maxSharpe ? { x: sx(maxSharpe.volatility),  y: sy(maxSharpe.return)  } : null;
  const MV = minVol    ? { x: sx(minVol.volatility),     y: sy(minVol.return)     } : null;

  return (
    <div className="w-full overflow-x-auto relative select-none">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        style={{ minWidth: 560, maxHeight: 500 }}
        onMouseLeave={() => setTooltip(null)}
      >
        <g transform={`translate(${ML},${MT})`}>

          {/* ── Grid ─────────────────────────────── */}
          {yTicks.map((v, i) => (
            <line key={`gy${i}`} x1={0} y1={sy(v)} x2={IW} y2={sy(v)}
              stroke="#1f2937" strokeDasharray="4 3" />
          ))}
          {xTicks.map((v, i) => (
            <line key={`gx${i}`} x1={sx(v)} y1={0} x2={sx(v)} y2={IH}
              stroke="#1f2937" strokeDasharray="4 3" />
          ))}

          {/* ── Scatter cloud (2000 dots) ─────────── */}
          {(scatter || []).map((p, i) => (
            <circle
              key={i}
              cx={sx(p.volatility)}
              cy={sy(p.return)}
              r={2.6}
              fill={dotColor(p.sharpe)}
              opacity={0.4}
              style={{ cursor: 'crosshair' }}
              onMouseEnter={(e) => {
                const svgRect = e.currentTarget.closest('svg').getBoundingClientRect();
                setTooltip({
                  svgX: e.clientX - svgRect.left,
                  svgY: e.clientY - svgRect.top,
                  d: p,
                });
              }}
            />
          ))}

          {/* ── Efficient frontier line ───────────── */}
          {fPath && <>
            {/* glow */}
            <path d={fPath} fill="none" stroke="#93c5fd" strokeWidth={9}
              opacity={0.1} strokeLinecap="round" strokeLinejoin="round" />
            {/* line */}
            <path d={fPath} fill="none" stroke="#60a5fa" strokeWidth={2.8}
              opacity={0.92} strokeLinecap="round" strokeLinejoin="round" />
          </>}

          {/* ── Current ───────────────────────────── */}
          {C && (
            <g style={{ cursor: 'default' }}
              onMouseEnter={e => {
                const r = e.currentTarget.closest('svg').getBoundingClientRect();
                setTooltip({ svgX: e.clientX - r.left, svgY: e.clientY - r.top, d: current, label: 'Current' });
              }}>
              <circle cx={C.x} cy={C.y} r={12} fill="#374151" stroke="#9ca3af" strokeWidth={2} />
              <text x={C.x + 16} y={C.y + 4} fill="#d1d5db" fontSize={11} fontWeight="500">
                {t('analysis.mkw.currentLabel')}
              </text>
            </g>
          )}

          {/* ── Min Volatility ────────────────────── */}
          {MV && (
            <g style={{ cursor: 'default' }}
              onMouseEnter={e => {
                const r = e.currentTarget.closest('svg').getBoundingClientRect();
                setTooltip({ svgX: e.clientX - r.left, svgY: e.clientY - r.top, d: minVol, label: t('analysis.mkw.minVol') });
              }}>
              <polygon
                points={`${MV.x},${MV.y - 13} ${MV.x - 11},${MV.y + 8} ${MV.x + 11},${MV.y + 8}`}
                fill="#10b981" stroke="#6ee7b7" strokeWidth={1.5}
              />
              <text x={MV.x + 16} y={MV.y + 5} fill="#34d399" fontSize={11} fontWeight="500">
                {t('analysis.mkw.minVolLabel')}
              </text>
            </g>
          )}

          {/* ── Max Sharpe ────────────────────────── */}
          {MS && (
            <g style={{ cursor: 'default' }}
              onMouseEnter={e => {
                const r = e.currentTarget.closest('svg').getBoundingClientRect();
                setTooltip({ svgX: e.clientX - r.left, svgY: e.clientY - r.top, d: maxSharpe, label: t('analysis.mkw.maxSharpe') });
              }}>
              <circle cx={MS.x} cy={MS.y} r={13} fill="#eab308" stroke="#fde047" strokeWidth={2} />
              <text x={MS.x} y={MS.y + 5} textAnchor="middle" fill="#000" fontSize={14} fontWeight="bold">★</text>
              <text x={MS.x + 17} y={MS.y + 4} fill="#fbbf24" fontSize={11} fontWeight="500">
                {t('analysis.mkw.maxSharpeLabel')}
              </text>
            </g>
          )}

          {/* ── X Axis ───────────────────────────── */}
          <line x1={0} y1={IH} x2={IW} y2={IH} stroke="#374151" />
          {xTicks.map((v, i) => (
            <g key={`xt${i}`}>
              <line x1={sx(v)} y1={IH} x2={sx(v)} y2={IH + 5} stroke="#4b5563" />
              <text x={sx(v)} y={IH + 17} textAnchor="middle" fill="#6b7280" fontSize={10.5}>
                {v.toFixed(1)}%
              </text>
            </g>
          ))}
          <text x={IW / 2} y={IH + 38} textAnchor="middle" fill="#6b7280" fontSize={12}>
            {t('analysis.mkw.volAxis')}
          </text>

          {/* ── Y Axis ───────────────────────────── */}
          <line x1={0} y1={0} x2={0} y2={IH} stroke="#374151" />
          {yTicks.map((v, i) => (
            <g key={`yt${i}`}>
              <line x1={-5} y1={sy(v)} x2={0} y2={sy(v)} stroke="#4b5563" />
              <text x={-9} y={sy(v) + 4} textAnchor="end" fill="#6b7280" fontSize={10.5}>
                {v.toFixed(1)}%
              </text>
            </g>
          ))}
          <text transform={`translate(-50,${IH / 2}) rotate(-90)`} textAnchor="middle" fill="#6b7280" fontSize={12}>
            {t('analysis.mkw.retAxis')}
          </text>

        </g>
      </svg>

      {/* ── HTML Tooltip overlay ─────────────── */}
      {tooltip && (
        <div
          className="pointer-events-none absolute bg-gray-900/95 border border-gray-700 rounded-lg px-3 py-2 text-xs shadow-xl z-20 min-w-[120px]"
          style={{ left: tooltip.svgX + 14, top: tooltip.svgY - 14 }}
        >
          {tooltip.label && (
            <p className="text-gray-400 font-medium mb-1">{tooltip.label}</p>
          )}
          <p className="text-white">
            Return: <span className="font-semibold text-green-400">{tooltip.d.return?.toFixed(2)}%</span>
          </p>
          <p className="text-white">
            Vol: <span className="font-semibold text-orange-400">{tooltip.d.volatility?.toFixed(2)}%</span>
          </p>
          <p className="text-white">
            Sharpe: <span className="font-semibold text-blue-400">{tooltip.d.sharpe?.toFixed(3)}</span>
          </p>
        </div>
      )}
    </div>
  );
}

// Generate mock analysis data for demo portfolio
const generateDemoStats = () => {
  const tickers = ['MSFT', 'NVDA', 'KO', 'JPM', 'V', 'WMT'];
  const totalValue = DEMO_PORTFOLIO.total_value;
  
  // Calculate weights from holdings
  const weights = {};
  DEMO_PORTFOLIO.holdings.forEach(h => {
    weights[h.ticker] = (h.current_value / totalValue) * 100;
  });

  // Sector allocation
  const sectorMap = {};
  DEMO_PORTFOLIO.holdings.forEach(h => {
    sectorMap[h.sector] = (sectorMap[h.sector] || 0) + (h.current_value / totalValue) * 100;
  });
  const sector_allocation = Object.entries(sectorMap).map(([sector, percentage]) => ({ sector, percentage }));

  // Mock correlation matrix
  const correlation_matrix = [];
  for (let i = 0; i < tickers.length; i++) {
    for (let j = 0; j < tickers.length; j++) {
      let correlation;
      if (i === j) correlation = 1.0;
      else if (tickers[i] === 'MSFT' && tickers[j] === 'NVDA' || tickers[i] === 'NVDA' && tickers[j] === 'MSFT') correlation = 0.75;
      else if (tickers[i] === 'JPM' && tickers[j] === 'V' || tickers[i] === 'V' && tickers[j] === 'JPM') correlation = 0.68;
      else if (tickers[i] === 'KO' && tickers[j] === 'WMT' || tickers[i] === 'WMT' && tickers[j] === 'KO') correlation = 0.45;
      else correlation = 0.3 + Math.random() * 0.3;
      correlation_matrix.push({ ticker1: tickers[i], ticker2: tickers[j], correlation });
    }
  }

  // Mock evolution data (last 12 months)
  const evolution = [];
  const now = new Date();
  let value = 100;
  for (let i = 12; i >= 0; i--) {
    const date = new Date(now.getFullYear(), now.getMonth() - i, 1);
    value = value * (1 + (Math.random() * 0.06 - 0.02));
    evolution.push({ date: date.toISOString().split('T')[0], value: value / 100 });
  }

  return {
    tickers,
    weights,
    sector_allocation,
    correlation_matrix,
    evolution,
    metrics: {
      annual_return: 12.5,
      volatility: 18.3,
      sharpe_ratio: 0.68,
      sortino_ratio: 0.92,
      beta: 0.95,
      alpha: 2.1,
      max_drawdown: -12.8,
      var_95: -2.1,
      calmar_ratio: 0.98,
    },
  };
};

// Generate mock Monte Carlo data
const generateDemoMonteCarlo = (simulations = 500, days = 252) => {
  const initialValue = DEMO_PORTFOLIO.total_value;
  const timeAxis = Array.from({ length: days }, (_, i) => i + 1);
  
  // Generate percentile paths
  const paths = { p95: [], p75: [], p50: [], p25: [], p5: [] };
  
  timeAxis.forEach(day => {
    const t = day / 252;
    const drift = 0.10 * t; // 10% annual return
    const vol = 0.18 * Math.sqrt(t);
    
    paths.p95.push(initialValue * Math.exp(drift + 1.645 * vol));
    paths.p75.push(initialValue * Math.exp(drift + 0.674 * vol));
    paths.p50.push(initialValue * Math.exp(drift));
    paths.p25.push(initialValue * Math.exp(drift - 0.674 * vol));
    paths.p5.push(initialValue * Math.exp(drift - 1.645 * vol));
  });

  const expectedValue = paths.p50[days - 1];
  const expectedReturn = ((expectedValue - initialValue) / initialValue) * 100;

  // Generate histogram
  const histogram = [];
  const bins = 20;
  const minVal = paths.p5[days - 1];
  const maxVal = paths.p95[days - 1];
  const binWidth = (maxVal - minVal) / bins;
  
  for (let i = 0; i < bins; i++) {
    histogram.push({
      range_low: minVal + i * binWidth,
      range_high: minVal + (i + 1) * binWidth,
      pct: Math.exp(-Math.pow((i - bins/2) / (bins/4), 2) / 2) * 15, // Gaussian distribution
    });
  }

  return {
    days,
    time_axis: timeAxis,
    paths,
    stats: {
      initial_value: initialValue,
      expected_value: expectedValue,
      expected_return_pct: expectedReturn.toFixed(2),
      prob_profit: 68,
      var_95_pct: -8.5,
      median_value: paths.p50[days - 1],
      p5_value: paths.p5[days - 1],
      p95_value: paths.p95[days - 1],
    },
    histogram,
  };
};

// Stock expected returns and volatilities (annual %)
const STOCK_PARAMS = {
  MSFT: { ret: 14, vol: 22 },
  NVDA: { ret: 25, vol: 35 },
  KO:   { ret: 8,  vol: 12 },
  JPM:  { ret: 12, vol: 18 },
  V:    { ret: 13, vol: 16 },
  WMT:  { ret: 10, vol: 14 },
};

// Correlation matrix (simplified)
const CORRELATIONS = {
  MSFT: { NVDA: 0.75, KO: 0.25, JPM: 0.35, V: 0.30, WMT: 0.20 },
  NVDA: { MSFT: 0.75, KO: 0.20, JPM: 0.30, V: 0.35, WMT: 0.15 },
  KO:   { MSFT: 0.25, NVDA: 0.20, JPM: 0.40, V: 0.35, WMT: 0.45 },
  JPM:  { MSFT: 0.35, NVDA: 0.30, KO: 0.40, V: 0.65, WMT: 0.30 },
  V:    { MSFT: 0.30, NVDA: 0.35, KO: 0.35, JPM: 0.65, WMT: 0.25 },
  WMT:  { MSFT: 0.20, NVDA: 0.15, KO: 0.45, JPM: 0.30, V: 0.25 },
};

// Generate random portfolio weights that sum to 100%
const generateRandomWeights = (tickers) => {
  let weights = tickers.map(() => Math.random());
  const sum = weights.reduce((a, b) => a + b, 0);
  weights = weights.map(w => (w / sum) * 100);
  const result = {};
  tickers.forEach((t, i) => result[t] = parseFloat(weights[i].toFixed(2)));
  return result;
};

// Calculate portfolio return and volatility
const calculatePortfolioStats = (weights) => {
  const tickers = Object.keys(weights);
  
  // Portfolio return = weighted average
  let portReturn = 0;
  tickers.forEach(t => {
    portReturn += (weights[t] / 100) * STOCK_PARAMS[t].ret;
  });
  
  // Portfolio variance calculation
  let variance = 0;
  tickers.forEach(i => {
    tickers.forEach(j => {
      const cov = i === j 
        ? Math.pow(STOCK_PARAMS[i].vol, 2)
        : STOCK_PARAMS[i].vol * STOCK_PARAMS[j].vol * (CORRELATIONS[i][j] || 0);
      variance += (weights[i] / 100) * (weights[j] / 100) * cov;
    });
  });
  
  const volatility = Math.sqrt(variance);
  const sharpe = (portReturn - 2) / volatility; // Assuming 2% risk-free rate
  
  return { return: portReturn, volatility, sharpe };
};

// Generate mock Markowitz data
const generateDemoMarkowitz = () => {
  const tickers = ['MSFT', 'NVDA', 'KO', 'JPM', 'V', 'WMT'];
  
  // Current portfolio weights (based on actual demo holdings)
  const totalValue = DEMO_PORTFOLIO.total_value;
  const currentWeights = {};
  DEMO_PORTFOLIO.holdings.forEach(h => {
    currentWeights[h.ticker] = parseFloat(((h.current_value / totalValue) * 100).toFixed(2));
  });
  
  // Calculate current portfolio stats
  const currentStats = calculatePortfolioStats(currentWeights);
  
  // Max Sharpe portfolio (optimized via simulation)
  let maxSharpeWeights = null;
  let maxSharpeStats = { sharpe: -Infinity };
  
  // Min volatility portfolio
  let minVolWeights = null;
  let minVolStats = { volatility: Infinity };
  
  // Generate scatter points from random portfolios
  const scatter = [];
  for (let i = 0; i < 2000; i++) {
    const weights = generateRandomWeights(tickers);
    const stats = calculatePortfolioStats(weights);
    scatter.push({ ...stats });
    
    if (stats.sharpe > maxSharpeStats.sharpe) {
      maxSharpeStats = stats;
      maxSharpeWeights = weights;
    }
    if (stats.volatility < minVolStats.volatility) {
      minVolStats = stats;
      minVolWeights = weights;
    }
  }
  
  // Generate efficient frontier (upper envelope of scatter)
  const frontier = [];
  const volBuckets = {};
  scatter.forEach(p => {
    const bucket = Math.round(p.volatility);
    if (!volBuckets[bucket] || p.return > volBuckets[bucket].return) {
      volBuckets[bucket] = p;
    }
  });
  Object.values(volBuckets)
    .sort((a, b) => a.volatility - b.volatility)
    .forEach(p => frontier.push(p));

  return {
    tickers,
    current_portfolio: {
      volatility: parseFloat(currentStats.volatility.toFixed(2)),
      return: parseFloat(currentStats.return.toFixed(2)),
      sharpe: parseFloat(currentStats.sharpe.toFixed(3)),
      weights: currentWeights,
    },
    max_sharpe_portfolio: {
      volatility: parseFloat(maxSharpeStats.volatility.toFixed(2)),
      return: parseFloat(maxSharpeStats.return.toFixed(2)),
      sharpe: parseFloat(maxSharpeStats.sharpe.toFixed(3)),
      weights: maxSharpeWeights,
    },
    min_vol_portfolio: {
      volatility: parseFloat(minVolStats.volatility.toFixed(2)),
      return: parseFloat(minVolStats.return.toFixed(2)),
      sharpe: parseFloat(minVolStats.sharpe.toFixed(3)),
      weights: minVolWeights,
    },
    frontier,
    scatter,
  };
};

// ─── MAIN COMPONENT ──────────────────────────────────────────
export default function Analysis() {
  const { t } = useTranslation();
  const { user, loading: authLoading } = useAuth();
  const isDemoMode = !authLoading && !user;

  const [portfolios, setPortfolios]       = useState(isDemoMode ? [DEMO_PORTFOLIO] : []);
  const [selectedId, setSelectedId]       = useState(isDemoMode ? 'demo' : null);
  const [stats, setStats]                 = useState(isDemoMode ? generateDemoStats() : null);
  
  // DEBUG: Log stats when they change
  useEffect(() => {
    if (stats) {
      console.log('[ANALYSIS FRONTEND] stats.tickers:', stats.tickers);
      console.log('[ANALYSIS FRONTEND] stats.tickers count:', stats.tickers?.length);
      console.log('[ANALYSIS FRONTEND] stats.correlation_matrix length:', stats.correlation_matrix?.length);
    }
  }, [stats]);
  
  const [loading, setLoading]             = useState(false);
  const [error, setError]                 = useState('');

  const [mc, setMc]                       = useState(isDemoMode ? generateDemoMonteCarlo() : null);
  const [mcLoading, setMcLoading]         = useState(false);
  const [mcError, setMcError]             = useState('');
  const [mcSimulations, setMcSimulations] = useState(500);
  const [mcYears, setMcYears]             = useState(1);

  const [mkw, setMkw]                     = useState(isDemoMode ? generateDemoMarkowitz() : null);
  const [mkwLoading, setMkwLoading]       = useState(false);
  const [mkwError, setMkwError]           = useState('');
  const [mkwMaxWeight, setMkwMaxWeight]   = useState(100);
  const [mkwMinWeight, setMkwMinWeight]   = useState(0);

  useEffect(() => {
    if (isDemoMode) return;
    portfolioService.getAll().then(res => {
      setPortfolios(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  // Fetch all analysis data - same pattern as FluxField
  const fetchAnalysisData = async (portfolioId) => {
    if (isDemoMode) {
      setStats(generateDemoStats());
      setMc(generateDemoMonteCarlo(mcSimulations, Math.round(mcYears * 252)));
      setMkw(generateDemoMarkowitz());
      return;
    }
    
    setLoading(true);
    setMcLoading(true);
    setMkwLoading(true);
    setError(''); setMcError(''); setMkwError('');
    
    try {
      // Fetch all data in parallel
      const [statsRes, mcRes, mkwRes] = await Promise.all([
        analysisService.getStatistics(portfolioId),
        analysisService.getMonteCarlo(portfolioId, mcSimulations, Math.round(mcYears * 252)),
        analysisService.getMarkowitz(portfolioId, mkwMaxWeight, mkwMinWeight)
      ]);
      
      const statsData = statsRes.data;
      const correlationsData = statsData.correlation_matrix || [];
      const tickerCount = statsData.tickers?.length || 0;
      const expectedCorrelations = tickerCount * tickerCount;
      const hasRealData = correlationsData.some(c => !c.is_proxy);
      
      console.log('[Analysis] tickers:', tickerCount, 'correlations:', correlationsData.length, 'expected:', expectedCorrelations, 'hasRealData:', hasRealData);
      
      // Check if data is incomplete - same logic as FluxField
      if (tickerCount >= 2 && correlationsData.length < expectedCorrelations * 0.8 && !hasRealData) {
        console.log('[Analysis] Incomplete data, retrying in 2s...');
        setTimeout(() => {
          fetchAnalysisData(portfolioId);
        }, 2000);
        return; // Don't set loading false yet
      }
      
      setStats(statsData);
      setMc(mcRes.data);
      setMkw(mkwRes.data);
    } catch (err) {
      console.error('[Analysis] Error:', err);
      setError(t('analysis.error'));
      setMcError(t('analysis.mc.error'));
      setMkwError(t('analysis.mkw.error'));
    } finally {
      setLoading(false);
      setMcLoading(false);
      setMkwLoading(false);
    }
  };
  
  useEffect(() => {
    if (!selectedId) return;
    setStats(null); setMc(null); setMkw(null);
    fetchAnalysisData(selectedId);
  }, [selectedId, isDemoMode, mcSimulations, mcYears, mkwMaxWeight, mkwMinWeight]);

  const fmt      = (val, dec = 2) => val != null ? Number(val).toFixed(dec) : 'N/A';
  const fmtMoney = val => val != null ? `$${Number(val).toLocaleString('en-US', { maximumFractionDigits: 0 })}` : 'N/A';

  const sectorData  = stats?.sector_allocation?.map(s => ({ name: s.sector, value: s.percentage })) ?? [];
  const weightsData = stats?.weights
    ? Object.entries(stats.weights).map(([ticker, pct]) => ({ name: ticker, value: pct }))
    : [];

  const renderPieLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percent }) => {
    if (percent < 0.05) return null;
    const R = Math.PI / 180;
    const r = innerRadius + (outerRadius - innerRadius) * 0.5;
    return (
      <text x={cx + r * Math.cos(-midAngle * R)} y={cy + r * Math.sin(-midAngle * R)}
        fill="white" textAnchor="middle" dominantBaseline="central" fontSize={11}>
        {`${(percent * 100).toFixed(1)}%`}
      </text>
    );
  };

  const mcChartData = mc ? mc.time_axis.map((day, i) => ({
    day,
    p95: mc.paths.p95[i], p75: mc.paths.p75[i],
    p50: mc.paths.p50[i], p25: mc.paths.p25[i], p5: mc.paths.p5[i],
  })) : [];

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">

        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
          <h1 className="text-xl sm:text-2xl font-bold text-white">{t('analysis.title')}</h1>
          <select value={selectedId ?? ''} onChange={e => setSelectedId(Number(e.target.value))}
            className="bg-gray-800 border border-gray-700 rounded-lg px-4 py-2 text-white text-sm focus:outline-none focus:border-emerald-500 w-full sm:w-auto">
            {portfolios.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>

        {loading && <p className="text-gray-500">{t('analysis.loading')}</p>}
        {error   && <p className="text-red-400">{error}</p>}

        {/* ── STATISTICI ─────────────────────────────────── */}
        {!loading && !error && stats && (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-5 gap-3 sm:gap-4 mb-6">
              <MetricCard label={t('analysis.annualReturn')} value={`${fmt(stats.metrics.annual_return)}%`}
                interpretation={stats.metrics.annual_return > 0 ? t('analysis.positive') : t('analysis.negative')}
                positive={stats.metrics.annual_return > 0} />
              <MetricCard label={t('analysis.volatility')} value={`${fmt(stats.metrics.volatility)}%`}
                interpretation={stats.metrics.volatility < 20 ? t('analysis.low') : stats.metrics.volatility < 35 ? t('analysis.medium') : t('analysis.high')}
                positive={stats.metrics.volatility < 20} />
              <MetricCard label={t('analysis.sharpe')} value={fmt(stats.metrics.sharpe_ratio)}
                interpretation={stats.metrics.sharpe_ratio > 1.5 ? t('analysis.sharpeGoodDesc') : stats.metrics.sharpe_ratio > 0.8 ? t('analysis.sharpeAcceptableDesc') : t('analysis.sharpePoorDesc')}
                positive={stats.metrics.sharpe_ratio > 1} />
              <MetricCard label={t('analysis.beta')} value={fmt(stats.metrics.beta)}
                interpretation={stats.metrics.beta < 0.8 ? t('analysis.betaLow') : stats.metrics.beta < 1.2 ? t('analysis.betaNormal') : t('analysis.betaHigh')}
                positive={null} />
              <MetricCard label={t('analysis.alpha')}
                value={stats.metrics.alpha != null ? `${fmt(stats.metrics.alpha)}%` : 'N/A'}
                interpretation={stats.metrics.alpha > 0 ? t('analysis.beatsMarket') : t('analysis.belowMarket')}
                positive={stats.metrics.alpha > 0} />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3 sm:gap-4 mb-6">
              <MetricCard label={t('analysis.sortino')} value={fmt(stats.metrics.sortino_ratio)}
                interpretation={stats.metrics.sortino_ratio > 1 ? t('analysis.good') : t('analysis.acceptable')}
                positive={stats.metrics.sortino_ratio > 1} />
              <MetricCard label={t('analysis.drawdown')} value={`${fmt(stats.metrics.max_drawdown)}%`}
                interpretation={Math.abs(stats.metrics.max_drawdown) < 10 ? t('analysis.drawdownSmall') : Math.abs(stats.metrics.max_drawdown) < 20 ? t('analysis.drawdownModerate') : t('analysis.drawdownLarge')}
                positive={Math.abs(stats.metrics.max_drawdown) < 10} />
              <MetricCard label={t('analysis.var')} value={`${fmt(stats.metrics.var_95)}%`}
                interpretation={t('analysis.varInterpret')} positive={null} />
              <MetricCard label={t('analysis.calmar')} value={fmt(stats.metrics.calmar_ratio)}
                interpretation={stats.metrics.calmar_ratio > 1 ? t('analysis.good') : t('analysis.acceptable')}
                positive={stats.metrics.calmar_ratio > 1} />
            </div>

            {stats.evolution?.length > 0 && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.evolution')}</h2>
                <ResponsiveContainer width="100%" height={250}>
                  <AreaChart data={stats.evolution}>
                    <defs>
                      <linearGradient id="colorEvo" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%"  stopColor="#10b981" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                    <XAxis dataKey="date" tick={{ fill: '#6b7280', fontSize: 11 }}
                      tickFormatter={d => d.slice(5)} interval="preserveStartEnd" />
                    <YAxis tick={{ fill: '#6b7280', fontSize: 11 }}
                      tickFormatter={v => `${((v - 1) * 100).toFixed(0)}%`} domain={['auto', 'auto']} />
                    <Tooltip content={<EvoTooltip />} />
                    <Area type="monotone" dataKey="value" stroke="#10b981" strokeWidth={2} fill="url(#colorEvo)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
              {[
                { title: t('analysis.weights'), data: weightsData },
                { title: t('analysis.sectors'), data: sectorData },
              ].map(({ title, data }) => (
                <div key={title} className="bg-gray-900 rounded-2xl p-6 border border-gray-800">
                  <h2 className="text-lg font-semibold text-white mb-4">{title}</h2>
                  {data.length > 0 ? (
                    <ResponsiveContainer width="100%" height={250}>
                      <PieChart>
                        <Pie data={data} cx="50%" cy="50%" innerRadius={60} outerRadius={90}
                          dataKey="value" labelLine={false} label={renderPieLabel}>
                          {data.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                        </Pie>
                        <Tooltip formatter={v => `${v.toFixed(2)}%`} />
                        <Legend formatter={v => <span className="text-gray-300 text-xs">{v}</span>} />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : <p className="text-gray-500 text-sm">{t('analysis.noData')}</p>}
                </div>
              ))}
            </div>

            {stats.correlation_matrix?.length > 0 && (
              <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 mb-6">
                <h2 className="text-lg font-semibold text-white mb-4">{t('analysis.correlation')}</h2>
                {/* Show only tickers with real correlation data (same as FluxField) */}
                <CorrelationMatrix 
                  correlations={stats.correlation_matrix} 
                  tickers={stats.tickers_with_real_data || []} 
                  t={t} 
                />
              </div>
            )}
          </>
        )}

        {/* ── MONTE CARLO ────────────────────────────────── */}
        <div className="bg-gray-900 rounded-2xl border border-gray-800 mb-6 overflow-hidden">
          <div className="px-6 py-5 border-b border-gray-800">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-purple-400" />
                <h2 className="text-lg font-semibold text-white">{t('analysis.monteCarloTitle')}</h2>
              </div>
              <div className="flex items-center gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mc.simulations')}:</label>
                  <select value={mcSimulations} onChange={e => setMcSimulations(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-purple-500">
                    {[200, 500, 1000, 2000].map(n => <option key={n} value={n}>{n}</option>)}
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mc.horizon')}:</label>
                  <select value={mcYears} onChange={e => setMcYears(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-purple-500">
                    <option value={0.5}>{t('analysis.mc.6months')}</option>
                    <option value={1}>{t('analysis.mc.1year')}</option>
                    <option value={2}>{t('analysis.mc.2years')}</option>
                  </select>
                </div>
                <button
                  onClick={() => {
                    setMc(null); setMcError(''); setMcLoading(true);
                    if (isDemoMode) {
                      setTimeout(() => {
                        setMc(generateDemoMonteCarlo(mcSimulations, Math.round(mcYears * 252)));
                        setMcLoading(false);
                      }, 800);
                      return;
                    }
                    analysisService.getMonteCarlo(selectedId, mcSimulations, Math.round(mcYears * 252))
                      .then(res => setMc(res.data))
                      .catch(err => setMcError(err?.response?.data?.detail || t('analysis.mc.error')))
                      .finally(() => setMcLoading(false));
                  }}
                  disabled={mcLoading || !selectedId}
                  className="bg-purple-600 hover:bg-purple-700 disabled:opacity-50 text-white text-xs px-3 py-1.5 rounded-lg transition">
                  {mcLoading ? t('analysis.calculating') : `▶ ${t('analysis.mc.run')}`}
                </button>
              </div>
            </div>
            <p className="text-gray-500 text-xs mt-2">{t('analysis.mc.subtitle')}</p>
          </div>

          <div className="p-6">
            {mcLoading && (
              <div className="flex items-center gap-3 text-gray-500 text-sm py-8 justify-center">
                <div className="w-5 h-5 border-2 border-purple-500 border-t-transparent rounded-full animate-spin" />
                {t('analysis.mc.running', { count: mcSimulations })}
              </div>
            )}
            {mcError && <p className="text-red-400 text-sm">{mcError}</p>}

            {mc && !mcLoading && (
              <>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                  {[
                    { label: t('analysis.mc.initialValue'),  val: fmtMoney(mc.stats.initial_value),  cls: 'text-white' },
                    { label: t('analysis.mc.expectedValue'), val: fmtMoney(mc.stats.expected_value),
                      sub: `${mc.stats.expected_return_pct >= 0 ? '+' : ''}${mc.stats.expected_return_pct}%`,
                      subCls: mc.stats.expected_return_pct >= 0 ? 'text-green-400' : 'text-red-400' },
                    { label: t('analysis.mc.probProfit'),    val: `${mc.stats.prob_profit}%`,        cls: 'text-green-400' },
                    { label: t('analysis.mc.var95'),         val: `${mc.stats.var_95_pct}%`,         cls: 'text-red-400',
                      sub: t('analysis.mc.var95note'), subCls: 'text-gray-500' },
                  ].map(({ label, val, cls = 'text-white', sub, subCls }) => (
                    <div key={label} className="bg-gray-800 rounded-xl p-4">
                      <p className="text-gray-400 text-xs mb-1">{label}</p>
                      <p className={`font-semibold text-lg ${cls}`}>{val}</p>
                      {sub && <p className={`text-xs mt-1 ${subCls}`}>{sub}</p>}
                    </div>
                  ))}
                </div>

                <div className="mb-6">
                  <h3 className="text-sm font-medium text-gray-300 mb-3">{t('analysis.mc.distTitle')}</h3>
                  <ResponsiveContainer width="100%" height={280}>
                    <AreaChart data={mcChartData}>
                      <defs>
                        {[['mcP95','#8b5cf6',0.15],['mcP75','#3b82f6',0.2],['mcP25','#ef4444',0.15]].map(([id,c,o]) => (
                          <linearGradient key={id} id={id} x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor={c} stopOpacity={o} />
                            <stop offset="95%" stopColor={c} stopOpacity={0} />
                          </linearGradient>
                        ))}
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                      <XAxis dataKey="day" tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={d => `D${d}`} />
                      <YAxis tick={{ fill: '#6b7280', fontSize: 11 }}
                        tickFormatter={v => `$${(v / 1000).toFixed(0)}k`} domain={['auto', 'auto']} />
                      <Tooltip content={<MCTooltip dayLabel={t('analysis.mc.day')} />} />
                      <Area type="monotone" dataKey="p95" name={t('analysis.mc.p95legend')} stroke="#8b5cf6" strokeWidth={1} strokeDasharray="4 2" fill="url(#mcP95)" dot={false} />
                      <Area type="monotone" dataKey="p75" name={t('analysis.mc.p75legend')} stroke="#3b82f6" strokeWidth={1.5} fill="url(#mcP75)" dot={false} />
                      <Area type="monotone" dataKey="p50" name={t('analysis.mc.p50legend')} stroke="#10b981" strokeWidth={2.5} fill="none" dot={false} />
                      <Area type="monotone" dataKey="p25" name={t('analysis.mc.p25legend')} stroke="#f59e0b" strokeWidth={1.5} fill="url(#mcP25)" dot={false} />
                      <Area type="monotone" dataKey="p5"  name={t('analysis.mc.p5legend')}  stroke="#ef4444" strokeWidth={1} strokeDasharray="4 2" fill="none" dot={false} />
                      <ReferenceLine y={mc.stats.initial_value} stroke="#6b7280" strokeDasharray="6 3"
                        label={{ value: t('analysis.mc.initial'), fill: '#6b7280', fontSize: 10 }} />
                    </AreaChart>
                  </ResponsiveContainer>
                  <div className="flex flex-wrap gap-4 mt-2 text-xs text-gray-500 justify-center">
                    {[['#8b5cf6','p95legend'],['#3b82f6','p75legend'],['#10b981','p50legend'],['#f59e0b','p25legend'],['#ef4444','p5legend']].map(([color, key]) => (
                      <span key={key} className="flex items-center gap-1">
                        <span className="w-3 h-0.5 inline-block rounded" style={{ backgroundColor: color }} />
                        {t(`analysis.mc.${key}`)}
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-sm font-medium text-gray-300 mb-3">{t('analysis.mc.histTitle', { days: mc.days })}</h3>
                  <ResponsiveContainer width="100%" height={200}>
                    <BarChart data={mc.histogram} barCategoryGap="2%">
                      <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />
                      <XAxis dataKey="range_low" tick={{ fill: '#6b7280', fontSize: 10 }}
                        tickFormatter={v => `$${(v / 1000).toFixed(0)}k`} />
                      <YAxis tick={{ fill: '#6b7280', fontSize: 10 }} tickFormatter={v => `${v}%`} />
                      <Tooltip formatter={v => [`${v}%`, t('analysis.mc.frequency')]}
                        labelFormatter={v => `$${Number(v).toLocaleString()}`} />
                      <Bar dataKey="pct" fill="#8b5cf6" opacity={0.8} radius={[2, 2, 0, 0]} />
                      <ReferenceLine x={mc.stats.initial_value} stroke="#6b7280" strokeDasharray="4 2" />
                    </BarChart>
                  </ResponsiveContainer>
                  <div className="mt-3 grid grid-cols-3 gap-3 text-xs">
                    {[
                      { label: t('analysis.mc.scenarioPessimist'), val: fmtMoney(mc.stats.p5_value),     cls: 'text-red-400' },
                      { label: t('analysis.mc.scenarioMedian'),    val: fmtMoney(mc.stats.median_value),  cls: 'text-white' },
                      { label: t('analysis.mc.scenarioOptimist'),  val: fmtMoney(mc.stats.p95_value),    cls: 'text-green-400' },
                    ].map(({ label, val, cls }) => (
                      <div key={label} className="bg-gray-800 rounded-lg px-3 py-2 text-center">
                        <p className="text-gray-500">{label}</p>
                        <p className={`font-semibold mt-0.5 ${cls}`}>{val}</p>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>

        {/* ── MARKOWITZ ──────────────────────────────────── */}
        <div className="bg-gray-900 rounded-2xl border border-gray-800 mb-6 overflow-hidden">
          <div className="px-6 py-5 border-b border-gray-800">
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-blue-400" />
                <h2 className="text-lg font-semibold text-white">Markowitz — {t('analysis.mkw.title')}</h2>
              </div>
              <div className="flex items-center gap-3 flex-wrap">
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mkw.maxPerAsset')}:</label>
                  <select value={mkwMaxWeight} onChange={e => setMkwMaxWeight(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-blue-500">
                    <option value={100}>{t('analysis.mkw.noLimit')}</option>
                    {[50,40,30,25].map(p => <option key={p} value={p}>{t('analysis.mkw.max', { pct: p })}</option>)}
                  </select>
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-gray-400 text-xs">{t('analysis.mkw.minPerAsset')}:</label>
                  <select value={mkwMinWeight} onChange={e => setMkwMinWeight(Number(e.target.value))}
                    className="bg-gray-800 border border-gray-700 rounded px-2 py-1 text-white text-xs focus:outline-none focus:border-blue-500">
                    <option value={0}>{t('analysis.mkw.noMin')}</option>
                    {[5,10,15].map(p => <option key={p} value={p}>{t('analysis.mkw.min', { pct: p })}</option>)}
                  </select>
                </div>
                <button
                  onClick={() => {
                    setMkw(null); setMkwError(''); setMkwLoading(true);
                    if (isDemoMode) {
                      setTimeout(() => {
                        setMkw(generateDemoMarkowitz());
                        setMkwLoading(false);
                      }, 800);
                      return;
                    }
                    analysisService.getMarkowitz(selectedId, mkwMaxWeight, mkwMinWeight)
                      .then(res => setMkw(res.data))
                      .catch(err => setMkwError(err?.response?.data?.detail || t('analysis.mkw.error')))
                      .finally(() => setMkwLoading(false));
                  }}
                  disabled={mkwLoading || !selectedId}
                  className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs px-3 py-1.5 rounded-lg transition">
                  {mkwLoading ? t('analysis.calculating') : `▶ ${t('analysis.mkw.optimize')}`}
                </button>
              </div>
            </div>
            <p className="text-gray-500 text-xs mt-2">{t('analysis.mkw.subtitle')}</p>
          </div>

          <div className="p-6">
            {mkwLoading && (
              <div className="flex items-center gap-3 text-gray-500 text-sm py-8 justify-center">
                <div className="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                {t('analysis.mkw.calculating')}
              </div>
            )}
            {mkwError && <p className="text-red-400 text-sm">{mkwError}</p>}

            {mkw && !mkwLoading && (
              <>
                {/* Stat cards */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
                  <div className="bg-gray-800 rounded-xl p-4 border-l-4 border-gray-500">
                    <p className="text-gray-400 text-xs mb-2 font-medium">📍 {t('analysis.mkw.current')}</p>
                    <p className="text-white text-sm">{t('analysis.return')}: <span className="font-semibold">{mkw.current_portfolio.return?.toFixed(2)}%</span></p>
                    <p className="text-white text-sm">{t('analysis.volatilityShort')}: <span className="font-semibold">{mkw.current_portfolio.volatility?.toFixed(2)}%</span></p>
                    <p className="text-blue-400 text-sm">{t('analysis.sharpeShort')}: <span className="font-semibold">{mkw.current_portfolio.sharpe?.toFixed(3)}</span></p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4 border-l-4 border-yellow-500">
                    <p className="text-yellow-400 text-xs mb-2 font-medium">⭐ {t('analysis.mkw.maxSharpe')}</p>
                    <p className="text-white text-sm">{t('analysis.return')}: <span className="font-semibold">{mkw.max_sharpe_portfolio.return?.toFixed(2)}%</span></p>
                    <p className="text-white text-sm">{t('analysis.volatilityShort')}: <span className="font-semibold">{mkw.max_sharpe_portfolio.volatility?.toFixed(2)}%</span></p>
                    <p className="text-yellow-400 text-sm">{t('analysis.sharpeShort')}: <span className="font-semibold">{mkw.max_sharpe_portfolio.sharpe?.toFixed(3)}</span></p>
                  </div>
                  <div className="bg-gray-800 rounded-xl p-4 border-l-4 border-emerald-500">
                    <p className="text-emerald-400 text-xs mb-2 font-medium">🛡 {t('analysis.mkw.minVol')}</p>
                    <p className="text-white text-sm">{t('analysis.return')}: <span className="font-semibold">{mkw.min_vol_portfolio.return?.toFixed(2)}%</span></p>
                    <p className="text-white text-sm">{t('analysis.volatilityShort')}: <span className="font-semibold">{mkw.min_vol_portfolio.volatility?.toFixed(2)}%</span></p>
                    <p className="text-emerald-400 text-sm">{t('analysis.sharpeShort')}: <span className="font-semibold">{mkw.min_vol_portfolio.sharpe?.toFixed(3)}</span></p>
                  </div>
                </div>

                {/* SVG Chart */}
                <div className="mb-2">
                  <h3 className="text-sm font-medium text-gray-300 mb-3">{t('analysis.mkw.riskReturn')}</h3>
                  <MarkowitzChart
                    scatter={mkw.scatter}
                    frontier={mkw.frontier}
                    current={mkw.current_portfolio}
                    maxSharpe={mkw.max_sharpe_portfolio}
                    minVol={mkw.min_vol_portfolio}
                    t={t}
                  />
                </div>

                {/* Legend */}
                <div className="flex flex-wrap gap-5 mt-1 mb-6 text-xs text-gray-500 justify-center items-center">
                  {[
                    { color: '#10b981', key: 'sharpeExcellent' },
                    { color: '#3b82f6', key: 'sharpeGood' },
                    { color: '#f59e0b', key: 'sharpeAcceptable' },
                    { color: '#ef4444', key: 'sharpePoor' },
                  ].map(({ color, key }) => (
                    <span key={key} className="flex items-center gap-1.5">
                      <span className="w-2.5 h-2.5 rounded-full inline-block" style={{ backgroundColor: color }} />
                      {t(`analysis.mkw.${key}`)}
                    </span>
                  ))}
                  <span className="flex items-center gap-1.5">
                    <span className="inline-block w-7 h-0.5 rounded" style={{ backgroundColor: '#60a5fa' }} />
                    {t('analysis.mkw.frontierLabel')}
                  </span>
                </div>

                {/* Weights */}
                <div>
                  <h3 className="text-sm font-medium text-gray-300 mb-4">{t('analysis.mkw.weightsTitle')}</h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                    <WeightsTable label={`📍 ${t('analysis.mkw.current')}`}   weights={mkw.current_portfolio.weights}    color="text-gray-400"    tickers={mkw.tickers} />
                    <WeightsTable label={`⭐ ${t('analysis.mkw.maxSharpe')}`} weights={mkw.max_sharpe_portfolio.weights} color="text-yellow-400"  tickers={mkw.tickers} />
                    <WeightsTable label={`🛡 ${t('analysis.mkw.minVol')}`}    weights={mkw.min_vol_portfolio.weights}    color="text-emerald-400" tickers={mkw.tickers} />
                  </div>
                  <p className="text-gray-600 text-xs mt-4">{t('analysis.mkw.disclaimer')}</p>
                </div>
              </>
            )}
          </div>
        </div>

      </div>
    </div>
  );
}
