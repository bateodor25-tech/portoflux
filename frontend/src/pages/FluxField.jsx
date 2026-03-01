import { useState, useEffect, useRef, useMemo } from 'react';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import Navbar from '../components/Navbar.jsx';
import { DEMO_PORTFOLIO } from '../App.jsx';
import { portfolioService, analysisService } from '../services/api.js';
import { 
  Network, 
  Activity, 
  TrendingUp, 
  AlertCircle,
  Info,
  Loader2,
  Target,
  Zap
} from 'lucide-react';

// ─── CONSTELLATION VISUALIZATION ─────────────────────────────────
function ConstellationMap({ holdings, correlations, t }) {
  const canvasRef = useRef(null);
  const [hoveredNode, setHoveredNode] = useState(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const nodes = useMemo(() => {
    if (!holdings?.length) return [];
    const centerX = 400;
    const centerY = 250;
    const radius = 180;
    const angleStep = (2 * Math.PI) / holdings.length;
    
    return holdings.map((h, i) => {
      const angle = i * angleStep - Math.PI / 2;
      return {
        id: h.ticker,
        name: h.name,
        x: centerX + Math.cos(angle) * radius,
        y: centerY + Math.sin(angle) * radius,
        value: h.current_value,
        pnl: h.pnl_percent,
        sector: h.sector,
        angle
      };
    });
  }, [holdings]);

  const edges = useMemo(() => {
    if (!correlations?.length || !nodes.length) return [];
    const edgesList = [];
    
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const corr = correlations.find(
          c => (c.ticker1 === nodes[i].id && c.ticker2 === nodes[j].id) ||
               (c.ticker1 === nodes[j].id && c.ticker2 === nodes[i].id)
        );
        if (corr && Math.abs(corr.correlation) > 0.3) {
          edgesList.push({
            from: nodes[i],
            to: nodes[j],
            correlation: corr.correlation,
            strength: Math.abs(corr.correlation)
          });
        }
      }
    }
    return edgesList;
  }, [correlations, nodes]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !nodes.length) return;
    
    const ctx = canvas.getContext('2d');
    const dpr = window.devicePixelRatio || 1;
    canvas.width = 800 * dpr;
    canvas.height = 500 * dpr;
    ctx.scale(dpr, dpr);
    canvas.style.width = '800px';
    canvas.style.height = '500px';

    // Clear
    ctx.clearRect(0, 0, 800, 500);

    // Draw edges
    edges.forEach(edge => {
      const isHovered = hoveredNode && (edge.from.id === hoveredNode || edge.to.id === hoveredNode);
      ctx.beginPath();
      ctx.moveTo(edge.from.x, edge.from.y);
      ctx.lineTo(edge.to.x, edge.to.y);
      
      const alpha = isHovered ? 0.8 : 0.3;
      const width = isHovered ? 3 : 1 + edge.strength * 2;
      
      if (edge.correlation > 0.7) {
        ctx.strokeStyle = `rgba(239, 68, 68, ${alpha})`; // Red - high correlation
      } else if (edge.correlation > 0.4) {
        ctx.strokeStyle = `rgba(249, 115, 22, ${alpha})`; // Orange - medium
      } else if (edge.correlation > 0) {
        ctx.strokeStyle = `rgba(59, 130, 246, ${alpha})`; // Blue - low
      } else {
        ctx.strokeStyle = `rgba(34, 197, 94, ${alpha})`; // Green - negative
      }
      
      ctx.lineWidth = width;
      ctx.stroke();
    });

    // Draw nodes
    nodes.forEach(node => {
      const isHovered = hoveredNode === node.id;
      const radius = isHovered ? 35 : 28;
      
      // Glow effect
      if (isHovered) {
        const gradient = ctx.createRadialGradient(node.x, node.y, 0, node.x, node.y, radius + 20);
        gradient.addColorStop(0, 'rgba(16, 185, 129, 0.4)');
        gradient.addColorStop(1, 'rgba(16, 185, 129, 0)');
        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.arc(node.x, node.y, radius + 20, 0, Math.PI * 2);
        ctx.fill();
      }
      
      // Node circle
      ctx.beginPath();
      ctx.arc(node.x, node.y, radius, 0, Math.PI * 2);
      
      // Color based on P&L
      if (node.pnl >= 10) {
        ctx.fillStyle = '#059669';
      } else if (node.pnl >= 0) {
        ctx.fillStyle = '#10b981';
      } else if (node.pnl >= -5) {
        ctx.fillStyle = '#f59e0b';
      } else {
        ctx.fillStyle = '#ef4444';
      }
      
      ctx.fill();
      
      // Border
      ctx.strokeStyle = isHovered ? '#34d399' : 'rgba(255,255,255,0.3)';
      ctx.lineWidth = isHovered ? 3 : 2;
      ctx.stroke();
      
      // Ticker text
      ctx.fillStyle = '#ffffff';
      ctx.font = `bold ${isHovered ? 14 : 12}px sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(node.id, node.x, node.y);
    });

    // Draw center hub
    ctx.beginPath();
    ctx.arc(400, 250, 8, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(16, 185, 129, 0.6)';
    ctx.fill();
    ctx.strokeStyle = '#10b981';
    ctx.lineWidth = 2;
    ctx.stroke();

  }, [nodes, edges, hoveredNode]);

  const handleMouseMove = (e) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    
    const rect = canvas.getBoundingClientRect();
    const x = (e.clientX - rect.left) * (800 / rect.width);
    const y = (e.clientY - rect.top) * (500 / rect.height);
    setMousePos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
    
    // Find hovered node
    const hovered = nodes.find(node => {
      const dx = x - node.x;
      const dy = y - node.y;
      return Math.sqrt(dx * dx + dy * dy) < 35;
    });
    
    setHoveredNode(hovered ? hovered.id : null);
  };

  const hoveredNodeData = nodes.find(n => n.id === hoveredNode);

  return (
    <div className="relative">
      <canvas
        ref={canvasRef}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoveredNode(null)}
        className="w-full max-w-[800px] mx-auto cursor-crosshair"
        style={{ aspectRatio: '8/5' }}
      />
      
      {/* Tooltip */}
      {hoveredNodeData && (
        <div 
          className="absolute bg-gray-900/95 backdrop-blur-xl border border-gray-700 rounded-xl p-4 shadow-2xl pointer-events-none z-10 min-w-[200px]"
          style={{
            left: Math.min(mousePos.x + 20, 600),
            top: Math.min(mousePos.y, 400)
          }}
        >
          <h4 className="text-white font-bold text-lg">{hoveredNodeData.id}</h4>
          <p className="text-gray-400 text-sm mb-2">{hoveredNodeData.name}</p>
          <div className="space-y-1 text-sm">
            <div className="flex justify-between">
              <span className="text-gray-500">{t('fluxfield.value')}:</span>
              <span className="text-white">${hoveredNodeData.value?.toLocaleString()}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">{t('fluxfield.pnl')}:</span>
              <span className={hoveredNodeData.pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                {hoveredNodeData.pnl >= 0 ? '+' : ''}{hoveredNodeData.pnl?.toFixed(2)}%
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-gray-500">{t('fluxfield.sector')}:</span>
              <span className="text-blue-400">{hoveredNodeData.sector}</span>
            </div>
          </div>
          
          {/* Connected stocks */}
          {(() => {
            const connected = edges
              .filter(e => e.from.id === hoveredNode || e.to.id === hoveredNode)
              .sort((a, b) => b.strength - a.strength)
              .slice(0, 3);
            
            if (connected.length === 0) return null;
            
            return (
              <div className="mt-3 pt-3 border-t border-gray-700">
                <p className="text-gray-500 text-xs mb-1">{t('fluxfield.connected')}:</p>
                {connected.map((edge, i) => {
                  const other = edge.from.id === hoveredNode ? edge.to : edge.from;
                  return (
                    <div key={i} className="flex justify-between text-xs">
                      <span className="text-gray-400">{other.id}</span>
                      <span className={edge.correlation > 0.5 ? 'text-red-400' : 'text-blue-400'}>
                        {(edge.correlation * 100).toFixed(0)}%
                      </span>
                    </div>
                  );
                })}
              </div>
            );
          })()}
        </div>
      )}
      
      {/* Legend */}
      <div className="flex flex-wrap justify-center gap-4 mt-4 text-xs text-gray-500">
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-full bg-emerald-500" /> {t('fluxfield.positive')}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-full bg-amber-500" /> {t('fluxfield.neutral')}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-full bg-red-500" /> {t('fluxfield.negative')}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-8 h-0.5 bg-red-500/60" /> {t('fluxfield.highCorr')}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-8 h-0.5 bg-blue-500/30" /> {t('fluxfield.lowCorr')}
        </span>
      </div>
    </div>
  );
}

// ─── ENHANCED CORRELATION MATRIX ─────────────────────────────────
function EnhancedCorrelationMatrix({ data, tickers, t }) {
  if (!data || tickers.length < 2) return null;
  
  const getColor = (val) => {
    if (val >= 0.7) return { bg: 'bg-red-500/60', text: 'text-white', glow: 'shadow-red-500/50' };
    if (val >= 0.4) return { bg: 'bg-orange-500/40', text: 'text-white', glow: '' };
    if (val >= 0) return { bg: 'bg-blue-500/30', text: 'text-white', glow: '' };
    return { bg: 'bg-emerald-500/30', text: 'text-emerald-100', glow: '' };
  };

  const getCorrelationText = (val) => {
    if (val >= 0.7) return t('fluxfield.veryHigh');
    if (val >= 0.4) return t('fluxfield.high');
    if (val >= 0) return t('fluxfield.low');
    return t('fluxfield.negative');
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr>
            <th className="w-20 p-2" />
            {tickers.map(tk => (
              <th key={tk} className="text-gray-400 font-medium p-2 text-center min-w-[60px]">
                {tk}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tickers.map((t1, i) => (
            <tr key={t1} className="border-b border-gray-800/50">
              <td className="text-gray-400 font-medium p-2 text-right">{t1}</td>
              {tickers.map((t2, j) => {
                const cell = data.find(d => d.ticker1 === t1 && d.ticker2 === t2);
                const val = i === j ? 1 : (cell?.correlation ?? 0);
                const colors = getColor(val);
                const isDiagonal = i === j;
                
                return (
                  <td key={t2} className="p-1">
                    <div 
                      className={`
                        ${isDiagonal ? 'bg-gray-700' : colors.bg} 
                        ${colors.glow}
                        ${isDiagonal ? '' : 'hover:scale-110'}
                        rounded-lg p-2 text-center transition-all duration-200 cursor-pointer
                        group relative
                      `}
                      title={isDiagonal ? t('fluxfield.self') : `${t1} ↔ ${t2}: ${(val * 100).toFixed(0)}% ${getCorrelationText(val)}`}
                    >
                      <span className={`${isDiagonal ? 'text-gray-500' : colors.text} font-medium`}>
                        {val.toFixed(2)}
                      </span>
                      
                      {/* Hover tooltip */}
                      {!isDiagonal && (
                        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 bg-gray-800 text-xs text-white rounded opacity-0 group-hover:opacity-100 transition-opacity whitespace-nowrap z-10">
                          {getCorrelationText(val)}
                        </div>
                      )}
                    </div>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      
      {/* Legend */}
      <div className="flex flex-wrap gap-4 mt-6 text-xs text-gray-500 justify-center">
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded bg-red-500/60" /> {t('fluxfield.veryHigh')} (70-100%)
        </span>
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded bg-orange-500/40" /> {t('fluxfield.high')} (40-69%)
        </span>
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded bg-blue-500/30" /> {t('fluxfield.low')} (0-39%)
        </span>
        <span className="flex items-center gap-2">
          <span className="w-4 h-4 rounded bg-emerald-500/30" /> {t('fluxfield.negative')} (&lt;0%)
        </span>
      </div>
    </div>
  );
}

// ─── CORRELATION INSIGHTS ────────────────────────────────────────
function CorrelationInsights({ holdings, correlations, t }) {
  const insights = useMemo(() => {
    if (!correlations?.length || !holdings?.length) return [];
    
    const result = [];
    
    // Find highest correlations
    const highCorr = correlations
      .filter(c => c.correlation > 0.7 && c.ticker1 !== c.ticker2)
      .sort((a, b) => b.correlation - a.correlation)
      .slice(0, 3);
    
    if (highCorr.length > 0) {
      result.push({
        type: 'warning',
        icon: AlertCircle,
        title: t('fluxfield.highCorrelationTitle'),
        description: highCorr.map(c => 
          `${c.ticker1}-${c.ticker2} (${(c.correlation * 100).toFixed(0)}%)`
        ).join(', '),
        detail: t('fluxfield.highCorrelationDetail')
      });
    }
    
    // Find diversification opportunities (low/negative correlation)
    const lowCorr = correlations
      .filter(c => c.correlation < 0.3 && c.correlation > -0.5 && c.ticker1 !== c.ticker2)
      .sort((a, b) => a.correlation - b.correlation)
      .slice(0, 3);
    
    if (lowCorr.length > 0) {
      result.push({
        type: 'success',
        icon: Target,
        title: t('fluxfield.diversifiedTitle'),
        description: lowCorr.map(c => 
          `${c.ticker1}-${c.ticker2} (${(c.correlation * 100).toFixed(0)}%)`
        ).join(', '),
        detail: t('fluxfield.diversifiedDetail')
      });
    }
    
    // Portfolio concentration warning
    const totalValue = holdings.reduce((sum, h) => sum + h.current_value, 0);
    const maxHolding = holdings.reduce((max, h) => h.current_value > max.current_value ? h : max, holdings[0]);
    const concentration = (maxHolding.current_value / totalValue) * 100;
    
    if (concentration > 40) {
      result.push({
        type: 'info',
        icon: Info,
        title: t('fluxfield.concentrationTitle'),
        description: `${maxHolding.ticker} (${concentration.toFixed(1)}%)`,
        detail: t('fluxfield.concentrationDetail')
      });
    }
    
    return result;
  }, [correlations, holdings, t]);

  if (!insights.length) return null;

  const typeStyles = {
    warning: 'border-amber-500/30 bg-amber-500/10',
    success: 'border-emerald-500/30 bg-emerald-500/10',
    info: 'border-blue-500/30 bg-blue-500/10'
  };

  const iconStyles = {
    warning: 'text-amber-400',
    success: 'text-emerald-400',
    info: 'text-blue-400'
  };

  return (
    <div className="space-y-3">
      {insights.map((insight, i) => {
        const Icon = insight.icon;
        return (
          <div 
            key={i} 
            className={`p-4 rounded-xl border ${typeStyles[insight.type]} flex gap-3`}
          >
            <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${iconStyles[insight.type]}`} />
            <div>
              <h4 className="text-white font-medium text-sm">{insight.title}</h4>
              <p className="text-gray-300 text-sm mt-0.5">{insight.description}</p>
              <p className="text-gray-500 text-xs mt-1">{insight.detail}</p>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ─── MAIN COMPONENT ─────────────────────────────────────────────
export default function FluxField() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [portfolios, setPortfolios] = useState([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState(null);
  const [holdings, setHoldings] = useState([]);
  const [correlations, setCorrelations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const isDemoMode = !user;

  useEffect(() => {
    if (isDemoMode) {
      // Use demo portfolio
      setPortfolios([DEMO_PORTFOLIO]);
      setSelectedPortfolio(DEMO_PORTFOLIO);
      setHoldings(DEMO_PORTFOLIO.holdings);
      
      // Generate demo correlations
      const demoCorrelations = generateDemoCorrelations(DEMO_PORTFOLIO.holdings);
      setCorrelations(demoCorrelations);
      setLoading(false);
      return;
    }
    
    fetchPortfolios();
  }, [user]);

  const fetchPortfolios = async () => {
    try {
      const res = await portfolioService.getAll();
      setPortfolios(res.data);
      if (res.data.length > 0) {
        setSelectedPortfolio(res.data[0]);
        fetchHoldingsAndCorrelations(res.data[0].id);
      } else {
        setLoading(false);
      }
    } catch (err) {
      setError(t('fluxfield.errorLoad'));
      setLoading(false);
    }
  };

  const fetchHoldingsAndCorrelations = async (portfolioId) => {
    setLoading(true);
    try {
      const [holdingsRes, statsRes] = await Promise.all([
        portfolioService.getHoldings(portfolioId),
        analysisService.getStatistics(portfolioId)
      ]);
      
      setHoldings(holdingsRes.data.holdings || []);
      setCorrelations(statsRes.data.correlation_matrix || []);
    } catch (err) {
      setError(t('fluxfield.errorData'));
    } finally {
      setLoading(false);
    }
  };

  const handlePortfolioChange = (portfolioId) => {
    const portfolio = portfolios.find(p => p.id === Number(portfolioId));
    setSelectedPortfolio(portfolio);
    fetchHoldingsAndCorrelations(Number(portfolioId));
  };

  const tickers = holdings.map(h => h.ticker);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950">
        <Navbar />
        <div className="h-20" />
        <div className="flex items-center justify-center h-[60vh]">
          <div className="flex flex-col items-center gap-4">
            <Loader2 className="w-10 h-10 text-emerald-500 animate-spin" />
            <p className="text-gray-400">{t('fluxfield.loading')}</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <div className="h-20" />
      
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-8">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <div className="w-10 h-10 bg-gradient-to-br from-purple-500 to-blue-600 rounded-xl flex items-center justify-center">
                <Network className="w-5 h-5 text-white" />
              </div>
              <h1 className="text-2xl sm:text-3xl font-bold text-white">{t('fluxfield.title')}</h1>
            </div>
            <p className="text-gray-500 text-sm">{t('fluxfield.subtitle')}</p>
          </div>
          
          {!isDemoMode && portfolios.length > 0 && (
            <select 
              value={selectedPortfolio?.id || ''}
              onChange={(e) => handlePortfolioChange(e.target.value)}
              className="bg-gray-800 border border-gray-700 rounded-xl px-4 py-2.5 text-white text-sm focus:outline-none focus:border-emerald-500"
            >
              {portfolios.map(p => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          )}
        </div>

        {error && (
          <div className="mb-6 bg-red-500/10 border border-red-500/30 text-red-400 px-4 py-3 rounded-xl">
            {error}
          </div>
        )}

        {holdings.length < 2 ? (
          <div className="bg-gray-900/50 rounded-2xl p-12 border border-gray-800 text-center">
            <Activity className="w-12 h-12 text-gray-600 mx-auto mb-4" />
            <p className="text-gray-400">{t('fluxfield.minStocks')}</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            {/* Constellation Map - Takes up 2 columns */}
            <div className="xl:col-span-2 bg-gray-900/50 backdrop-blur-sm rounded-2xl p-6 border border-gray-800">
              <div className="flex items-center gap-2 mb-6">
                <Zap className="w-5 h-5 text-purple-400" />
                <h2 className="text-lg font-semibold text-white">{t('fluxfield.constellation')}</h2>
              </div>
              <ConstellationMap holdings={holdings} correlations={correlations} t={t} />
            </div>

            {/* Insights Sidebar */}
            <div className="space-y-6">
              <div className="bg-gray-900/50 backdrop-blur-sm rounded-2xl p-6 border border-gray-800">
                <div className="flex items-center gap-2 mb-4">
                  <TrendingUp className="w-5 h-5 text-emerald-400" />
                  <h2 className="text-lg font-semibold text-white">{t('fluxfield.insights')}</h2>
                </div>
                <CorrelationInsights 
                  holdings={holdings} 
                  correlations={correlations} 
                  t={t} 
                />
              </div>

              {/* Quick Stats */}
              <div className="bg-gray-900/50 backdrop-blur-sm rounded-2xl p-6 border border-gray-800">
                <h3 className="text-sm font-medium text-gray-400 mb-4">{t('fluxfield.stats')}</h3>
                <div className="space-y-3">
                  <div className="flex justify-between">
                    <span className="text-gray-500">{t('fluxfield.stocks')}</span>
                    <span className="text-white font-medium">{holdings.length}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-500">{t('fluxfield.connections')}</span>
                    <span className="text-white font-medium">
                      {correlations.filter(c => Math.abs(c.correlation) > 0.3 && c.ticker1 !== c.ticker2).length}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-500">{t('fluxfield.avgCorr')}</span>
                    <span className="text-white font-medium">
                      {(correlations.filter(c => c.ticker1 !== c.ticker2).reduce((sum, c) => sum + c.correlation, 0) / 
                        Math.max(1, correlations.filter(c => c.ticker1 !== c.ticker2).length) * 100).toFixed(1)}%
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Correlation Matrix - Full width */}
            <div className="xl:col-span-3 bg-gray-900/50 backdrop-blur-sm rounded-2xl p-6 border border-gray-800">
              <div className="flex items-center gap-2 mb-6">
                <Activity className="w-5 h-5 text-blue-400" />
                <h2 className="text-lg font-semibold text-white">{t('fluxfield.correlationMatrix')}</h2>
              </div>
              <EnhancedCorrelationMatrix data={correlations} tickers={tickers} t={t} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

// ─── HELPER: Generate demo correlations ─────────────────────────
function generateDemoCorrelations(holdings) {
  const correlations = [];
  const tickers = holdings.map(h => h.ticker);
  
  // Predefined correlations for demo stocks
  const correlationMap = {
    'MSFT-NVDA': 0.75,
    'NVDA-MSFT': 0.75,
    'JPM-V': 0.68,
    'V-JPM': 0.68,
    'KO-WMT': 0.45,
    'WMT-KO': 0.45,
    'MSFT-JPM': 0.35,
    'JPM-MSFT': 0.35,
    'NVDA-V': 0.32,
    'V-NVDA': 0.32,
  };
  
  for (let i = 0; i < tickers.length; i++) {
    for (let j = 0; j < tickers.length; j++) {
      const key = `${tickers[i]}-${tickers[j]}`;
      let correlation;
      
      if (i === j) {
        correlation = 1.0;
      } else if (correlationMap[key]) {
        correlation = correlationMap[key];
      } else {
        // Random low correlation for other pairs
        correlation = 0.15 + Math.random() * 0.25;
      }
      
      correlations.push({
        ticker1: tickers[i],
        ticker2: tickers[j],
        correlation: correlation
      });
    }
  }
  
  return correlations;
}
