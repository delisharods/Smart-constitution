import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import { ShieldCheck, Mail, Lock, ArrowRight, AlertCircle } from 'lucide-react';
import { useUser } from '../contexts/UserContext';

const API = 'http://127.0.0.1:8000';

const AdminLogin = () => {
  const [email, setEmail]       = useState('');
  const [password, setPassword] = useState('');
  const [error, setError]       = useState('');
  const [loading, setLoading]   = useState(false);

  const { setUserProfile } = useUser();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!email || !password) {
      setError('Please fill in all fields.');
      return;
    }

    setLoading(true);

    try {
      // Hits a separate admin endpoint — completely independent of user login
      const res = await fetch(`${API}/admin/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
      });

      const data = await res.json();

      if (!res.ok) {
        // Backend should return { detail: "..." } on failure
        setError(data.detail || 'Invalid admin credentials.');
        return;
      }

      // data should contain: { token, name, email }
      // We set role: 'admin' so AdminRoute lets this user through
      // and normal users (role: undefined) are never affected
      setUserProfile({
        isLoggedIn: true,
        role:       'admin',
        adminRole:  data.admin_role || 'super_admin',
        token:      data.token,
        name:       data.name  || 'Admin',
        email:      data.email || email,
      });

      navigate('/admin/dashboard');
    } catch (err) {
      setError('Could not reach the server. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-stone-900 to-stone-800 flex items-center justify-center px-4">
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-stone-800 border border-stone-700 rounded-2xl shadow-2xl max-w-md w-full p-8"
      >
        {/* Header */}
        <div className="text-center mb-8">
          <div className="w-16 h-16 bg-gradient-to-br from-amber-500 to-amber-700 rounded-full mx-auto flex items-center justify-center mb-4 shadow-lg">
            <ShieldCheck className="w-8 h-8 text-white" />
          </div>
          <h2 className="text-2xl font-bold text-white">Admin Portal</h2>
          <p className="text-stone-400 mt-2 text-sm">Game of Law — restricted access</p>
        </div>

        {/* Global error */}
        {error && (
          <div className="flex items-center gap-2 bg-red-900/40 border border-red-700 text-red-300 px-4 py-3 rounded-lg mb-6 text-sm">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate>
          {/* Email */}
          <div className="mb-5">
            <label className="block text-stone-300 mb-2 text-sm font-medium" htmlFor="admin-email">
              Admin Email
            </label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Mail className="h-5 w-5 text-stone-500" />
              </div>
              <input
                id="admin-email"
                type="email"
                autoComplete="username"
                className="bg-stone-700 border border-stone-600 text-white text-sm rounded-lg focus:ring-amber-500 focus:border-amber-500 block w-full pl-10 p-3 placeholder-stone-500"
                placeholder="admin@gameoflaw.in"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
          </div>

          {/* Password */}
          <div className="mb-7">
            <label className="block text-stone-300 mb-2 text-sm font-medium" htmlFor="admin-password">
              Password
            </label>
            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Lock className="h-5 w-5 text-stone-500" />
              </div>
              <input
                id="admin-password"
                type="password"
                autoComplete="current-password"
                className="bg-stone-700 border border-stone-600 text-white text-sm rounded-lg focus:ring-amber-500 focus:border-amber-500 block w-full pl-10 p-3 placeholder-stone-500"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-gradient-to-r from-amber-600 to-amber-700 hover:from-amber-500 hover:to-amber-600 disabled:opacity-50 disabled:cursor-not-allowed text-white font-semibold py-3 px-4 rounded-lg transition duration-300 flex items-center justify-center gap-2"
          >
            {loading ? (
              <span className="animate-pulse">Verifying…</span>
            ) : (
              <>
                <span>Access Dashboard</span>
                <ArrowRight className="h-5 w-5" />
              </>
            )}
          </button>
        </form>

        <p className="text-center text-stone-600 text-xs mt-6">
          Not an admin?{' '}
          <a href="/login" className="text-amber-500 hover:underline">
            Go to user login
          </a>
        </p>
      </motion.div>
    </div>
  );
};

export default AdminLogin;