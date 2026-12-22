import React from 'react';
import {
  BrowserRouter as Router,
  Routes,
  Route,
  Navigate,
  useNavigate,
} from 'react-router-dom';

import { UserProvider, useUser } from './contexts/UserContext';
import Dashboard from './components/Dashboard';
import Navbar from './components/Navbar';
import Home from './components/Home';
import Login from './components/Login';
import Quiz from './components/EnhancedQuiz';
import LearningModules from './components/LearningModules';
import Modules from './components/Modules';
import MindMapPage from './components/MindMapPage';
import LessonViewer from './components/LessonViewer';
import ConstitutionChatbot from './components/ConstitutionChatbot';
import DynamicPdfLearning from './components/DynamicPdfLearning';
import AdminLogin from './components/AdminLogin';
import AdminDashboard from './components/AdminDashboard';
import AdminRoute from './components/AdminRoute';
import AdaptiveQuiz from './components/AdaptiveQuiz';
import AnnouncementBanner from './components/AnnouncementBanner';

function AppContent() {
  const { user } = useUser();
  const navigate = useNavigate();

  const ProtectedRoute = ({ children }) => {
    if (!user.isLoggedIn) return <Navigate to="/login" replace />;
    return children;
  };

  return (
    <>
      {user.isLoggedIn && <Navbar />}
      {user.isLoggedIn && user.role !== 'admin' && <AnnouncementBanner />}

      <div className="min-h-screen bg-gradient-to-br from-amber-50 to-stone-100">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<Login />} />

          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <Dashboard onNavigate={navigate} />
              </ProtectedRoute>
            }
          />

          <Route path="/modules" element={<ProtectedRoute><Modules /></ProtectedRoute>} />
          <Route path="/modules/:moduleId" element={<ProtectedRoute><LearningModules /></ProtectedRoute>} />
          <Route path="/lesson/:moduleId/:lessonId" element={<ProtectedRoute><LessonViewer /></ProtectedRoute>} />
          <Route path="/mindmap" element={<ProtectedRoute><MindMapPage /></ProtectedRoute>} />
          <Route path="/mindmap/:moduleId" element={<ProtectedRoute><MindMapPage /></ProtectedRoute>} />
          <Route path="/quiz" element={<ProtectedRoute><Quiz /></ProtectedRoute>} />
          <Route path="/adaptive" element={<ProtectedRoute><AdaptiveQuiz /></ProtectedRoute>} />
          <Route path="/pdf-learn" element={<ProtectedRoute><DynamicPdfLearning /></ProtectedRoute>} />

          <Route path="/admin/login" element={<AdminLogin />} />
          <Route path="/admin/dashboard" element={<AdminRoute><AdminDashboard /></AdminRoute>} />

          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>

        <ConstitutionChatbot />
      </div>
    </>
  );
}

function App() {
  return (
    <UserProvider>
      <Router>
        <AppContent />
      </Router>
    </UserProvider>
  );
}

export default App;
