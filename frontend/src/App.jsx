import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext.jsx';
import { LanguageProvider } from './context/LanguageContext.jsx';
import ParticleBackground from './components/ParticleBackground.jsx';
import { Loader2 } from 'lucide-react';

import Login from './pages/Login.jsx';
import Register from './pages/Register.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Watchlist from './pages/Watchlist.jsx';
import Stock from './pages/Stock.jsx';
import Analysis from './pages/Analysis.jsx';
import Transactions from './pages/Transactions.jsx';
import Screener from './pages/Screener.jsx';
import Profile from './pages/Profile.jsx';

// Demo portfolio data for non-logged users
export const DEMO_PORTFOLIO = {
  id: 'demo',
  name: 'Demo Portfolio',
  description: 'Sample portfolio with 5 popular stocks',
  holdings: [
    { ticker: 'AAPL', name: 'Apple Inc.', shares: 10, avg_buy_price: 150.00, current_price: 175.00, current_value: 1750.00, pnl: 250.00, pnl_percent: 16.67, sector: 'Technology' },
    { ticker: 'MSFT', name: 'Microsoft Corp.', shares: 5, avg_buy_price: 300.00, current_price: 330.00, current_value: 1650.00, pnl: 150.00, pnl_percent: 10.00, sector: 'Technology' },
    { ticker: 'NVDA', name: 'NVIDIA Corp.', shares: 8, avg_buy_price: 200.00, current_price: 460.00, current_value: 3680.00, pnl: 2080.00, pnl_percent: 130.00, sector: 'Technology' },
    { ticker: 'JNJ', name: 'Johnson & Johnson', shares: 12, avg_buy_price: 160.00, current_price: 155.00, current_value: 1860.00, pnl: -60.00, pnl_percent: -3.13, sector: 'Healthcare' },
    { ticker: 'JPM', name: 'JPMorgan Chase', shares: 15, avg_buy_price: 140.00, current_price: 145.00, current_value: 2175.00, pnl: 75.00, pnl_percent: 3.57, sector: 'Financials' },
  ],
  total_value: 11115.00,
  total_cost: 8950.00,
  total_pnl: 2495.00,
  total_pnl_percent: 27.88,
};

// Animated loading component
const LoadingScreen = () => (
  <div className="flex flex-col items-center justify-center h-screen bg-gray-950">
    <div className="relative">
      <Loader2 className="w-12 h-12 text-emerald-500 animate-spin" />
      <div className="absolute inset-0 bg-emerald-500/20 blur-xl rounded-full" />
    </div>
    <p className="text-gray-500 mt-4 text-sm animate-pulse">Se incarca...</p>
  </div>
);

const ProtectedRoute = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  // Allow access to all routes, even without login
  return children;
};

const PublicRoute = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  return !user ? children : <Navigate to="/dashboard" />;
};

function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/screener" />} />
      <Route path="/login" element={<PublicRoute><Login /></PublicRoute>} />
      <Route path="/register" element={<PublicRoute><Register /></PublicRoute>} />
      {/* All routes are now public - accessible without login */}
      <Route path="/screener" element={<Screener />} />
      <Route path="/stock/:ticker" element={<Stock />} />
      <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
      <Route path="/watchlist" element={<ProtectedRoute><Watchlist /></ProtectedRoute>} />
      <Route path="/analysis" element={<ProtectedRoute><Analysis /></ProtectedRoute>} />
      <Route path="/transactions" element={<ProtectedRoute><Transactions /></ProtectedRoute>} />
      <Route path="/profile" element={<ProtectedRoute><Profile /></ProtectedRoute>} />
    </Routes>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <LanguageProvider>
          <div className="min-h-screen bg-gray-950 text-white relative overflow-x-hidden">
            {/* Particle Background */}
            <ParticleBackground 
              particleCount={40}
              color="rgba(0, 208, 132, 0.3)"
              lineColor="rgba(0, 208, 132, 0.05)"
              connectionDistance={120}
            />
            
            {/* Main Content */}
            <div className="relative z-10">
              <AppRoutes />
            </div>
            
            {/* Aurora Background Effect */}
            <div className="fixed inset-0 pointer-events-none z-0">
              <div className="absolute top-0 left-1/4 w-96 h-96 bg-emerald-500/5 rounded-full blur-3xl" />
              <div className="absolute bottom-0 right-1/4 w-96 h-96 bg-blue-500/5 rounded-full blur-3xl" />
            </div>
          </div>
        </LanguageProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
