import React from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { ScanFace, LogOut, Cpu } from 'lucide-react';
import { useAuth } from '../context/authState.js';

const ROLE_ROUTE = {
  admin: '/admin',
  rrhh: '/rrhh',
  operador: '/guardia'
};

export default function Navbar() {
  const { user, mode, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  return (
    <header className="navbar">
      <div className="navbar-inner">
        <Link to="/" className="brand">
          <ScanFace size={22} color="#38bdf8" />
          <span>BioGate IoT Attendance</span>
          <span className="badge">
            <Cpu size={12} />
            {mode === 'showcase' ? 'Render Showcase' : 'On-Premise Prod'}
          </span>
        </Link>

        <nav className="nav-links">
          <NavLink to="/" className="nav-link" end>Vitrina</NavLink>
          <NavLink to="/kiosko" className="nav-link">Kiosko Puerta</NavLink>
          <NavLink to="/arquitectura" className="nav-link">Arquitectura Edge</NavLink>

          {user && (
            <>
              {(user.role === 'operador' || user.role === 'admin') && (
                <NavLink to="/guardia" className="nav-link">Guardia & Cámaras</NavLink>
              )}
              {(user.role === 'rrhh' || user.role === 'admin') && (
                <NavLink to="/rrhh" className="nav-link">RRHH & Nómina</NavLink>
              )}
              {user.role === 'admin' && (
                <NavLink to="/admin" className="nav-link">Admin / Edge</NavLink>
              )}
            </>
          )}
        </nav>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {user ? (
            <>
              <Link to={ROLE_ROUTE[user.role] || '/'} className="badge ok">
                {user.role_label}
              </Link>
              <button type="button" className="btn" onClick={handleLogout}>
                <LogOut size={14} /> Salir
              </button>
            </>
          ) : (
            <Link to="/login" className="btn btn-primary">Ingresar por Rol</Link>
          )}
        </div>
      </div>
    </header>
  );
}
