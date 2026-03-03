import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext.jsx';
import { LanguageProvider } from './context/LanguageContext.jsx';
import ParticleBackground from './components/ParticleBackground.jsx';
import { Loader2 } from 'lucide-react';

import Login from './pages/Login.jsx';
import Register from './pages/Register.jsx';
import ForgotPassword from './pages/ForgotPassword.jsx';
import ResetPassword from './pages/ResetPassword.jsx';
import AuthAction from './pages/AuthAction.jsx';
import Home from './pages/Home.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Watchlist from './pages/Watchlist.jsx';
import Stock from './pages/Stock.jsx';
import Analysis from './pages/Analysis.jsx';
import FluxField from './pages/FluxField.jsx';
import Transactions from './pages/Transactions.jsx';
import Screener from './pages/Screener.jsx';
import Profile from './pages/Profile.jsx';

// Demo portfolio data for non-logged users
export const DEMO_PORTFOLIO = {
  id: 'demo',
  name: 'Demo Portfolio',
  description: 'Sample portfolio with 6 popular stocks',
  holdings: [
    { ticker: 'MSFT', name: 'Microsoft Corp.', shares: 1, avg_buy_price: 400.00, current_price: 425.00, current_value: 425.00, pnl: 25.00, pnl_percent: 6.25, sector: 'Technology' },
    { ticker: 'NVDA', name: 'NVIDIA Corp.', shares: 1, avg_buy_price: 180.00, current_price: 195.00, current_value: 195.00, pnl: 15.00, pnl_percent: 8.33, sector: 'Technology' },
    { ticker: 'KO', name: 'Coca-Cola Co.', shares: 1, avg_buy_price: 65.00, current_price: 68.00, current_value: 68.00, pnl: 3.00, pnl_percent: 4.62, sector: 'Consumer Staples' },
    { ticker: 'JPM', name: 'JPMorgan Chase', shares: 1, avg_buy_price: 290.00, current_price: 305.00, current_value: 305.00, pnl: 15.00, pnl_percent: 5.17, sector: 'Financials' },
    { ticker: 'V', name: 'Visa Inc.', shares: 1, avg_buy_price: 300.00, current_price: 315.00, current_value: 315.00, pnl: 15.00, pnl_percent: 5.00, sector: 'Financials' },
    { ticker: 'WMT', name: 'Walmart Inc.', shares: 1, avg_buy_price: 100.00, current_price: 105.00, current_value: 105.00, pnl: 5.00, pnl_percent: 5.00, sector: 'Consumer Staples' },
  ],
  total_value: 1413.00,
  total_cost: 1335.00,
  total_pnl: 78.00,
  total_pnl_percent: 5.84,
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

const PublicRoute = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return <LoadingScreen />;
  return !user ? children : <Navigate to="/dashboard" />;
};

function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<PublicRoute><Login /></PublicRoute>} />
      <Route path="/register" element={<PublicRoute><Register /></PublicRoute>} />
      <Route path="/forgot-password" element={<PublicRoute><ForgotPassword /></PublicRoute>} />
      <Route path="/reset-password" element={<PublicRoute><ResetPassword /></PublicRoute>} />
      <Route path="/auth/action" element={<AuthAction />} />
      {/* All routes are now public - accessible without login */}
      <Route path="/screener" element={<Screener />} />
      <Route path="/stock/:ticker" element={<Stock />} />
      <Route path="/dashboard" element={<Dashboard />} />
      <Route path="/watchlist" element={<Watchlist />} />
      <Route path="/analysis" element={<Analysis />} />
      <Route path="/fluxfield" element={<FluxField />} />
      <Route path="/transactions" element={<Transactions />} />
      <Route path="/profile" element={<Profile />} />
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
