import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import {
  faLeaf, faUtensils, faDumbbell, faComments,
  faChartLine, faShieldAlt, faArrowRight, faCheckCircle,
  faMoon, faSun, faFire, faBolt, faHeartPulse
} from '@fortawesome/free-solid-svg-icons';

const LandingPage = () => {
  const navigate = useNavigate();
  const isLoggedIn = Boolean(localStorage.getItem('currentUserEmail'));
  const [isDark, setIsDark] = useState(() => localStorage.getItem('theme') === 'dark');

  useEffect(() => {
    if (isDark) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
    }
    window.dispatchEvent(new Event('themeUpdated'));
  }, [isDark]);

  const features = [
    {
      icon: faUtensils,
      title: 'AI Diet Planner',
      desc: '7-day personalized Indian & international meal plans balanced to your exact BMR, TDEE, and calorie targets.',
      color: 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30',
    },
    {
      icon: faDumbbell,
      title: 'Guided Workouts',
      desc: 'Goal- and anatomy-specific 45-minute routines with looping video demos and an AI voice-coached timer.',
      color: 'bg-blue-500/15 text-blue-500 border-blue-500/30',
    },
    {
      icon: faChartLine,
      title: 'Daily Macro Tracker',
      desc: 'Track calories, protein, carbs, fats, micronutrients, and hydration in real time from one clean dashboard.',
      color: 'bg-amber-500/15 text-amber-500 border-amber-500/30',
    },
    {
      icon: faComments,
      title: 'AI Health Coach',
      desc: '24/7 Gemini-powered nutrition advisor for instant meal swaps, authentic recipes, and fitness guidance.',
      color: 'bg-purple-500/15 text-purple-500 border-purple-500/30',
    },
  ];

  const steps = [
    {
      step: '01',
      icon: faHeartPulse,
      title: 'Enter Your Metrics',
      desc: 'Share your age, height, weight, dietary preference, and fitness goal (Fat Loss, Muscle Gain, or Maintenance).',
    },
    {
      step: '02',
      icon: faBolt,
      title: 'Get Your AI Plan',
      desc: 'Our engine calculates your BMR/TDEE and generates a 7-day single-dish meal plan with exact macros and recipes.',
    },
    {
      step: '03',
      icon: faFire,
      title: 'Track, Swap & Train',
      desc: 'Log meals, swap dishes with automatic calorie rebalancing, track hydration, and follow guided workout videos.',
    },
  ];

  const stats = [
    { value: '7-Day', label: 'Personalized Meal Plans' },
    { value: '50+', label: 'Guided Exercise Videos' },
    { value: '1-Click', label: 'Smart Meal Swapping' },
    { value: '24/7', label: 'Gemini AI Health Coach' },
  ];

  return (
    <div
      className={`min-h-screen font-sans flex flex-col transition-colors duration-300 ${
        isDark
          ? 'bg-gradient-to-br from-slate-900 via-slate-800 to-emerald-950 text-white'
          : 'bg-gradient-to-br from-slate-50 via-white to-emerald-50 text-slate-900'
      }`}
    >
      {/* Top Navbar */}
      <header className="w-full max-w-6xl mx-auto px-6 py-6 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-theme-accent text-slate-950 rounded-xl flex items-center justify-center shadow-lg shadow-emerald-500/20">
            <FontAwesomeIcon icon={faLeaf} className="text-lg" />
          </div>
          <div>
            <span className="text-xl font-black tracking-wide">
              FOODIE <span className="text-theme-accent">AI</span>
            </span>
            <p className={`text-[10px] uppercase tracking-widest font-semibold ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
              Nutrition Recommender
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Dark / Light Mode Toggle */}
          <button
            onClick={() => setIsDark(!isDark)}
            aria-label="Toggle theme"
            className={`w-10 h-10 rounded-xl border flex items-center justify-center transition cursor-pointer ${
              isDark
                ? 'bg-white/5 border-white/15 text-amber-300 hover:bg-white/10'
                : 'bg-slate-100 border-slate-200 text-slate-700 hover:bg-slate-200'
            }`}
            title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
          >
            <FontAwesomeIcon icon={isDark ? faSun : faMoon} />
          </button>

          {isLoggedIn ? (
            <button
              onClick={() => navigate('/dashboard')}
              className="px-5 py-2.5 bg-theme-accent hover:bg-emerald-600 text-slate-950 font-extrabold text-sm rounded-xl transition cursor-pointer shadow-lg shadow-emerald-500/20 flex items-center gap-2"
            >
              Go to Dashboard <FontAwesomeIcon icon={faArrowRight} />
            </button>
          ) : (
            <>
              <button
                onClick={() => navigate('/auth', { state: { isRegister: false } })}
                className={`px-4 py-2.5 text-sm font-bold transition cursor-pointer ${
                  isDark ? 'text-slate-200 hover:text-white' : 'text-slate-700 hover:text-slate-900'
                }`}
              >
                Sign In
              </button>
              <button
                onClick={() => navigate('/auth', { state: { isRegister: true } })}
                className="px-5 py-2.5 bg-theme-accent hover:bg-emerald-600 text-slate-950 font-extrabold text-sm rounded-xl transition cursor-pointer shadow-lg shadow-emerald-500/20"
              >
                Sign Up
              </button>
            </>
          )}
        </div>
      </header>

      {/* Hero Section */}
      <main className="flex-1 w-full max-w-6xl mx-auto px-6 pt-10 pb-20 flex flex-col items-center text-center">
        <div
          className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full border text-xs font-bold mb-6 ${
            isDark
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
              : 'bg-emerald-100 border-emerald-300 text-emerald-800'
          }`}
        >
          <FontAwesomeIcon icon={faShieldAlt} />
          Smart Nutrition • Personalized Workouts • AI Coaching
        </div>

        <h1 className="text-4xl sm:text-6xl font-black tracking-tight leading-tight max-w-3xl">
          Eat Smarter, Train Better with{' '}
          <span className="text-theme-accent">Foodie AI</span>
        </h1>

        <p className={`text-base sm:text-lg max-w-2xl mt-5 leading-relaxed ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>
          Your all-in-one AI nutritionist and fitness companion. Generate balanced 7-day meal plans,
          swap dishes on the fly, follow guided workout videos, and hit your health goals effortlessly.
        </p>

        <div className="flex flex-wrap items-center justify-center gap-4 mt-8">
          <button
            onClick={() => navigate(isLoggedIn ? '/dashboard' : '/auth', { state: { isRegister: true } })}
            className="px-7 py-4 bg-theme-accent hover:bg-emerald-600 text-slate-950 font-extrabold text-base rounded-2xl transition shadow-xl shadow-emerald-500/20 flex items-center gap-2.5 cursor-pointer"
          >
            {isLoggedIn ? 'Open Dashboard' : 'Start Your Journey Free'}
            <FontAwesomeIcon icon={faArrowRight} />
          </button>
          <button
            onClick={() => navigate(isLoggedIn ? '/inputs' : '/auth', { state: { isRegister: false } })}
            className={`px-7 py-4 border font-bold text-base rounded-2xl transition cursor-pointer ${
              isDark
                ? 'bg-white/5 hover:bg-white/10 border-white/15 text-white'
                : 'bg-white hover:bg-slate-100 border-slate-200 text-slate-800 shadow-sm'
            }`}
          >
            {isLoggedIn ? 'View Meal Planner' : 'Sign In'}
          </button>
        </div>

        <div className={`flex flex-wrap items-center justify-center gap-6 mt-8 text-xs font-semibold ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
          <span className="flex items-center gap-1.5">
            <FontAwesomeIcon icon={faCheckCircle} className="text-theme-accent" />
            BMR & TDEE Precision
          </span>
          <span className="flex items-center gap-1.5">
            <FontAwesomeIcon icon={faCheckCircle} className="text-theme-accent" />
            1-Click Meal Swaps
          </span>
          <span className="flex items-center gap-1.5">
            <FontAwesomeIcon icon={faCheckCircle} className="text-theme-accent" />
            2FA Account Security
          </span>
        </div>

        {/* Stats Bar */}
        <div
          className={`grid grid-cols-2 lg:grid-cols-4 gap-4 w-full mt-14 p-6 rounded-3xl border ${
            isDark
              ? 'bg-white/5 border-white/10'
              : 'bg-white border-slate-200 shadow-sm'
          }`}
        >
          {stats.map((s) => (
            <div key={s.label} className="flex flex-col items-center">
              <span className="text-2xl sm:text-3xl font-black text-theme-accent">{s.value}</span>
              <span className={`text-xs font-semibold mt-1 ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>{s.label}</span>
            </div>
          ))}
        </div>

        {/* Feature Cards */}
        <div className="w-full mt-20 text-left">
          <div className="text-center mb-10">
            <span className="text-xs font-extrabold uppercase tracking-widest text-theme-accent">Core Features</span>
            <h2 className="text-2xl sm:text-4xl font-black mt-2">Everything You Need to Stay on Track</h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {features.map((f) => (
              <div
                key={f.title}
                className={`rounded-3xl p-6 border transition-all ${
                  isDark
                    ? 'bg-white/5 backdrop-blur-md border-white/10 hover:border-emerald-500/40'
                    : 'bg-white border-slate-200 shadow-sm hover:border-emerald-400'
                }`}
              >
                <div className={`w-12 h-12 rounded-2xl border flex items-center justify-center text-xl mb-4 ${f.color}`}>
                  <FontAwesomeIcon icon={f.icon} />
                </div>
                <h3 className="text-lg font-extrabold mb-2">{f.title}</h3>
                <p className={`text-xs leading-relaxed ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>{f.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* How It Works Section */}
        <div className="w-full mt-20 text-left">
          <div className="text-center mb-10">
            <span className="text-xs font-extrabold uppercase tracking-widest text-theme-accent">How It Works</span>
            <h2 className="text-2xl sm:text-4xl font-black mt-2">Three Simple Steps to Your Goal</h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {steps.map((item) => (
              <div
                key={item.step}
                className={`rounded-3xl p-7 border relative overflow-hidden ${
                  isDark
                    ? 'bg-white/5 border-white/10'
                    : 'bg-white border-slate-200 shadow-sm'
                }`}
              >
                <span className="text-5xl font-black text-theme-accent/15 absolute top-4 right-6 select-none">
                  {item.step}
                </span>
                <div className="w-11 h-11 rounded-2xl bg-theme-accent/15 text-theme-accent flex items-center justify-center text-lg mb-4">
                  <FontAwesomeIcon icon={item.icon} />
                </div>
                <h3 className="text-lg font-extrabold mb-2">{item.title}</h3>
                <p className={`text-xs leading-relaxed ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>{item.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom CTA Banner */}
        <div
          className={`w-full mt-20 rounded-3xl p-8 sm:p-12 border text-center ${
            isDark
              ? 'bg-gradient-to-r from-emerald-950/80 via-slate-800/80 to-emerald-950/80 border-emerald-500/30'
              : 'bg-gradient-to-r from-emerald-50 via-white to-emerald-50 border-emerald-200 shadow-sm'
          }`}
        >
          <h2 className="text-2xl sm:text-3xl font-black">Ready to Transform Your Daily Routine?</h2>
          <p className={`text-sm sm:text-base max-w-xl mx-auto mt-3 ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>
            Create your free Foodie AI account in seconds and get your personalized meal plan and workout schedule today.
          </p>
          <button
            onClick={() => navigate(isLoggedIn ? '/dashboard' : '/auth', { state: { isRegister: true } })}
            className="mt-6 px-8 py-4 bg-theme-accent hover:bg-emerald-600 text-slate-950 font-extrabold text-sm sm:text-base rounded-2xl transition shadow-lg shadow-emerald-500/20 inline-flex items-center gap-2 cursor-pointer"
          >
            {isLoggedIn ? 'Go to Dashboard' : 'Create Free Account'}
            <FontAwesomeIcon icon={faArrowRight} />
          </button>
        </div>
      </main>

      {/* Footer */}
      <footer
        className={`w-full border-t py-6 text-center text-xs ${
          isDark ? 'border-white/10 text-slate-400' : 'border-slate-200 text-slate-500'
        }`}
      >
        © {new Date().getFullYear()} Foodie AI • Built for Smart Nutrition & Fitness
      </footer>
    </div>
  );
};

export default LandingPage;
