import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import { LogIn, UserPlus, Mail, Lock, User, ArrowRight, AlertCircle } from 'lucide-react';
import { useUser } from '../contexts/UserContext';

// Your FastAPI backend. Change this when you deploy.
const API_URL = 'http://localhost:8000';

const Login = () => {
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [emailError, setEmailError] = useState('');
  const [passwordError, setPasswordError] = useState('');
  const [loading, setLoading] = useState(false);

  const { setUserProfile } = useUser();
  const navigate = useNavigate();

  const isRegister = mode === 'register';

  const validateEmail = (value) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);

  const validatePassword = (value) => {
    if (value.length < 8) return 'Password must be at least 8 characters long';
    if (!/[A-Z]/.test(value)) return 'Password must contain at least one uppercase letter';
    if (!/[0-9]/.test(value)) return 'Password must contain at least one number';
    if (!/[!@#$%^&*()_+\-=[\]{};':"\\|,.<>/?]/.test(value))
      return 'Password must contain at least one special character';
    return '';
  };

  // FastAPI errors come as a string or as a list of validation objects
  const extractError = (data, fallback) => {
    if (!data || !data.detail) return fallback;
    if (typeof data.detail === 'string') return data.detail;
    if (Array.isArray(data.detail)) {
      return data.detail
        .map((d) => `${(d.loc || []).slice(1).join('.')}: ${d.msg}`)
        .join(' | ');
    }
    return fallback;
  };

  const switchMode = (newMode) => {
    setMode(newMode);
    setError('');
    setSuccess('');
    setEmailError('');
    setPasswordError('');
  };

  const loginUser = async () => {
    // /token uses OAuth2PasswordRequestForm, so it needs form-encoded data
    const body = new URLSearchParams();
    body.append('username', email);
    body.append('password', password);

    const tokenRes = await fetch(`${API_URL}/token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
    });

    const tokenData = await tokenRes.json().catch(() => ({}));

    if (!tokenRes.ok) {
      throw new Error(extractError(tokenData, 'Incorrect email or password'));
    }

    const token = tokenData.access_token;
    localStorage.setItem('token', token);

    // Fetch the profile saved in MongoDB
    let profile = {};
    try {
      const meRes = await fetch(`${API_URL}/users/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (meRes.ok) profile = await meRes.json();
    } catch (_) {
      // profile is optional; login still succeeded
    }

    setUserProfile({
      ...profile,
      isLoggedIn: true,
      email: profile.email || email,
      token,
    });

    navigate('/dashboard');
  };

  const registerUser = async () => {
    const res = await fetch(`${API_URL}/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      // Make sure these field names match UserCreate in app/models.py
     body: JSON.stringify({ username: fullName, email, password }),
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      throw new Error(extractError(data, 'Registration failed'));
    }

    // Account is now saved in MongoDB, so sign in right away
    await loginUser();
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    setError('');
    setSuccess('');
    setEmailError('');
    setPasswordError('');

    if (!email || !password) {
      setError('Please fill in all fields');
      return;
    }

    if (!validateEmail(email)) {
      setEmailError('Please enter a valid email address');
      return;
    }

    // Strict password rules only when creating an account,
    // so existing users are never blocked from logging in.
    if (isRegister) {
      const result = validatePassword(password);
      if (result) {
        setPasswordError(result);
        return;
      }
    }

    setLoading(true);

    try {
      if (isRegister) {
        await registerUser();
      } else {
        await loginUser();
      }
    } catch (err) {
      if (err instanceof TypeError) {
        setError(
          'Cannot reach the server. Check that the backend is running on ' + API_URL
        );
      } else {
        setError(err.message);
      }
    } finally {
      setLoading(false);
    }
  };

  const inputClass = (hasError) =>
    `bg-stone-50 border ${
      hasError ? 'border-red-500' : 'border-stone-300'
    } text-stone-900 text-sm rounded-lg focus:ring-amber-500 focus:border-amber-500 block w-full pl-10 p-3`;

  return (
    <div className="min-h-screen bg-gradient-to-br from-amber-50 to-stone-100 flex items-center justify-center px-4">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6 }}
        className="bg-white rounded-2xl shadow-xl max-w-md w-full p-8"
      >
        <div className="text-center mb-8">
          <div className="w-16 h-16 bg-gradient-to-r from-amber-500 to-amber-700 rounded-full mx-auto flex items-center justify-center mb-4">
            {isRegister ? (
              <UserPlus className="w-8 h-8 text-white" />
            ) : (
              <LogIn className="w-8 h-8 text-white" />
            )}
          </div>

          <h2 className="text-2xl font-bold text-amber-800">
            {isRegister ? 'Create your account' : 'Welcome to Smart Constitution'}
          </h2>

          <p className="text-stone-600 mt-2">
            {isRegister
              ? 'Join and start your legal learning journey'
              : 'Sign in to continue your legal learning journey'}
          </p>
        </div>

        {error && (
          <div className="bg-red-50 text-red-700 px-4 py-3 rounded-lg mb-6 text-sm">
            {error}
          </div>
        )}

        {success && (
          <div className="bg-green-50 text-green-700 px-4 py-3 rounded-lg mb-6 text-sm">
            {success}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          {isRegister && (
            <div className="mb-5">
              <label
                className="block text-stone-700 mb-2 text-sm font-medium"
                htmlFor="fullName"
              >
                Full name
              </label>

              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <User className="h-5 w-5 text-stone-400" />
                </div>

                <input
                  id="fullName"
                  type="text"
                  className={inputClass(false)}
                  placeholder="Your name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                />
              </div>
            </div>
          )}

          <div className="mb-5">
            <label
              className="block text-stone-700 mb-2 text-sm font-medium"
              htmlFor="email"
            >
              Email
            </label>

            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Mail className="h-5 w-5 text-stone-400" />
              </div>

              <input
                id="email"
                type="email"
                className={inputClass(emailError)}
                placeholder="your.email@example.com"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  if (emailError) setEmailError('');
                }}
              />
            </div>

            {emailError && (
              <div className="flex items-center mt-2 text-red-500 text-sm">
                <AlertCircle className="w-4 h-4 mr-1" />
                <span>{emailError}</span>
              </div>
            )}
          </div>

          <div className="mb-5">
            <label
              className="block text-stone-700 mb-2 text-sm font-medium"
              htmlFor="password"
            >
              Password
            </label>

            <div className="relative">
              <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                <Lock className="h-5 w-5 text-stone-400" />
              </div>

              <input
                id="password"
                type="password"
                className={inputClass(passwordError)}
                placeholder="••••••••"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (passwordError) setPasswordError('');
                }}
              />
            </div>

            {passwordError && (
              <div className="flex items-center mt-2 text-red-500 text-sm">
                <AlertCircle className="w-4 h-4 mr-1" />
                <span>{passwordError}</span>
              </div>
            )}

            {isRegister && (
              <div className="mt-2 text-xs text-stone-500">
                Password must contain at least 8 characters, including 1
                uppercase letter, 1 number, and 1 special character.
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-gradient-to-r from-amber-600 to-amber-700 hover:from-amber-700 hover:to-amber-800 disabled:opacity-60 disabled:cursor-not-allowed text-white font-medium py-3 px-4 rounded-lg transition duration-300 flex items-center justify-center"
          >
            <span>
              {loading
                ? 'Please wait...'
                : isRegister
                ? 'Create Account'
                : 'Sign In'}
            </span>
            {!loading && <ArrowRight className="ml-2 h-5 w-5" />}
          </button>
        </form>

        <p className="text-center text-sm text-stone-600 mt-6">
          {isRegister ? 'Already have an account?' : "Don't have an account?"}{' '}
          <button
            type="button"
            onClick={() => switchMode(isRegister ? 'login' : 'register')}
            className="text-amber-700 font-medium hover:underline"
          >
            {isRegister ? 'Sign in' : 'Register'}
          </button>
        </p>
      </motion.div>
    </div>
  );
};

export default Login;