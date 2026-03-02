import { useState, useRef, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { useTranslation } from '../context/LanguageContext.jsx';
import { stockService } from '../services/api.js';
import { Search, ChevronDown, Settings, LogOut, TrendingUp, Menu, X, User } from 'lucide-react';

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
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const searchRef = useRef(null);
  const userMenuRef = useRef(null);
  const mobileMenuRef = useRef(null);

  // All nav links available for both logged in and logged out users
  const navLinks = [
    { path: '/dashboard',    label: t('nav.dashboard') },
    { path: '/transactions', label: t('nav.transactions') },
    { path: '/watchlist',    label: t('nav.watchlist') },
    { path: '/analysis',     label: t('nav.analysis') },
    { path: '/fluxfield',    label: t('nav.fluxfield') },
    { path: '/screener',     label: t('nav.screenerDemo') },
  ];

  // Scroll listener for sticky effect
  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 20);
    };
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  // Close menus when clicking outside (use click instead of mousedown to avoid race conditions)
  useEffect(() => {
    const handleClick = (e) => {
      // Mobile menu - check if click is outside and not on the menu button
      if (mobileMenuRef.current && !mobileMenuRef.current.contains(e.target)) {
        const menuButton = document.querySelector('[data-mobile-menu-button]');
        if (!menuButton || !menuButton.contains(e.target)) {
          setMobileMenuOpen(false);
        }
      }
      // Search dropdown - check both desktop and mobile search containers
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        const searchButton = document.querySelector('[data-search-button]');
        if (!searchButton || !searchButton.contains(e.target)) {
          setShowDropdown(false);
        }
      }
      if (userMenuRef.current && !userMenuRef.current.contains(e.target))
        setShowUserMenu(false);
    };
    document.addEventListener('click', handleClick);
    return () => document.removeEventListener('click', handleClick);
  }, []);

  // Close mobile menu on route change
  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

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
      setResult({ error: t('nav.notFound') });
    } finally {
      setSearching(false);
    }
  };

  const handleGoToStock = (ticker) => {
    if (!ticker) return;
    setQuery('');
    setShowDropdown(false);
    setResult(null);
    navigate(`/stock/${ticker}`);
  };
  
  // Handle Enter key in search input
  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && result?.ticker && !searching) {
      e.preventDefault();
      handleGoToStock(result.ticker);
    }
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const initials = user ? (user?.full_name || user?.username || '?')[0].toUpperCase() : '?';

  return (
    <nav 
      className={`fixed top-0 left-0 right-0 z-50 transition-all duration-300 ${
        scrolled 
          ? 'bg-gray-900/95 backdrop-blur-lg border-b border-gray-800 shadow-lg shadow-black/20' 
          : 'bg-gray-900 border-b border-gray-800'
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3">
        <div className="flex items-center justify-between gap-4">

          {/* Logo */}
          <Link to="/dashboard" 
            className="flex items-center gap-2 shrink-0 group">
            <div className="relative">
              <img src="/LOGO.png" alt="PortoFlux" className="h-7 w-auto sm:h-8 object-contain transition-transform duration-300 group-hover:scale-105" />
              <div className="absolute inset-0 bg-emerald-500/20 blur-xl rounded-full opacity-0 group-hover:opacity-100 transition-opacity duration-300" />
            </div>
            <span className="text-lg sm:text-xl font-bold bg-gradient-to-r from-white to-gray-400 bg-clip-text text-transparent hidden sm:block">
              PortoFlux
            </span>
          </Link>

          {/* Desktop Nav links */}
          <div className="hidden lg:flex items-center gap-1">
            {navLinks.map((link) => {
              const isActive = location.pathname === link.path;
              return (
                <Link
                  key={link.path}
                  to={link.path}
                  className={`relative px-3 py-2 text-sm font-medium transition-all duration-200 rounded-lg shrink-0 ${
                    isActive
                      ? 'text-emerald-400'
                      : 'text-gray-400 hover:text-white hover:bg-white/5'
                  }`}
                >
                  {link.label}
                  {isActive && (
                    <span className="absolute bottom-0 left-1/2 -translate-x-1/2 w-1 h-1 bg-emerald-400 rounded-full" />
                  )}
                </Link>
              );
            })}
          </div>

          {/* Search - Desktop */}
          <div className="hidden md:block relative flex-1 max-w-xs" ref={searchRef}>
            <form onSubmit={handleSearch} className="relative group">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value.toUpperCase())}
                onKeyDown={handleKeyDown}
                placeholder={t('nav.search')}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl pl-10 pr-12 py-2 text-white text-sm placeholder-gray-500 
                  focus:outline-none focus:border-emerald-500/50 focus:bg-gray-800 focus:ring-2 focus:ring-emerald-500/20 
                  transition-all duration-200"
              />
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <button
                type="submit"
                disabled={searching}
                className="absolute right-2 top-1/2 -translate-y-1/2 bg-emerald-600 hover:bg-emerald-500 disabled:bg-gray-700 
                  text-white text-xs px-3 py-1 rounded-lg transition-all duration-200 font-medium"
              >
                {searching ? (
                  <div className="w-3 h-3 border border-white/30 border-t-white rounded-full animate-spin" />
                ) : 'GO'}
              </button>
            </form>

            {/* Search Dropdown */}
            {showDropdown && (
              <div 
                onClick={(e) => e.stopPropagation()}
                className="absolute top-full mt-2 w-full bg-gray-900/95 backdrop-blur-xl border border-gray-700 rounded-xl shadow-2xl z-50 p-3 
                animate-in fade-in slide-in-from-top-2 duration-200">
                {searching && (
                  <div className="flex items-center gap-2 py-4 text-gray-400">
                    <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
                    <span className="text-sm">{t('nav.searching')}</span>
                  </div>
                )}
                {result?.error && (
                  <p className="text-red-400 text-sm py-2">{result.error}</p>
                )}
                {result && !result.error && result.ticker && (
                  <div
                    onClick={(e) => {
                      e.stopPropagation();
                      handleGoToStock(result.ticker);
                    }}
                    className="w-full text-left hover:bg-white/5 rounded-xl p-3 transition-all duration-200 group cursor-pointer"
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-white font-semibold text-sm group-hover:text-emerald-400 transition-colors">
                          {result.ticker}
                        </p>
                        <p className="text-gray-400 text-xs">{result.name}</p>
                        <p className="text-gray-500 text-xs">{result.sector}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-white font-medium text-sm">${result.current_price?.toFixed(2)}</p>
                        <span className="text-xs text-emerald-400">Click to view →</span>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Right Section - User & Mobile Menu */}
          <div className="flex items-center gap-2">
            {/* Mobile Search Button */}
            <button
              data-search-button
              onClick={(e) => {
                e.stopPropagation();
                setShowDropdown(p => !p);
              }}
              className="md:hidden p-2 text-gray-400 hover:text-white hover:bg-white/5 rounded-lg transition-colors"
            >
              <Search className="w-5 h-5" />
            </button>

            {/* User dropdown or Login/Register buttons */}
            {user ? (
              <div className="relative shrink-0" ref={userMenuRef}>
                <button
                  onClick={() => setShowUserMenu(p => !p)}
                  className="flex items-center gap-2 hover:bg-white/5 rounded-xl px-2 py-1.5 transition-all duration-200 group"
                >
                  <div className="w-8 h-8 rounded-full bg-gradient-to-br from-emerald-500 to-blue-600 
                    flex items-center justify-center text-white text-sm font-bold select-none
                    shadow-lg shadow-emerald-500/20 group-hover:shadow-emerald-500/40 transition-shadow">
                    {initials}
                  </div>
                  <span className="text-gray-300 text-sm hidden md:block max-w-[100px] truncate">
                    {user?.username || user?.email}
                  </span>
                  <ChevronDown className={`w-4 h-4 text-gray-500 transition-transform duration-200 hidden md:block ${showUserMenu ? 'rotate-180' : ''}`} />
                </button>

                {showUserMenu && (
                  <div className="absolute right-0 top-full mt-2 w-56 bg-gray-900/95 backdrop-blur-xl border border-gray-700 
                    rounded-xl shadow-2xl z-50 py-2 animate-in fade-in slide-in-from-top-2 duration-200">
                    <div className="px-4 py-3 border-b border-gray-800">
                      <p className="text-white text-sm font-medium truncate">{user?.full_name || user?.username}</p>
                      <p className="text-gray-500 text-xs truncate">{user?.email}</p>
                    </div>
                    <Link
                      to="/profile"
                      onClick={() => setShowUserMenu(false)}
                      className="flex items-center gap-3 px-4 py-2.5 text-gray-300 hover:text-white hover:bg-white/5 text-sm transition-colors"
                    >
                      <Settings className="w-4 h-4" />
                      {t('nav.settings')}
                    </Link>
                    <button
                      onClick={handleLogout}
                      className="w-full flex items-center gap-3 px-4 py-2.5 text-red-400 hover:text-red-300 hover:bg-red-500/10 text-sm transition-colors"
                    >
                      <LogOut className="w-4 h-4" />
                      {t('nav.logout')}
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <div className="flex items-center gap-2 shrink-0">
                <Link
                  to="/login"
                  className="text-gray-300 hover:text-white text-sm font-medium px-3 py-2 rounded-xl 
                    hover:bg-white/5 transition-all duration-200 hidden sm:block"
                >
                  {t('nav.login') || 'Login'}
                </Link>
                <Link
                  to="/register"
                  className="bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 
                    text-white text-sm font-medium px-4 py-2 rounded-xl transition-all duration-200 
                    shadow-lg shadow-emerald-500/20 hover:shadow-emerald-500/40 hover:scale-105"
                >
                  <span className="hidden sm:inline">{t('nav.register') || 'Register'}</span>
                  <span className="sm:inline">{t('nav.register')}</span>
                </Link>
              </div>
            )}

            {/* Mobile Menu Button */}
            <button
              data-mobile-menu-button
              onClick={(e) => {
                e.stopPropagation();
                setMobileMenuOpen(!mobileMenuOpen);
              }}
              className="lg:hidden p-2 text-gray-400 hover:text-white hover:bg-white/5 rounded-lg transition-colors"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>

        {/* Mobile Search Bar */}
        {showDropdown && (
          <div 
            onClick={(e) => e.stopPropagation()}
            className="md:hidden mt-3 pb-2" 
            ref={searchRef}>
            <form onSubmit={handleSearch} className="relative">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value.toUpperCase())}
                onKeyDown={handleKeyDown}
                placeholder={t('nav.search')}
                className="w-full bg-gray-800/80 border border-gray-700 rounded-xl pl-10 pr-12 py-2.5 text-white text-sm placeholder-gray-500 
                  focus:outline-none focus:border-emerald-500/50 focus:ring-2 focus:ring-emerald-500/20"
                autoFocus
              />
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <button
                type="submit"
                disabled={searching}
                className="absolute right-2 top-1/2 -translate-y-1/2 bg-emerald-600 text-white text-xs px-3 py-1.5 rounded-lg"
              >
                {searching ? <div className="w-3 h-3 border border-white/30 border-t-white rounded-full animate-spin" /> : 'GO'}
              </button>
            </form>
            {result && !result.error && result.ticker && (
              <div
                onClick={(e) => {
                  e.stopPropagation();
                  handleGoToStock(result.ticker);
                }}
                className="w-full mt-2 text-left bg-gray-800/80 rounded-xl p-3 hover:bg-white/5 transition-colors cursor-pointer"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-white font-semibold text-sm">{result.ticker}</p>
                    <p className="text-gray-400 text-xs">{result.name}</p>
                  </div>
                  <p className="text-white font-medium">${result.current_price?.toFixed(2)}</p>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Mobile Menu Drawer */}
      {mobileMenuOpen && (
        <div 
          ref={mobileMenuRef}
          className="lg:hidden absolute top-full left-0 right-0 bg-gray-900/98 backdrop-blur-xl border-b border-gray-800 shadow-2xl animate-in slide-in-from-top-5 duration-200"
        >
          <div className="px-4 py-4 space-y-1">
            {navLinks.map((link) => {
              const isActive = location.pathname === link.path;
              return (
                <Link
                  key={link.path}
                  to={link.path}
                  onClick={() => setMobileMenuOpen(false)}
                  className={`block px-4 py-3 rounded-xl text-base font-medium transition-all duration-200 ${
                    isActive
                      ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                      : 'text-gray-300 hover:text-white hover:bg-white/5'
                  }`}
                >
                  {link.label}
                </Link>
              );
            })}
            
            {/* Mobile-only Login link if not logged in */}
            {!user && (
              <Link
                to="/login"
                onClick={() => setMobileMenuOpen(false)}
                className="sm:hidden block px-4 py-3 rounded-xl text-base font-medium text-gray-300 hover:text-white hover:bg-white/5 transition-all duration-200"
              >
                {t('nav.login') || 'Login'}
              </Link>
            )}
          </div>
        </div>
      )}
    </nav>
  );
}
