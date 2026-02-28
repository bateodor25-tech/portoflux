import { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { useTranslation } from '../context/LanguageContext.jsx';
import { stockService } from '../services/api.js';

export default function Navbar() {
  const { user, logout } = useAuth();
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [result, setResult] = useState(null);
  const [searching, setSearching] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const searchRef = useRef(null);
  const userMenuRef = useRef(null);

  // Different nav links for logged in vs logged out users
  const publicNavLinks = [
    { path: '/screener', label: 'Screener' },
  ];
  
  const privateNavLinks = [
    { path: '/dashboard',    label: t('nav.dashboard') },
    { path: '/transactions', label: t('nav.transactions') },
    { path: '/watchlist',    label: t('nav.watchlist') },
    { path: '/analysis',     label: t('nav.analysis') },
    { path: '/screener',     label: 'Screener (demo)' },
  ];
  
  const navLinks = user ? privateNavLinks : publicNavLinks;

  useEffect(() => {
    const handleClick = (e) => {
      if (searchRef.current && !searchRef.current.contains(e.target))
        setShowDropdown(false);
      if (userMenuRef.current && !userMenuRef.current.contains(e.target))
        setShowUserMenu(false);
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

  const initials = user ? (user?.full_name || user?.username || '?')[0].toUpperCase() : '?';

  return (
    <nav className="bg-gray-900 border-b border-gray-800 px-6 py-4">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-6">

        {/* Logo */}
        <Link to={user ? "/dashboard" : "/screener"} className="flex items-center gap-2 shrink-0">
          <img src="/LOGO.png" alt="PortoFlux" className="h-8 w-auto object-contain" />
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
              placeholder={t('nav.search')}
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
              {searching && <p className="text-gray-400 text-sm">{t('nav.searching')}</p>}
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

        {/* User dropdown or Login/Register buttons */}
        {user ? (
          <div className="relative shrink-0" ref={userMenuRef}>
            <button
              onClick={() => setShowUserMenu(p => !p)}
              className="flex items-center gap-2 hover:bg-gray-800 rounded-lg px-2 py-1.5 transition"
            >
              <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-sm font-bold select-none">
                {initials}
              </div>
              <span className="text-gray-300 text-sm hidden md:block">
                {user?.username || user?.email}
              </span>
              <svg className="w-4 h-4 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {showUserMenu && (
              <div className="absolute right-0 top-full mt-2 w-48 bg-gray-900 border border-gray-700 rounded-xl shadow-xl z-50 py-1">
                <div className="px-3 py-2 border-b border-gray-800">
                  <p className="text-white text-sm font-medium truncate">{user?.full_name || user?.username}</p>
                  <p className="text-gray-500 text-xs truncate">{user?.email}</p>
                </div>
                <Link
                  to="/profile"
                  onClick={() => setShowUserMenu(false)}
                  className="flex items-center gap-2 px-3 py-2 text-gray-300 hover:text-white hover:bg-gray-800 text-sm transition"
                >
                  ⚙️ {t('nav.settings')}
                </Link>
                <button
                  onClick={handleLogout}
                  className="w-full flex items-center gap-2 px-3 py-2 text-red-400 hover:text-red-300 hover:bg-gray-800 text-sm transition"
                >
                  🚪 {t('nav.logout')}
                </button>
              </div>
            )}
          </div>
        ) : (
          <div className="flex items-center gap-2 shrink-0">
            <Link
              to="/login"
              className="text-gray-300 hover:text-white text-sm font-medium px-3 py-1.5 transition"
            >
              {t('nav.login') || 'Login'}
            </Link>
            <Link
              to="/register"
              className="bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium px-4 py-1.5 rounded-lg transition"
            >
              {t('nav.register') || 'Register'}
            </Link>
          </div>
        )}

      </div>
    </nav>
  );
}