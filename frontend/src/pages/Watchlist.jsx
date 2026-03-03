import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from '../context/LanguageContext.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import Navbar from '../components/Navbar.jsx';
import { watchlistService } from '../services/api.js';
import { useCurrency } from '../hooks/useCurrency.js';
import { Eye, Star } from 'lucide-react';

function AddWatchlistModal({ onClose, onAdded }) {
  const { t } = useTranslation();
  const [ticker, setTicker] = useState('');
  const [targetPrice, setTargetPrice] = useState('');
  const [alertType, setAlertType] = useState('below');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      await watchlistService.add({
        ticker: ticker.toUpperCase(),
        target_price: targetPrice ? parseFloat(targetPrice) : null,
        alert_type: alertType,
        notes: notes || null,
      });
      onAdded();
      onClose();
    } catch (err) {
      setError(err.response?.data?.detail || t('watchlist.errorAdd'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 px-4">
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 w-full max-w-md">
        <h3 className="text-lg font-semibold text-white mb-4">{t('watchlist.addTitle')}</h3>
        {error && <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">{error}</div>}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('watchlist.tickerLabel')}</label>
            <input type="text" value={ticker} onChange={(e) => setTicker(e.target.value.toUpperCase())}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: NVDA" required />
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('watchlist.targetLabel')}</label>
            <input type="number" value={targetPrice} onChange={(e) => setTargetPrice(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: 500.00" min="0" step="0.01" />
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('watchlist.alertLabel')}</label>
            <select value={alertType} onChange={(e) => setAlertType(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition">
              <option value="below">{t('watchlist.alertBelow')}</option>
              <option value="above">{t('watchlist.alertAbove')}</option>
            </select>
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">{t('watchlist.notesLabel')}</label>
            <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: Astept corectie" />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-lg transition text-sm">{t('watchlist.cancel')}</button>
            <button type="submit" disabled={loading} className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-800 text-white py-2.5 rounded-lg transition text-sm font-medium">
              {loading ? t('watchlist.adding') : t('watchlist.add')}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function Watchlist() {
  const { t } = useTranslation();
  const { format } = useCurrency();
  const { user, loading: authLoading } = useAuth();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const isDemoMode = !authLoading && !user;

  const fetchWatchlist = async () => {
    // Skip API call in demo mode
    if (isDemoMode) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await watchlistService.getAll();
      setItems(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchWatchlist(); }, []);

  // Demo mode UI
  if (isDemoMode) {
    return (
      <div className="min-h-screen bg-gray-950">
        <Navbar />
        <div className="h-20" />
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
          <div className="flex items-center justify-between mb-6">
            <h1 className="text-2xl font-bold text-white">{t('watchlist.title')}</h1>
          </div>
          <div className="bg-gray-900/50 backdrop-blur-sm rounded-3xl p-16 border border-gray-800 border-dashed text-center">
            <Eye className="w-16 h-16 text-gray-600 mx-auto mb-6" />
            <p className="text-gray-400 text-lg mb-4">Watchlist is available after login</p>
            <p className="text-gray-500 text-sm mb-6">Create an account to track your favorite stocks and set price alerts</p>
            <Link to="/register"
              className="bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                text-white px-8 py-4 rounded-xl transition-all duration-200 font-medium
                shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 hover:scale-105 inline-block">
              {t('auth.signUpFree')}
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const handleRemove = async (id) => {
    if (!confirm(t('watchlist.confirmDelete'))) return;
    try {
      await watchlistService.remove(id);
      fetchWatchlist();
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      {/* Spacer for fixed navbar */}
      <div className="h-20" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">{t('watchlist.title')}</h1>
          <button onClick={() => setShowAddModal(true)} className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-2 rounded-lg transition font-medium">
            {t('watchlist.addTicker')}
          </button>
        </div>

        {loading ? (
          <p className="text-gray-500">{t('watchlist.loading')}</p>
        ) : items.length === 0 ? (
          <div className="bg-gray-900 rounded-2xl p-12 border border-gray-800 text-center">
            <p className="text-gray-400 text-lg mb-4">{t('watchlist.empty')}</p>
            <button onClick={() => setShowAddModal(true)} className="bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-lg transition font-medium">
              {t('watchlist.addFirst')}
            </button>
          </div>
        ) : (
          <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800">
                  <th className="text-left px-6 py-4 font-medium">{t('watchlist.ticker')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('watchlist.currentPrice')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('watchlist.dayChange')}</th>
                  <th className="text-right px-6 py-4 font-medium">{t('watchlist.targetPrice')}</th>
                  <th className="text-center px-6 py-4 font-medium">{t('watchlist.alertType')}</th>
                  <th className="text-center px-6 py-4 font-medium">{t('watchlist.status')}</th>
                  <th className="text-left px-6 py-4 font-medium">{t('watchlist.notes')}</th>
                  <th className="px-6 py-4"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-b border-gray-800/50 hover:bg-gray-800/30 transition">
                    <td className="px-6 py-4 font-semibold text-white">{item.ticker}</td>
                    <td className="px-6 py-4 text-right text-gray-300">{item.current_price != null ? format(item.current_price) : 'N/A'}</td>
                    <td className={`px-6 py-4 text-right ${item.change_percent >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {item.change_percent != null ? `${item.change_percent >= 0 ? '+' : ''}${item.change_percent.toFixed(2)}%` : 'N/A'}
                    </td>
                    <td className="px-6 py-4 text-right text-gray-300">
                      {item.target_price ? format(item.target_price) : '-'}
                    </td>
                    <td className="px-6 py-4 text-center">
                      {item.target_price ? (
                        <span className="bg-gray-800 text-gray-400 text-xs px-2 py-1 rounded-full">
                          {item.alert_type === 'above' ? t('watchlist.above') : t('watchlist.below')}
                        </span>
                      ) : <span className="text-gray-700">-</span>}
                    </td>
                    <td className="px-6 py-4 text-center">
                      {item.target_price ? (
                        item.target_hit ? (
                          <span className="bg-green-500/20 text-green-400 text-xs px-2 py-1 rounded-full">{t('watchlist.hit')}</span>
                        ) : (
                          <span className="bg-gray-800 text-gray-500 text-xs px-2 py-1 rounded-full">{t('watchlist.waiting')}</span>
                        )
                      ) : <span className="text-gray-700">-</span>}
                    </td>
                    <td className="px-6 py-4 text-gray-500 text-xs">{item.notes ?? '-'}</td>
                    <td className="px-6 py-4 text-right">
                      <button onClick={() => handleRemove(item.id)} className="text-gray-600 hover:text-red-400 transition text-xs">
                        {t('watchlist.delete')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showAddModal && (
        <AddWatchlistModal onClose={() => setShowAddModal(false)} onAdded={fetchWatchlist} />
      )}
    </div>
  );
}
