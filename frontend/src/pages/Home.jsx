import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { 
  TrendingUp, 
  Shield, 
  Zap, 
  BarChart3, 
  PieChart, 
  Globe,
  ArrowRight,
  ChevronDown,
  Target,
  Award,
  Users,
  Sparkles
} from 'lucide-react';

// Animated counter hook
function useCountUp(end, duration = 2000) {
  const [count, setCount] = useState(0);
  const countRef = useRef(0);
  const [isVisible, setIsVisible] = useState(false);
  const elementRef = useRef(null);

  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting && !isVisible) {
          setIsVisible(true);
        }
      },
      { threshold: 0.3 }
    );

    if (elementRef.current) {
      observer.observe(elementRef.current);
    }

    return () => observer.disconnect();
  }, [isVisible]);

  useEffect(() => {
    if (!isVisible) return;

    const startTime = Date.now();
    const animate = () => {
      const elapsed = Date.now() - startTime;
      const progress = Math.min(elapsed / duration, 1);
      const easeOut = 1 - Math.pow(1 - progress, 3);
      
      countRef.current = Math.floor(easeOut * end);
      setCount(countRef.current);

      if (progress < 1) {
        requestAnimationFrame(animate);
      }
    };

    requestAnimationFrame(animate);
  }, [isVisible, end, duration]);

  return { count, elementRef };
}

import { useState } from 'react';

// Feature Card Component
function FeatureCard({ icon: Icon, title, description, color = "emerald" }) {
  const colors = {
    emerald: "from-emerald-500/20 to-emerald-600/5 border-emerald-500/30",
    blue: "from-blue-500/20 to-blue-600/5 border-blue-500/30",
    purple: "from-purple-500/20 to-purple-600/5 border-purple-500/30",
    amber: "from-amber-500/20 to-amber-600/5 border-amber-500/30",
    rose: "from-rose-500/20 to-rose-600/5 border-rose-500/30",
  };

  return (
    <div className={`group relative p-6 rounded-2xl bg-gradient-to-br ${colors[color]} 
      border backdrop-blur-sm hover:scale-[1.02] transition-all duration-300`}>
      <div className={`w-12 h-12 rounded-xl bg-${color}-500/20 flex items-center justify-center mb-4
        group-hover:scale-110 transition-transform duration-300`}>
        <Icon className={`w-6 h-6 text-${color}-400`} />
      </div>
      <h3 className="text-lg font-semibold text-white mb-2">{title}</h3>
      <p className="text-gray-400 text-sm leading-relaxed">{description}</p>
    </div>
  );
}

// Stat Card Component
function StatCard({ value, label, suffix = "" }) {
  const { count, elementRef } = useCountUp(value);

  return (
    <div ref={elementRef} className="text-center">
      <div className="text-4xl md:text-5xl font-bold text-white mb-2">
        {count.toLocaleString()}{suffix}
      </div>
      <div className="text-gray-400 text-sm">{label}</div>
    </div>
  );
}

