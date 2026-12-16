import React from 'react';
import ReactDOM from 'react-dom/client';
import {
  RouterProvider,
  createBrowserRouter,
  Navigate,
} from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext.jsx';
import { ProtectedRoute } from './components/ProtectedRoute.jsx';
import RoleLayout from './components/RoleLayout.jsx';
import Login from './pages/Login/Login.jsx';
import Home from './pages/Home/Home.jsx';
import Scadenze from './pages/Scadenze/Scadenze.jsx';
import Impatto from './pages/Impatto/Impatto.jsx';
import MieiTurni from './pages/MieiTurni/MieiTurni.jsx';
import Turni from './pages/Turni/Turni.jsx';
import Donazioni from './pages/Donazioni/Donazioni.jsx';
import NuovaDonazione from './pages/Donatore/NuovaDonazione.jsx';
import LeMieDonazioni from './pages/Donatore/LeMieDonazioni.jsx';
import './styles/index.css';

function AppWithAuth() {
  const { token, user, loading } = useAuth();

  if (loading) return null;

  // Se già autenticato e si atterra su /, redirect per ruolo
  if (token && user) {
    const ruolo = (user.ruolo || '').toLowerCase();
    if (ruolo === 'volontario') {
      return <Navigate to="/miei-turni" replace />;
    }
    if (ruolo === 'admin') {
      return <Navigate to="/scadenze" replace />;
    }
    if (ruolo === 'operatore') {
      return <Navigate to="/turni" replace />;
    }
    if (ruolo === 'donatore') {
      return <Navigate to="/le-mie-donazioni" replace />;
    }
    return <Navigate to="/home" replace />;
  }

  return <Navigate to="/login" replace />;
}

const router = createBrowserRouter([
  { path: '/', element: <AppWithAuth /> },
  { path: '/login', element: <Login /> },
  {
    path: '/home',
    element: (
      <ProtectedRoute>
        <Home />
      </ProtectedRoute>
    ),
  },
  {
    path: '/miei-turni',
    element: (
      <ProtectedRoute allowedRoles={['volontario']}>
        <RoleLayout>
          <MieiTurni />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/scadenze',
    element: (
      <ProtectedRoute allowedRoles={['admin', 'operatore']}>
        <RoleLayout>
          <Scadenze />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/impatto',
    element: (
      <ProtectedRoute allowedRoles={['admin', 'operatore', 'donatore']}>
        <RoleLayout>
          <Impatto />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/turni',
    element: (
      <ProtectedRoute allowedRoles={['admin', 'operatore']}>
        <RoleLayout>
          <Turni />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/donazioni',
    element: (
      <ProtectedRoute allowedRoles={['admin', 'operatore']}>
        <RoleLayout>
          <Donazioni />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/nuova-donazione',
    element: (
      <ProtectedRoute allowedRoles={['donatore']}>
        <RoleLayout>
          <NuovaDonazione />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  {
    path: '/le-mie-donazioni',
    element: (
      <ProtectedRoute allowedRoles={['donatore']}>
        <RoleLayout>
          <LeMieDonazioni />
        </RoleLayout>
      </ProtectedRoute>
    ),
  },
  { path: '*', element: <Navigate to="/" replace /> },
]);

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  </React.StrictMode>,
);