import React from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Scale, User, BookOpen, Home, FileText, LayoutDashboard, LogOut, Brain } from "lucide-react";
import { useUser } from "../contexts/UserContext";

export default function Navbar() {
  const { user, logout } = useUser();
  const location = useLocation();
  const navigate = useNavigate();

  const navItems = [
    { path: "/",          label: "Home",       icon: Home },
    { path: "/dashboard", label: "Dashboard",  icon: LayoutDashboard },
    { path: "/modules",   label: "Modules",    icon: BookOpen },
    { path: "/adaptive",  label: "Adaptive Quiz", icon: Brain },
    { path: "/pdf-learn", label: "Upload PDF", icon: FileText },
  ];

  const isActive = (path) => location.pathname === path;

  const handleLogout = () => {
    if (typeof logout === "function") {
      logout();
    }
    navigate("/login");
  };

  return (
    <nav className="bg-amber-800/95 backdrop-blur-sm border-b border-amber-900 sticky top-0 z-50 text-white">
      <div className="max-w-7xl mx-auto px-4 py-3">
        <div className="flex justify-between items-center">

          {/* Logo */}
          <Link to="/" className="flex items-center gap-3 group">
            <div className="w-10 h-10 bg-gradient-to-r from-amber-400 to-amber-500 rounded-full flex items-center justify-center">
              <Scale className="w-6 h-6 text-white" />
            </div>
            <h1 className="font-bold text-xl text-white group-hover:text-amber-300 transition-colors">
              Smart Constitution
            </h1>
          </Link>

          {/* Navigation Links */}
          <div className="hidden md:flex items-center space-x-1">
            {navItems.map((item) => (
              <Link
                key={item.path}
                to={item.path}
                className={`px-4 py-2 rounded-lg font-medium transition-all duration-200 ${
                  isActive(item.path)
                    ? "bg-amber-700 text-white"
                    : "text-white hover:text-white hover:bg-amber-700/50"
                }`}
              >
                <div className="flex items-center space-x-2">
                  {item.icon && <item.icon className="w-4 h-4" />}
                  <span>{item.label}</span>
                </div>
              </Link>
            ))}
          </div>

          {/* User Name + Logout */}
          <div className="flex items-center gap-2">
            <div className="flex items-center space-x-2 bg-amber-700/50 px-3 py-1.5 rounded-full">
              <User className="w-4 h-4 text-amber-200" />
              <span className="text-sm font-medium text-white">
                {user.name || user.username || "Guest"}
              </span>
            </div>

            {user.isLoggedIn && (
              <button
                onClick={handleLogout}
                title="Log out"
                className="flex items-center gap-2 bg-amber-950/40 hover:bg-red-600 px-3 py-1.5 rounded-full text-sm font-medium transition-colors"
              >
                <LogOut className="w-4 h-4" />
                <span className="hidden sm:inline">Logout</span>
              </button>
            )}
          </div>
        </div>

        {/* Mobile Navigation */}
        <div className="md:hidden mt-3 flex space-x-1 overflow-x-auto pb-1">
          {navItems.map((item) => (
            <Link
              key={item.path}
              to={item.path}
              className={`flex-shrink-0 px-3 py-2 text-center text-sm font-medium rounded-lg transition-all duration-200 ${
                isActive(item.path)
                  ? "bg-amber-700 text-white"
                  : "text-white hover:text-white hover:bg-amber-700/50"
              }`}
            >
              {item.label}
            </Link>
          ))}
        </div>

      </div>
    </nav>
  );
}