export default function Home() {
  const scrollToFeatures = () => {
    document.getElementById('features')?.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-gray-950">
      {/* Navigation Bar */}
      <nav className="fixed top-0 left-0 right-0 z-50 bg-gray-900/80 backdrop-blur-lg border-b border-gray-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4">
          <div className="flex items-center justify-between">
            <Link to="/" className="flex items-center gap-2 group">
              <div className="relative">
                <img src="/LOGO.png" alt="PortoFlux" className="h-8 w-auto object-contain transition-transform duration-300 group-hover:scale-105" />
              </div>
              <span className="text-xl font-bold bg-gradient-to-r from-emerald-400 to-cyan-400 bg-clip-text text-transparent">
                PortoFlux
              </span>
            </Link>
            <div className="flex items-center gap-4">
              <Link to="/login" className="text-gray-300 hover:text-white text-sm font-medium transition-colors">
                Login
              </Link>
              <Link to="/register" className="bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-medium px-4 py-2 rounded-xl transition-all duration-200 hover:shadow-lg hover:shadow-emerald-500/25">
                Get Started
              </Link>
            </div>
          </div>
        </div>
      </nav>

      {/* Hero Section */}
      <section className="relative min-h-screen flex items-center justify-center pt-20 overflow-hidden">
        {/* Background Effects */}
        <div className="absolute inset-0 overflow-hidden">
          <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-emerald-500/10 rounded-full blur-3xl animate-pulse" />
          <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-blue-500/10 rounded-full blur-3xl animate-pulse delay-1000" />
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[800px] bg-purple-500/5 rounded-full blur-3xl" />
        </div>

        <div className="relative z-10 max-w-7xl mx-auto px-4 sm:px-6 text-center">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-emerald-500/10 border border-emerald-500/20 mb-8">
            <Sparkles className="w-4 h-4 text-emerald-400" />
            <span className="text-emerald-400 text-sm font-medium">Next-Gen Portfolio Analytics</span>
          </div>

          {/* Main Title */}
          <h1 className="text-5xl md:text-7xl font-bold text-white mb-6 leading-tight">
            <span className="bg-gradient-to-r from-white via-emerald-200 to-emerald-400 bg-clip-text text-transparent">
              Master Your
            </span>
            <br />
            <span className="bg-gradient-to-r from-emerald-400 to-cyan-400 bg-clip-text text-transparent">
              Investment Universe
            </span>
          </h1>

          {/* Subtitle */}
          <p className="text-xl text-gray-400 max-w-2xl mx-auto mb-10 leading-relaxed">
            PortoFlux empowers investors with intelligent analytics, real-time insights, 
            and the Flux Score™ - our proprietary metric that reveals the true momentum 
            of your portfolio.
          </p>

          {/* CTA Buttons */}
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 mb-16">
            <Link to="/register" className="group flex items-center gap-2 bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 text-white font-semibold px-8 py-4 rounded-xl transition-all duration-300 hover:shadow-xl hover:shadow-emerald-500/25 hover:scale-105">
              Start Your Journey
              <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
            </Link>
            <Link to="/dashboard" className="flex items-center gap-2 bg-gray-800/50 hover:bg-gray-800 border border-gray-700 hover:border-gray-600 text-white font-medium px-8 py-4 rounded-xl transition-all duration-300">
              Try Demo
            </Link>
          </div>

          {/* Stats Bar */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8 py-8 border-t border-gray-800/50">
            <StatCard value={500} suffix="+" label="Stocks Tracked" />
            <StatCard value={50} suffix="+" label="Market Metrics" />
            <StatCard value={99} suffix="%" label="Data Accuracy" />
            <StatCard value={24} suffix="/7" label="Live Updates" />
          </div>

          {/* Scroll Indicator */}
          <button onClick={scrollToFeatures} className="absolute bottom-8 left-1/2 -translate-x-1/2 text-gray-500 hover:text-emerald-400 transition-colors animate-bounce">
            <ChevronDown className="w-8 h-8" />
          </button>
        </div>
      </section>

      {/* Mission Section */}
      <section className="py-24 relative">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="grid md:grid-cols-2 gap-12 items-center">
            <div>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-500/10 border border-blue-500/20 mb-6">
                <Target className="w-4 h-4 text-blue-400" />
                <span className="text-blue-400 text-sm font-medium">Our Mission</span>
              </div>
              <h2 className="text-3xl md:text-4xl font-bold text-white mb-6">
                Democratizing Financial Intelligence
              </h2>
              <p className="text-gray-400 leading-relaxed mb-6">
                We believe every investor deserves access to professional-grade analytics. 
                PortoFlux bridges the gap between complex financial data and actionable insights, 
                making institutional-level analysis available to everyone.
              </p>
              <p className="text-gray-400 leading-relaxed">
                Our mission is to empower you with the tools, data, and insights needed to make 
                informed investment decisions - whether you're managing a personal portfolio or 
                analyzing the entire S&P 500.
              </p>
            </div>
            <div className="relative">
              <div className="absolute inset-0 bg-gradient-to-r from-emerald-500/20 to-blue-500/20 rounded-3xl blur-2xl" />
              <div className="relative bg-gray-900/50 border border-gray-800 rounded-3xl p-8">
                <div className="space-y-6">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 rounded-xl bg-emerald-500/20 flex items-center justify-center">
                      <Shield className="w-6 h-6 text-emerald-400" />
                    </div>
                    <div>
                      <h4 className="text-white font-semibold">Transparency First</h4>
                      <p className="text-gray-500 text-sm">Clear, honest data visualization</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 rounded-xl bg-blue-500/20 flex items-center justify-center">
                      <Zap className="w-6 h-6 text-blue-400" />
                    </div>
                    <div>
                      <h4 className="text-white font-semibold">Innovation Driven</h4>
                      <p className="text-gray-500 text-sm">Cutting-edge Flux Score™ technology</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 rounded-xl bg-purple-500/20 flex items-center justify-center">
                      <Users className="w-6 h-6 text-purple-400" />
                    </div>
                    <div>
                      <h4 className="text-white font-semibold">Community Focused</h4>
                      <p className="text-gray-500 text-sm">Built for investors, by investors</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section id="features" className="py-24 relative">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-16">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-purple-500/10 border border-purple-500/20 mb-6">
              <Award className="w-4 h-4 text-purple-400" />
              <span className="text-purple-400 text-sm font-medium">Powerful Features</span>
            </div>
            <h2 className="text-3xl md:text-4xl font-bold text-white mb-4">
              Everything You Need to Succeed
            </h2>
            <p className="text-gray-400 max-w-2xl mx-auto">
              From portfolio tracking to advanced analytics, PortoFlux provides a complete 
              toolkit for modern investors.
            </p>
          </div>

          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
            <FeatureCard
              icon={PieChart}
              title="Portfolio Pulse"
              description="Visualize your holdings in 3D space with our revolutionary Flux Field. See Beta, Returns, and Flux Score at a glance."
              color="emerald"
            />
            <FeatureCard
              icon={BarChart3}
              title="Flux Score™"
              description="Our proprietary algorithm analyzes Value and Growth metrics to give each stock a comprehensive 0-100 score."
              color="blue"
            />
            <FeatureCard
              icon={TrendingUp}
              title="S&P 500 Screener"
              description="Screen the entire S&P 500 universe with Graham valuations, momentum indicators, and sector analysis."
              color="purple"
            />
            <FeatureCard
              icon={Globe}
              title="Real-Time Data"
              description="Connect to multiple financial data sources for the most accurate and up-to-date market information."
              color="amber"
            />
            <FeatureCard
              icon={Shield}
              title="Risk Analysis"
              description="Understand your portfolio's correlation matrix and concentration risk with advanced analytics."
              color="rose"
            />
            <FeatureCard
              icon={Zap}
              title="Smart Watchlist"
              description="Track your favorite stocks, set alerts, and monitor market movements in real-time."
              color="emerald"
            />
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section className="py-24 relative">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-16">
            <h2 className="text-3xl md:text-4xl font-bold text-white mb-4">
              How PortoFlux Works
            </h2>
            <p className="text-gray-400 max-w-2xl mx-auto">
              Getting started is simple. In just a few steps, you'll have professional-grade 
              analytics at your fingertips.
            </p>
          </div>

          <div className="grid md:grid-cols-4 gap-8">
            {[
              { step: "01", title: "Create Account", desc: "Sign up in seconds and set up your profile" },
              { step: "02", title: "Add Holdings", desc: "Import your portfolio or add stocks manually" },
              { step: "03", title: "Analyze", desc: "Explore insights with our powerful tools" },
              { step: "04", title: "Optimize", desc: "Make data-driven investment decisions" },
            ].map((item, i) => (
              <div key={i} className="relative text-center group">
                <div className="w-20 h-20 mx-auto mb-6 rounded-2xl bg-gradient-to-br from-emerald-500/20 to-emerald-600/5 border border-emerald-500/30 flex items-center justify-center group-hover:scale-110 transition-transform duration-300">
                  <span className="text-3xl font-bold text-emerald-400">{item.step}</span>
                </div>
                <h3 className="text-lg font-semibold text-white mb-2">{item.title}</h3>
                <p className="text-gray-400 text-sm">{item.desc}</p>
                {i < 3 && (
                  <div className="hidden md:block absolute top-10 left-[60%] w-full h-0.5 bg-gradient-to-r from-emerald-500/50 to-transparent" />
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Beta Transparency Notice */}
      <section className="py-16 relative">
        <div className="max-w-4xl mx-auto px-4 sm:px-6">
          <div className="bg-amber-500/5 border border-amber-500/20 rounded-2xl p-6 md:p-8">
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-xl bg-amber-500/20 flex items-center justify-center shrink-0">
                <Sparkles className="w-5 h-5 text-amber-400" />
              </div>
              <div>
                <h3 className="text-lg font-semibold text-amber-400 mb-2">
                  Early Access Beta
                </h3>
                <p className="text-gray-400 text-sm leading-relaxed mb-3">
                  PortoFlux is currently in beta, which means we're constantly improving and 
                  refining the platform. You might occasionally encounter small bugs or hiccups - 
                  we appreciate your patience as we work to make everything perfect.
                </p>
                <p className="text-gray-400 text-sm leading-relaxed">
                  Due to third-party data provider limitations, some stock metrics may occasionally 
                  be temporarily unavailable. We work with multiple data sources to ensure the 
                  most complete coverage possible, and any missing data is automatically backfilled 
                  when available.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* CTA Section */}
      <section className="py-24 relative">
        <div className="max-w-5xl mx-auto px-4 sm:px-6">
          <div className="relative bg-gradient-to-br from-emerald-600/20 via-gray-900 to-blue-600/20 border border-emerald-500/30 rounded-3xl p-12 text-center overflow-hidden">
            <div className="absolute inset-0 bg-gradient-to-r from-emerald-500/10 via-transparent to-blue-500/10" />
            <div className="relative z-10">
              <h2 className="text-3xl md:text-4xl font-bold text-white mb-4">
                Ready to Transform Your Investing?
              </h2>
              <p className="text-gray-300 max-w-xl mx-auto mb-8">
                Join thousands of investors who use PortoFlux to make smarter, data-driven 
                investment decisions. Start your journey today.
              </p>
              <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
                <Link to="/register" className="group flex items-center gap-2 bg-white text-gray-900 font-semibold px-8 py-4 rounded-xl transition-all duration-300 hover:shadow-xl hover:scale-105">
                  Create Free Account
                  <ArrowRight className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
                </Link>
                <Link to="/dashboard" className="flex items-center gap-2 text-white font-medium px-8 py-4 rounded-xl border border-white/20 hover:bg-white/10 transition-all duration-300">
                  Explore Demo
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-gray-800 py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="grid md:grid-cols-4 gap-8 mb-8">
            <div className="col-span-2">
              <Link to="/" className="flex items-center gap-2 mb-4">
                <img src="/LOGO.png" alt="PortoFlux" className="h-8 w-auto object-contain" />
                <span className="text-xl font-bold text-white">PortoFlux</span>
              </Link>
              <p className="text-gray-400 text-sm max-w-sm">
                Empowering investors with intelligent analytics and the proprietary Flux Score™ 
                technology. Your journey to smarter investing starts here.
              </p>
            </div>
            <div>
              <h4 className="text-white font-semibold mb-4">Platform</h4>
              <ul className="space-y-2 text-sm text-gray-400">
                <li><Link to="/dashboard" className="hover:text-emerald-400 transition-colors">Dashboard</Link></li>
                <li><Link to="/screener" className="hover:text-emerald-400 transition-colors">Screener</Link></li>
                <li><Link to="/fluxfield" className="hover:text-emerald-400 transition-colors">Flux Field</Link></li>
                <li><Link to="/analysis" className="hover:text-emerald-400 transition-colors">Analysis</Link></li>
              </ul>
            </div>
            <div>
              <h4 className="text-white font-semibold mb-4">Account</h4>
              <ul className="space-y-2 text-sm text-gray-400">
                <li><Link to="/login" className="hover:text-emerald-400 transition-colors">Login</Link></li>
                <li><Link to="/register" className="hover:text-emerald-400 transition-colors">Register</Link></li>
                <li><Link to="/profile" className="hover:text-emerald-400 transition-colors">Settings</Link></li>
              </ul>
            </div>
          </div>
          <div className="border-t border-gray-800 pt-8 flex flex-col md:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <span className="px-2 py-1 bg-amber-500/10 border border-amber-500/30 rounded text-amber-400 text-xs font-medium">
                Beta v0.9
              </span>
              <p className="text-gray-500 text-sm">
                © 2025 PortoFlux. All rights reserved.
              </p>
            </div>
            <p className="text-gray-600 text-xs text-center md:text-right max-w-md">
              Data provided for informational purposes only. Not financial advice. 
              Some metrics may be temporarily unavailable due to third-party API limitations.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
