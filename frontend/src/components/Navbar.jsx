import { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { stockService } from '../services/api.js';

export default function Navbar() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [result, setResult] = useState(null);
  const [searching, setSearching] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const searchRef = useRef(null);
  const userMenuRef = useRef(null);

  const navLinks = [
    { path: '/dashboard', label: 'Dashboard' },
    { path: '/transactions', label: 'Tranzactii' },
    { path: '/watchlist', label: 'Watchlist' },
    { path: '/analysis', label: 'Analiza' },
  ];

  useEffect(() => {
    const handleClick = (e) => {
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setShowDropdown(false);
      }
      if (userMenuRef.current && !userMenuRef.current.contains(e.target)) {
        setShowUserMenu(false);
      }
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setResult(null);
    setShowDropdown(true);
    try {
      const res = await stockService.search(query.trim());
      setResult(res.data);
    } catch {
      setResult({ error: 'Ticker negasit' });
    } finally {
      setSearching(false);
    }
  };

  const handleGoToStock = (ticker) => {
    setQuery('');
    setShowDropdown(false);
    setResult(null);
    navigate(`/stock/${ticker}`);
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  // Initiala pentru avatar
  const avatarLetter = (user?.full_name || user?.username || '?')[0].toUpperCase();

  return (
    <nav className="bg-gray-900 border-b border-gray-800 px-6 py-4">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-6">

        {/* Logo + Nume */}
        <Link to="/dashboard" className="flex items-center gap-2 shrink-0">
          <img
            src="/LOGO.png"
            alt="PortoFlux Logo"
            className="h-8 w-auto object-contain"
          />
          <span className="text-xl font-bold text-white">PortoFlux</span>
        </Link>

        {/* Nav links */}
        <div className="flex items-center gap-6">
          {navLinks.map((link) => (
            <Link
              key={link.path}
              to={link.path}
              className={`text-sm font-medium transition shrink-0 ${
                location.pathname === link.path
                  ? 'text-blue-400'
                  : 'text-gray-400 hover:text-white'
              }`}
            >
              {link.label}
            </Link>
          ))}
        </div>

        {/* Search */}
        <div className="relative flex-1 max-w-xs" ref={searchRef}>
          <form onSubmit={handleSearch} className="flex gap-2">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value.toUpperCase())}
              placeholder="Cauta ticker... AAPL"
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-blue-500 transition"
            />
            <button
              type="submit"
              className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-3 py-1.5 rounded-lg transition shrink-0"
            >
              {searching ? '...' : '🔍'}
            </button>
          </form>

          {showDropdown && (
            <div className="absolute top-full mt-2 w-full bg-gray-900 border border-gray-700 rounded-xl shadow-xl z-50 p-3">
              {searching && <p className="text-gray-400 text-sm">Se cauta...</p>}
              {result?.error && <p className="text-red-400 text-sm">{result.error}</p>}
              {result && !result.error && (
                <button
                  onClick={() => handleGoToStock(result.ticker)}
                  className="w-full text-left hover:bg-gray-800 rounded-lg p-2 transition"
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-white font-semibold text-sm">{result.ticker}</p>
                      <p className="text-gray-400 text-xs">{result.name}</p>
                      <p className="text-gray-500 text-xs">{result.sector}</p>
                    </div>
                    <p className="text-white font-medium text-sm">${result.current_price?.toFixed(2)}</p>
                  </div>
                </button>
              )}
            </div>
          )}
        </div>

        {/* User avatar + dropdown */}
        <div className="relative shrink-0" ref={userMenuRef}>
          <button
            onClick={() => setShowUserMenu((prev) => !prev)}
            className={`w-9 h-9 rounded-full bg-blue-600 flex items-center justify-center text-white font-bold text-sm transition ring-2 ${
              showUserMenu ? 'ring-blue-400' : 'ring-transparent hover:ring-blue-500'
            }`}
          >
            {avatarLetter}
          </button>

          {showUserMenu && (
            <div className="absolute right-0 top-full mt-2 w-52 bg-gray-900 border border-gray-700 rounded-xl shadow-xl z-50 overflow-hidden">
              {/* Info user */}
              <div className="px-4 py-3 border-b border-gray-800">
                <p className="text-white text-sm font-medium truncate">{user?.full_name || user?.username}</p>
                <p className="text-gray-500 text-xs truncate">{user?.email}</p>
              </div>

              {/* Optiuni */}
              <div className="py-1">
                <Link
                  to="/profile"
                  onClick={() => setShowUserMenu(false)}
                  className={`flex items-center gap-2 px-4 py-2.5 text-sm transition ${
                    location.pathname === '/profile'
                      ? 'text-blue-400 bg-blue-600/10'
                      : 'text-gray-300 hover:bg-gray-800 hover:text-white'
                  }`}
                >
                  <span>⚙️</span>
                  Setari cont
                </Link>
                <button
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2 px-4 py-2.5 text-sm text-red-400 hover:bg-red-500/10 transition"
                >
                  <span>🚪</span>
                  Logout
                </button>
              </div>
            </div>
          )}
        </div>

      </div>
    </nav>
  );
}