import React, { useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { KeyRound, ShieldCheck } from 'lucide-react';
import { DEMO_USERS } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';

export default function LoginPage() {
  const { mode, loginWithRole, loginWithCredentials } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('admin@biogate.local');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');

  const handleDemo = async (u) => {
    try {
      await loginWithRole(u.role);
      navigate(location.state?.from || u.workspace);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const user = await loginWithCredentials(email, password);
      const target = DEMO_USERS.find((d) => d.role === user.role)?.workspace || '/';
      navigate(location.state?.from || target);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="container" style={{ maxWidth: 760 }}>
      <div className="card">
        <span className="badge"><KeyRound size={13} /> Autenticación RBAC · BioGate IoT v2.0</span>
        <h1 style={{ margin: '10px 0 8px' }}>Ingresar por Rol</h1>
        {error && <div className="alert error">{error}</div>}

        {mode === 'showcase' ? (
          <div className="grid grid-2" style={{ marginTop: 14 }}>
            {DEMO_USERS.map((u) => (
              <button
                key={u.role}
                type="button"
                className="card"
                style={{ textAlign: 'left', cursor: 'pointer', borderColor: '#2d3f66' }}
                onClick={() => handleDemo(u)}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong>{u.role_label}</strong>
                  <ShieldCheck size={16} color="#38bdf8" />
                </div>
                <div className="mono muted" style={{ marginTop: 4 }}>{u.email}</div>
                <p className="muted" style={{ fontSize: 12, margin: '8px 0 0' }}>{u.description}</p>
              </button>
            ))}
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="grid" style={{ marginTop: 14 }}>
            <input className="input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Contraseña" required />
            <button type="submit" className="btn btn-primary">Iniciar Sesión con JWT</button>
          </form>
        )}
      </div>
    </div>
  );
}
