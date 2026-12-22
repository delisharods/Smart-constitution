import React, {
  createContext,
  useContext,
  useReducer,
  useEffect,
} from 'react';

const UserContext = createContext(null);

const initialState = {
  user: {
    isLoggedIn: false,
    name: '',
    email: '',
    token: '',
    role: '',
    adminRole: '',
    streakDays: 0,
    lastLoginDate: null,
  },
  // Quiz scores are retained. No XP, levels, rewards, or age categories.
  gameProgress: {
    quiz: { level: 1, score: 0, totalPlayed: 0, bestScore: 0 },
    modules: {},
  },
  settings: {
    soundEnabled: true,
    animationsEnabled: true,
    difficulty: 'medium',
  },
};

function userReducer(state, action) {
  switch (action.type) {
    case 'SET_USER_PROFILE':
      return {
        ...state,
        user: { ...state.user, ...action.payload },
      };

    case 'LOAD_FROM_STORAGE': {
      const savedUser = action.payload?.user || {};
      const savedProgress = action.payload?.gameProgress || {};

      // Restore only supported profile fields from older browser storage.
      const cleanUser = {
        isLoggedIn: savedUser.isLoggedIn ?? state.user.isLoggedIn,
        name: savedUser.name ?? state.user.name,
        email: savedUser.email ?? state.user.email,
        token: savedUser.token ?? state.user.token,
        role: savedUser.role ?? state.user.role,
        adminRole: savedUser.adminRole ?? state.user.adminRole,
        streakDays: savedUser.streakDays ?? state.user.streakDays,
        lastLoginDate: savedUser.lastLoginDate ?? state.user.lastLoginDate,
      };

      return {
        ...state,
        user: { ...state.user, ...cleanUser },
        gameProgress: {
          ...state.gameProgress,
          ...savedProgress,
          quiz: {
            ...state.gameProgress.quiz,
            ...(savedProgress.quiz || {}),
          },
          modules: savedProgress.modules || {},
        },
      };
    }

    case 'UPDATE_GAME_PROGRESS':
      return {
        ...state,
        gameProgress: {
          ...state.gameProgress,
          [action.payload.game]: {
            ...state.gameProgress[action.payload.game],
            ...action.payload.data,
          },
        },
      };

    case 'UPDATE_MODULE_PROGRESS':
      return {
        ...state,
        gameProgress: {
          ...state.gameProgress,
          modules: {
            ...state.gameProgress.modules,
            [action.payload.moduleId]: {
              ...state.gameProgress.modules[action.payload.moduleId],
              ...action.payload.data,
            },
          },
        },
      };

    case 'LOGOUT':
      return initialState;

    default:
      return state;
  }
}

export function UserProvider({ children }) {
  const [state, dispatch] = useReducer(userReducer, initialState);

  useEffect(() => {
    const saved = localStorage.getItem('gameOfLawUserData');
    if (!saved) return;

    try {
      dispatch({
        type: 'LOAD_FROM_STORAGE',
        payload: JSON.parse(saved),
      });
    } catch (error) {
      console.error('Storage load error:', error);
      localStorage.removeItem('gameOfLawUserData');
    }
  }, []);

  useEffect(() => {
    localStorage.setItem(
      'gameOfLawUserData',
      JSON.stringify({
        user: state.user,
        gameProgress: state.gameProgress,
      })
    );
  }, [state.user, state.gameProgress]);

  const setUserProfile = (data) => {
    dispatch({ type: 'SET_USER_PROFILE', payload: data });
  };

  const updateGameProgress = (game, data) => {
    dispatch({
      type: 'UPDATE_GAME_PROGRESS',
      payload: { game, data },
    });
  };

  const updateModuleProgress = (moduleId, data) => {
    dispatch({
      type: 'UPDATE_MODULE_PROGRESS',
      payload: { moduleId, data },
    });
  };

  const logout = () => {
    localStorage.removeItem('gameOfLawUserData');
    dispatch({ type: 'LOGOUT' });
  };

  return (
    <UserContext.Provider
      value={{
        ...state,
        setUserProfile,
        updateGameProgress,
        updateModuleProgress,
        logout,
      }}
    >
      {children}
    </UserContext.Provider>
  );
}

export const useUser = () => {
  const context = useContext(UserContext);
  if (!context) {
    throw new Error('useUser must be used within UserProvider');
  }
  return context;
};
