import { useState, useEffect } from 'react';
import Navbar from '../components/Navbar.jsx';
import { watchlistService } from '../services/api.js';

function AddWatchlistModal({ onClose, onAdded }) {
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
      setError(err.response?.data?.detail || 'Eroare la adaugare');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 px-4">
      <div className="bg-gray-900 rounded-2xl p-6 border border-gray-800 w-full max-w-md">
        <h3 className="text-lg font-semibold text-white mb-4">Adauga la Watchlist</h3>
        {error && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-400 px-3 py-2 rounded-lg mb-4 text-sm">
            {error}
          </div>
        )}
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm text-gray-400 mb-1">Ticker</label>
            <input
              type="text"
              value={ticker}
              onChange={(e) => setTicker(e.target.value.toUpperCase())}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: NVDA"
              required
            />
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Pret tinta ($) - optional</label>
            <input
              type="number"
              value={targetPrice}
              onChange={(e) => setTargetPrice(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: 500.00"
              min="0"
              step="0.01"
            />
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Tip alerta</label>
            <select
              value={alertType}
              onChange={(e) => setAlertType(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white focus:outline-none focus:border-blue-500 transition"
            >
              <option value="below">Alertă când scade sub pret tinta (cumpăr mai ieftin)</option>
              <option value="above">Alertă când crește peste pret tinta (vând / breakout)</option>
            </select>
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Note - optional</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
              placeholder="ex: Astept corectie"
            />
          </div>
          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="flex-1 bg-gray-800 hover:bg-gray-700 text-gray-300 py-2.5 rounded-lg transition text-sm">
              Anuleaza
            </button>
            <button type="submit" disabled={loading} className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-800 text-white py-2.5 rounded-lg transition text-sm font-medium">
              {loading ? 'Se adauga...' : 'Adauga'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default function Watchlist() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);

  const fetchWatchlist = async () => {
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

  const handleRemove = async (id) => {
    if (!confirm('Stergi din watchlist?')) return;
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
      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="flex items-center justify-between mb-6">
          <h1 className="text-2xl font-bold text-white">Watchlist</h1>
          <button onClick={() => setShowAddModal(true)} className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-2 rounded-lg transition font-medium">
            + Adauga ticker
          </button>
        </div>

        {loading ? (
          <p className="text-gray-500">Se incarca...</p>
        ) : items.length === 0 ? (
          <div className="bg-gray-900 rounded-2xl p-12 border border-gray-800 text-center">
            <p className="text-gray-400 text-lg mb-4">Watchlist-ul tau e gol.</p>
            <button onClick={() => setShowAddModal(true)} className="bg-blue-600 hover:bg-blue-700 text-white px-6 py-3 rounded-lg transition font-medium">
              Adauga primul ticker
            </button>
          </div>
        ) : (
          <div className="bg-gray-900 rounded-2xl border border-gray-800 overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-gray-500 border-b border-gray-800">
                  <th className="text-left px-6 py-4 font-medium">Ticker</th>
                  <th className="text-right px-6 py-4 font-medium">Pret curent</th>
                  <th className="text-right px-6 py-4 font-medium">Variatie zi</th>
                  <th className="text-right px-6 py-4 font-medium">Pret tinta</th>
                  <th className="text-center px-6 py-4 font-medium">Tip alerta</th>
                  <th className="text-center px-6 py-4 font-medium">Status</th>
                  <th className="text-left px-6 py-4 font-medium">Note</th>
                  <th className="px-6 py-4"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-b border-gray-800/50 hover:bg-gray-800/30 transition">
                    <td className="px-6 py-4 font-semibold text-white">{item.ticker}</td>
                    <td className="px-6 py-4 text-right text-gray-300">
                      ${item.current_price?.toFixed(2) ?? 'N/A'}
                    </td>
                    <td className={`px-6 py-4 text-right ${item.change_percent >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {item.change_percent != null ? `${item.change_percent >= 0 ? '+' : ''}${item.change_percent.toFixed(2)}%` : 'N/A'}
                    </td>
                    <td className="px-6 py-4 text-right text-gray-300">
                      {item.target_price ? `$${item.target_price.toFixed(2)}` : '-'}
                    </td>
                    <td className="px-6 py-4 text-center">
                      {item.target_price ? (
                        <span className="bg-gray-800 text-gray-400 text-xs px-2 py-1 rounded-full">
                          {item.alert_type === 'above' ? '↑ Creste peste' : '↓ Scade sub'}
                        </span>
                      ) : <span className="text-gray-700">-</span>}
                    </td>
                    <td className="px-6 py-4 text-center">
                      {item.target_price ? (
                        item.target_hit ? (
                          <span className="bg-green-500/20 text-green-400 text-xs px-2 py-1 rounded-full">✓ Atins</span>
                        ) : (
                          <span className="bg-gray-800 text-gray-500 text-xs px-2 py-1 rounded-full">In asteptare</span>
                        )
                      ) : <span className="text-gray-700">-</span>}
                    </td>
                    <td className="px-6 py-4 text-gray-500 text-xs">{item.notes ?? '-'}</td>
                    <td className="px-6 py-4 text-right">
                      <button onClick={() => handleRemove(item.id)} className="text-gray-600 hover:text-red-400 transition text-xs">
                        Sterge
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