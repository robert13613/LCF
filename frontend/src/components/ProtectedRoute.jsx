import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

/**
 * Componente wrapper per le route private.
 *
 * - Se l'utente non è autenticato (nessun token), reindirizza a `/`.
 * - Se è specificata la prop opzionale `allowedRoles`, verifica il ruolo
 *   in modo case-insensitive e reindirizza gli utenti non autorizzati a `/home`.
 * - Altrimenti renderizza i figli (componenti protetti).
 */
export function ProtectedRoute({ children, allowedRoles }) {
  const { token, user, loading } = useAuth();

  if (loading) {
    return null;
  }

  if (!token || !user) {
    return <Navigate to="/" replace />;
  }

  if (allowedRoles && allowedRoles.length > 0) {
    const ruoloUtente = String(user.ruolo || '').trim().toLowerCase();
    const ruoliConsentiti = allowedRoles.map((ruolo) =>
      String(ruolo).trim().toLowerCase()
    );

    if (!ruoloUtente || !ruoliConsentiti.includes(ruoloUtente)) {
      return <Navigate to="/home" replace />;
    }
  }

  return children;
}

export default ProtectedRoute;