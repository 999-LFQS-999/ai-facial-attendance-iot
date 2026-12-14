import React, { useCallback, useEffect, useState } from 'react';
import { Smartphone, ShieldAlert, Users, Download, UserPlus } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';
import { buildEvacuationHtml } from '../core/attendanceEngine.js';

export default function GuardiaWorkspace() {
  const { user } = useAuth();
  const [nodes, setNodes] = useState([]);
  const [occupancy, setOccupancy] = useState({ date: '', total_inside: 0, by_zone: {}, roster: [] });
  const [alerts, setAlerts] = useState([]);
  const [shifts, setShifts] = useState([]);
  const [code, setCode] = useState('EMP-105');
  const [fullName, setFullName] = useState('');
  const [department, setDepartment] = useState('Operaciones');
  const [consentSigned, setConsentSigned] = useState(true);
  const [feedback, setFeedback] = useState('');
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    const [n, o, a, sh] = await Promise.all([
      dataAdapter.listNodes(),
      dataAdapter.getOccupancy(),
      dataAdapter.listSpoofAlerts(),
      dataAdapter.listShifts()
    ]);
    setNodes(n);
    setOccupancy(o);
    setAlerts(a);
    setShifts(sh);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleReviewAlert = async (alertId) => {
    await dataAdapter.reviewSpoofAlert(alertId, 'Inspección visual de guardia completada.', user);
    setFeedback(`Alerta Anti-Spoofing #${alertId} marcada como REVIEWED.`);
    await refresh();
  };

  const handleEnroll = async (e) => {
    e.preventDefault();
    setError('');
    setFeedback('');
    try {
      await dataAdapter.createEmployee(
        {
          code,
          full_name: fullName,
          department,
          shift_id: shifts[0]?.id || 1,
          biometric_consent_signed: consentSigned
        },
        user
      );
      setFullName('');
      setFeedback('Colaborador enrolado con consentimiento biométrico firmado.');
      await refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  const downloadEvacuation = () => {
    const html = buildEvacuationHtml(occupancy);
    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `evacuacion_${occupancy.date}.html`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="container">
      <div style={{ marginBottom: 16 }}>
        <span className="badge"><Smartphone size={13} /> Consola Operador / Guardia · /guardia</span>
        <h1 style={{ margin: '8px 0 4px' }}>Telemetría Android Edge, Aforo en Vivo & Anti-Spoofing</h1>
      </div>

      {feedback && <div className="alert ok">{feedback}</div>}
      {error && <div className="alert error">{error}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <h2 style={{ marginTop: 0 }}>Nodos Cámara Android (`/health` & `/video`)</h2>
        <div style={{ overflowX: 'auto' }}>
          <table className="table">
            <thead><tr><th>Nodo / Puerta</th><th>Stream URL</th><th>Lente</th><th>Batería</th><th>FPS</th><th>Estado</th></tr></thead>
            <tbody>
              {nodes.map((n) => (
                <tr key={n.node_id}>
                  <td><strong>{n.door_zone}</strong><div className="mono muted">{n.node_id} · {n.label}</div></td>
                  <td className="mono">{n.stream_url}</td>
                  <td>{n.lens_facing}</td>
                  <td><span className={`badge ${n.battery_pct < 25 ? 'warn' : 'ok'}`}>{n.battery_pct}%</span></td>
                  <td className="mono">{n.fps} FPS</td>
                  <td><span className={`badge ${n.status === 'ONLINE' ? 'ok' : 'warn'}`}>{n.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
            <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
              <Users size={18} color="#10b981" /> Quién Está Dentro Ahora ({occupancy.total_inside})
            </h2>
            <button type="button" className="btn btn-primary" onClick={downloadEvacuation}>
              <Download size={14} /> Lista Evacuación
            </button>
          </div>
          <table className="table">
            <thead><tr><th>Nombre</th><th>Depto.</th><th>Puerta</th><th>Hora Entrada</th></tr></thead>
            <tbody>
              {occupancy.roster.map((p) => (
                <tr key={p.employee_id}>
                  <td><strong>{p.employee_name}</strong></td>
                  <td>{p.department}</td>
                  <td>{p.door_zone}</td>
                  <td className="mono">{p.entered_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <ShieldAlert size={18} color="#ef4444" /> Alertas Anti-Spoofing EAR
          </h2>
          <table className="table">
            <thead><tr><th>Sospechoso / Puerta</th><th>EAR</th><th>Estado</th><th>Acción</th></tr></thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={a.id}>
                  <td><strong>{a.suspected_name}</strong><div className="muted" style={{ fontSize: 12 }}>{a.door_zone} ({a.camera_node_id})</div></td>
                  <td className="mono">{a.ear_score} / {a.ear_threshold}</td>
                  <td><span className={`badge ${a.status === 'OPEN' ? 'danger' : 'ok'}`}>{a.status}</span></td>
                  <td>
                    <button type="button" className="btn" disabled={a.status === 'REVIEWED'} onClick={() => handleReviewAlert(a.id)}>
                      Revisar
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
          <UserPlus size={18} color="#38bdf8" /> Enrolamiento Biométrico con Consentimiento Obligatorio
        </h2>
        <form onSubmit={handleEnroll} className="grid grid-4" style={{ alignItems: 'end' }}>
          <input className="input" placeholder="Código (EMP-105)" value={code} onChange={(e) => setCode(e.target.value)} required />
          <input className="input" placeholder="Nombre completo" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
          <input className="input" placeholder="Departamento" value={department} onChange={(e) => setDepartment(e.target.value)} required />
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13 }}>
            <input type="checkbox" checked={consentSigned} onChange={(e) => setConsentSigned(e.target.checked)} />
            Consentimiento biométrico firmado
          </label>
          <button type="submit" className="btn btn-primary">Registrar & Habilitar Puerta</button>
        </form>
      </div>
    </div>
  );
}
