import React, { Suspense, lazy } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import RequireAuth from './components/auth/RequireAuth';
import LoginForm from './components/auth/LoginForm';
import DemoSession from './components/demo/DemoSession';
import { DEMO_MODE } from './config/env';
import './App.css';

// Carga diferida de paneles pesados (Leaflet y gestión CRUD) solo tras autenticar.
const UserDashboard = lazy(() => import('./components/dashboard/UserDashboard'));
const AdminDashboard = lazy(() => import('./components/admin/AdminDashboard'));

function App() {
  const app = (
    <AuthProvider>
      <Router>
        <Suspense
          fallback={
            <div className="loading-screen" role="status" aria-live="polite">
              Cargando panel...
            </div>
          }
        >
          <Routes>
            <Route path="/login" element={<LoginForm />} />
            <Route
              path="/"
              element={
                <RequireAuth>
                  <UserDashboard />
                </RequireAuth>
              }
            />
            <Route
              path="/admin"
              element={
                <RequireAuth requireAdmin={true}>
                  <AdminDashboard />
                </RequireAuth>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </Router>
    </AuthProvider>
  );

  return DEMO_MODE ? <DemoSession>{app}</DemoSession> : app;
}

export default App;
