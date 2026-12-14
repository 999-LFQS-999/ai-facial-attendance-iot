import React, { useEffect, useState } from 'react';
import { Settings2, Users, ShieldCheck } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';

export default function AdminWorkspace() {
  const [users, setUsers] = useState([]);
  const [logs, setLogs] = useState([]);
  const [earThreshold, setEarThreshold] = useState('0.21');
  const [faceTolerance, setFaceTolerance] = useState('0.55');
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    Promise.all([dataAdapter.listUsers(), dataAdapter.listAuditLogs()]).then(([u, l]) => {
      setUsers(u);
      setLogs(l);
    });
  }, []);

  const handleSaveParams = (e) => {
    e.preventDefault();
    setSavedMsg(`Umbrales actualizados: EAR Liveness >= ${earThreshold} · Distancia 128D <= ${faceTolerance}.`);
  };

  return (
    <div className="container">
      <div style={{ marginBottom: 16 }}>
        <span className="badge"><Settings2 size={13} /> Consola Administrador del Sistema · /admin</span>
        <h1 style={{ margin: '8px 0 4px' }}>RBAC, Umbrales Biométricos & Bitácora Audit Logs</h1>
      </div>

      {savedMsg && <div className="alert ok">{savedMsg}</div>}

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Users size={18} color="#10b981" /> Cuentas RBAC del Sistema
          </h2>
          <table className="table">
            <thead><tr><th>Usuario</th><th>Rol</th><th>Estado</th></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td><strong>{u.full_name}</strong><div className="mono muted">{u.email}</div></td>
                  <td><span className="badge">{u.role}</span></td>
                  <td><span className="badge ok">{u.is_active ? 'Activo' : 'Inactivo'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <form onSubmit={handleSaveParams} className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <ShieldCheck size={18} color="#38bdf8" /> Parámetros Biométricos & Nodos Edge
          </h2>
          <div className="grid">
            <div>
              <label className="muted" style={{ fontSize: 12 }}>Umbral Liveness Ocular (EAR mínimo)</label>
              <input className="input" value={earThreshold} onChange={(e) => setEarThreshold(e.target.value)} />
            </div>
            <div>
              <label className="muted" style={{ fontSize: 12 }}>Tolerancia Euclidiana HOG 128D</label>
              <input className="input" value={faceTolerance} onChange={(e) => setFaceTolerance(e.target.value)} />
            </div>
            <button type="submit" className="btn btn-primary">Aplicar Configuración de Seguridad</button>
          </div>
        </form>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Bitácora de Auditoría (`audit_logs`)</h2>
        <table className="table">
          <thead><tr><th>ID</th><th>Actor</th><th>Acción</th><th>Objetivo</th><th>Fecha</th></tr></thead>
          <tbody>
            {logs.map((entry) => (
              <tr key={entry.id}>
                <td className="mono">{entry.id}</td>
                <td>{entry.actor_email} <span className="muted">({entry.actor_role})</span></td>
                <td><span className="badge">{entry.action}</span></td>
                <td className="mono">{entry.target_type}:{entry.target_id}</td>
                <td className="mono muted">{entry.created_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
