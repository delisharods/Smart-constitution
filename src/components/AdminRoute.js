import { Navigate } from 'react-router-dom';
import { useUser } from '../contexts/UserContext';

// Wrap any /admin/* route with this component to block non-admins.
//
// Setup in your router (App.jsx or wherever routes are defined):
//
//   import AdminRoute     from './components/AdminRoute';
//   import AdminLogin     from './pages/AdminLogin';
//   import AdminDashboard from './pages/AdminDashboard';
//
//   <Route path="/admin/login"     element={<AdminLogin />} />
//   <Route path="/admin/dashboard" element={<AdminRoute><AdminDashboard /></AdminRoute>} />

export default function AdminRoute({ children }) {
  const { user } = useUser();

  if (!user.isLoggedIn || user.role !== 'admin') {
    return <Navigate to="/admin/login" replace />;
  }

  return children;
}