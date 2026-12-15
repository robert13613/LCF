import { createContext, useContext, useEffect, useState } from 'react';
import { login, getMe, saveSession, clearSession, getToken, getUser } from '../services/authApi.js';

const AuthContext = createContext(null);

/**
 * Provider di autenticazione. Gestisce:
 * - user, token, ruolo (lettura da localStorage all'avvio)
 * - login(email, password) -> chiama POST /api/auth/login, salva sessione, imposta stato
 * - logout() -> pulisce localStorage e stato
 * - validazione iniziale via GET /api/auth/me al mount
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const ruolo = user ? user.ruolo : null;

  useEffect(() => {
    let mounted = true;

    const initAuth = async () => {
      try {
        const savedToken = getToken();
        const savedUser = getUser();

        if (savedToken && savedUser) {
          // Valida il token chiamando /api/auth/me
          const meData = await getMe();
          if (mounted) {
            setToken(savedToken);
            setUser(meData.utente || meData || savedUser);
          }
        }
      } catch {
        // Token non valido o scaduto: pulisci sessione
        if (mounted) {
          clearSession();
          setToken(null);
          setUser(null);
        }
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    };

    initAuth();

    return () => {
      mounted = false;
    };
  }, []);

  const doLogin = async (email, password) => {
    const data = await login(email, password);
    saveSession(data.token, data.user);
    setToken(data.token);
    setUser(data.user);
    return data;
  };

  const doLogout = () => {
    clearSession();
    setToken(null);
    setUser(null);
  };

  const value = {
    user,
    token,
    ruolo,
    loading,
    error,
    login: doLogin,
    logout: doLogout,
    setError,
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

/**
 * Hook per consumare il contesto di autenticazione.
 * @returns {object} { user, token, ruolo, loading, error, login, logout }
 */
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth deve essere usato all'interno di AuthProvider");
  }
  return context;
}

export default AuthContext;