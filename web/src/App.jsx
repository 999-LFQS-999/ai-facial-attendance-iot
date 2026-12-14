import React, { Suspense, lazy } from 'react';
import { Route, Routes } from 'react-router-dom';
import Navbar from './components/Navbar.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import ShowcaseLanding from './pages/ShowcaseLanding.jsx';
import ArchitecturePage from './pages/ArchitecturePage.jsx';
import PublicKioskPage from './pages/PublicKioskPage.jsx';
import LoginPage from './pages/LoginPage.jsx';

const GuardiaWorkspace = lazy(() => import('./pages/GuardiaWorkspace.jsx'));
const RrhhWorkspace = lazy(() => import('./pages/RrhhWorkspace.jsx'));
const AdminWorkspace = lazy(() => import('./pages/AdminWorkspace.jsx'));

function ChunkLoader() {
  return (
    <div className="container">
      <div className="card muted">Cargando módulo RBAC...</div>
    </div>
  );
}

export default function App() {
  return (
    <>
      <Navbar />
      <Suspense fallback={<ChunkLoader />}>
        <Routes>
          <Route path="/" element={<ShowcaseLanding />} />
          <Route path="/arquitectura" element={<ArchitecturePage />} />
          <Route path="/kiosko" element={<PublicKioskPage />} />
          <Route path="/login" element={<LoginPage />} />

          <Route
            path="/guardia"
            element={
              <ProtectedRoute allowedRoles={['operador', 'admin']}>
                <GuardiaWorkspace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/rrhh"
            element={
              <ProtectedRoute allowedRoles={['rrhh', 'admin']}>
                <RrhhWorkspace />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminWorkspace />
              </ProtectedRoute>
            }
          />
        </Routes>
      </Suspense>
    </>
  );
}
