import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/authState.js';

export default function ProtectedRoute({ allowedRoles, children }) {
  const { user } = useAuth();
  const location = useLocation();

  if (!user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return (
      <div className="container">
        <div className="card">
          <h2>Acceso Restringido por RBAC (403)</h2>
          <p className="muted">
            Tu rol actual (<strong>{user.role_label}</strong>) no tiene permisos para acceder a este módulo.
          </p>
        </div>
      </div>
    );
  }

  return children;
}
