import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  BookOpen,
  FileText,
  ChevronRight,
  Target,
  Sparkles,
} from 'lucide-react';
import { useUser } from '../contexts/UserContext';

const API = 'http://127.0.0.1:8000';

const Dashboard = ({ onNavigate }) => {
  const { user } = useUser();
  const [serverStats, setServerStats] = useState(null);

  useEffect(() => {
    const fetchStats = async () => {
      if (!user.isLoggedIn || !user.token) return;

      try {
        const response = await fetch(`${API}/user-stats`, {
          headers: { Authorization: `Bearer ${user.token}` },
        });

        if (response.ok) {
          setServerStats(await response.json());
        }
      } catch (error) {
        console.error('Could not fetch learning statistics:', error);
      }
    };

    fetchStats();
  }, [user.isLoggedIn, user.token]);

  const quickActions = [
    {
      id: 'modules',
      title: 'Legal Academy',
      description: 'Explore structured learning modules in law.',
      icon: BookOpen,
      gradient: 'from-stone-700 to-stone-900',
      path: '/modules',
    },
    {
      id: 'pdf-learn',
      title: 'Learn from a PDF',
      description: 'Generate summaries, mind maps, quizzes and flashcards.',
      icon: FileText,
      gradient: 'from-amber-600 to-yellow-700',
      path: '/pdf-learn',
    },
  ];

  return (
    <div
      className="min-h-screen relative overflow-hidden font-sans"
      style={{ background: 'linear-gradient(to bottom right, #fdf8f1, #f4ede4)' }}
    >
      <div className="absolute inset-0 z-0 opacity-40 pointer-events-none">
        <div className="absolute top-[-10%] left-[-10%] w-[40%] h-[40%] rounded-full bg-amber-200 blur-[120px]" />
        <div className="absolute bottom-[-10%] right-[-10%] w-[40%] h-[40%] rounded-full bg-orange-200 blur-[120px]" />
      </div>

      <div className="relative z-10 max-w-7xl mx-auto px-6 py-8">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          className="relative mb-12 overflow-hidden rounded-[2.5rem] shadow-2xl shadow-orange-900/20"
        >
          <div className="p-1 bg-gradient-to-r from-amber-600 via-orange-900 to-stone-900">
            <div className="bg-stone-900/95 backdrop-blur-xl rounded-[2.4rem] p-8 md:p-12">
              <div className="max-w-3xl space-y-4">
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/20">
                  <Sparkles className="w-4 h-4 text-amber-500" />
                  <span className="text-amber-500 text-xs font-bold tracking-widest uppercase">
                    Your Learning Space
                  </span>
                </div>

                <h1 className="text-4xl md:text-5xl font-black text-white">
                  Welcome back,{' '}
                  <span className="text-transparent bg-clip-text bg-gradient-to-r from-amber-200 to-amber-500">
                    {user.name || user.username || 'Learner'}
                  </span>!
                </h1>

                <p className="text-stone-300 text-lg max-w-2xl">
                  Keep building your understanding of law and the Indian Constitution.
                  Every lesson and quiz helps strengthen your knowledge.
                </p>

                <button
                  onClick={() => onNavigate('/modules')}
                  className="mt-3 inline-flex items-center gap-2 rounded-xl bg-amber-500 px-5 py-3 font-bold text-stone-950 hover:bg-amber-400 transition-colors"
                >
                  <ChevronRight size={18} />
                </button>
              </div>
            </div>
          </div>
        </motion.div>

        {/* Both columns stretch to the same height */}
        <div className="grid lg:grid-cols-3 gap-8 items-stretch">
          {/* Left column: heading + cards that fill the remaining height */}
          <div className="lg:col-span-2 flex flex-col gap-6">
            <h2 className="text-2xl font-black text-stone-900 flex items-center gap-3">
              <BookOpen className="text-amber-600" size={24} />
              
            </h2>

            <div className="flex-1 grid gap-4 auto-rows-fr">
              {quickActions.map((action) => (
                <motion.div
                  key={action.id}
                  whileHover={{ x: 8 }}
                  onClick={() => onNavigate(action.path)}
                  className="group relative cursor-pointer bg-white p-8 rounded-[2rem] border border-stone-200 shadow-sm hover:border-amber-300 transition-all overflow-hidden flex items-center"
                >
                  <div className="absolute top-0 right-0 w-32 h-32 bg-stone-50 rounded-full -mr-16 -mt-16 group-hover:bg-amber-50 transition-colors" />
                  <div className="relative z-10 flex items-center gap-6 w-full">
                    <div className={`w-16 h-16 rounded-2xl bg-gradient-to-br ${action.gradient} flex items-center justify-center shadow-lg text-white transform group-hover:scale-110 transition-transform`}>
                      <action.icon size={30} />
                    </div>
                    <div className="flex-1">
                      <h3 className="text-xl font-bold text-stone-900 mb-1">{action.title}</h3>
                      <p className="text-stone-500 text-sm">{action.description}</p>
                    </div>
                    <ChevronRight className="text-stone-300 group-hover:text-amber-600 group-hover:translate-x-2 transition-all" />
                  </div>
                </motion.div>
              ))}
            </div>
          </div>

          {/* Right column: recommendations */}
          <div className="bg-stone-900 rounded-[2.5rem] p-8 text-white shadow-2xl relative overflow-hidden">
            <div className="absolute top-0 right-0 w-24 h-24 bg-amber-500/10 blur-2xl" />
            <h3 className="text-xl font-bold mb-6 flex items-center gap-2">
              <Target className="text-amber-500" /> Learning Recommendations
            </h3>
            <div className="space-y-4">
              {(serverStats?.personalized_recommendations || []).slice(0, 3).map((item, index) => (
                <div key={`${item.title}-${index}`} className="p-4 rounded-2xl bg-white/5 border border-white/10">
                  <p className="text-xs font-bold text-amber-500 uppercase mb-1">
                    {item.priority || 'Suggested'}
                  </p>
                  <p className="text-sm font-semibold">{item.title}</p>
                  <p className="text-xs text-stone-300 mt-1">{item.description}</p>
                </div>
              ))}
              {(!serverStats?.personalized_recommendations ||
                serverStats.personalized_recommendations.length === 0) && (
                <p className="text-sm text-stone-300">
                  Complete a quiz or learning module to receive study recommendations here.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Dashboard;