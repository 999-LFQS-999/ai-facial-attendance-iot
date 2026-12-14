import React, { useCallback, useEffect, useState } from 'react';
import { ScanFace, ShieldAlert, CheckCircle2, Camera } from 'lucide-react';
import { APP_MODE, dataAdapter } from '../services/dataAdapter.js';

export default function PublicKioskPage() {
  const [status, setStatus] = useState({ total_inside: 0, active_nodes: 0, recent_masked_events: [] });
  const [feedback, setFeedback] = useState(null);

  const refresh = useCallback(async () => {
    const s = await dataAdapter.getKioskStatus();
    setStatus(s);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const simulate = async ({ employeeId, livenessEar, forcedTime, direction }) => {
    try {
      const res = await dataAdapter.triggerKioskPunch({
        employeeId,
        cameraNodeId: 'puerta-principal',
        livenessEar,
        forcedTime,
        direction
      });
      setFeedback(res);
      await refresh();
    } catch (err) {
      setFeedback({ accepted: false, error: err.message });
    }
  };

  return (
    <div className="container" style={{ maxWidth: 900 }}>
      <div className="card" style={{ marginBottom: 18 }}>
        <span className="badge ok"><Camera size={13} /> Terminal Pública de Puerta · /kiosko (Sin Login)</span>
        <h1 style={{ margin: '10px 0 6px' }}>Kiosko Biométrico en Vivo</h1>
        <p className="muted" style={{ fontSize: 14, margin: 0 }}>
          Pantalla dedicada junto al smartphone Android de acceso. Muestra confirmación instantánea de entrada/salida y bloqueo Anti-Spoofing EAR.
        </p>

        <div className="grid grid-2" style={{ marginTop: 16 }}>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Personas dentro del recinto</div>
            <div className="kpi-val">{status.total_inside}</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Cámaras Android Edge Online</div>
            <div className="kpi-val">{status.active_nodes}</div>
          </div>
        </div>

        {APP_MODE === 'showcase' && (
          <div style={{ marginTop: 18 }}>
            <div className="muted" style={{ fontSize: 12, marginBottom: 8 }}>Simulador interactivo de paso por puerta (Render Showcase):</div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-ok"
                onClick={() => simulate({ employeeId: 4, livenessEar: 0.31, forcedTime: '08:28:00', direction: 'IN' })}
              >
                <ScanFace size={15} /> Simular Entrada A Tiempo
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => simulate({ employeeId: 4, livenessEar: 0.28, forcedTime: '08:51:00', direction: 'IN' })}
              >
                Simular Tardanza (+21 min)
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => simulate({ employeeId: 4, livenessEar: 0.30, forcedTime: '17:45:00', direction: 'OUT' })}
              >
                Simular Salida
              </button>
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => simulate({ employeeId: 4, livenessEar: 0.11 })}
              >
                <ShieldAlert size={15} /> Simular Foto-Suplantación (EAR 0.11)
              </button>
            </div>
          </div>
        )}

        {feedback && (
          <div className={`alert ${feedback.accepted ? 'ok' : 'error'}`} style={{ marginTop: 16 }}>
            {feedback.accepted ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <CheckCircle2 size={20} />
                <div>
                  <strong>{feedback.event.direction === 'IN' ? 'ENTRADA REGISTRADA' : 'SALIDA REGISTRADA'}</strong> ·{' '}
                  {feedback.event.employee_name} ({feedback.event.status}
                  {feedback.event.late_minutes > 0 ? ` · +${feedback.event.late_minutes} min` : ''}) · Liveness EAR {feedback.event.liveness_ear}
                </div>
              </div>
            ) : (
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <ShieldAlert size={20} />
                <div>
                  <strong>ACCESO BLOQUEADO:</strong> {feedback.reason || feedback.error}
                  {feedback.spoof_blocked && ' — Alerta enviada al panel de Guardia (/guardia).'}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Últimos Movimientos en Puerta (Vista Kiosko)</h2>
        <table className="table">
          <thead><tr><th>Hora</th><th>Puerta</th><th>Sentido</th><th>Estado</th><th>Liveness EAR</th></tr></thead>
          <tbody>
            {status.recent_masked_events.map((ev, idx) => (
              <tr key={idx}>
                <td className="mono">{ev.event_time}</td>
                <td>{ev.door_zone}</td>
                <td><span className="badge">{ev.direction}</span></td>
                <td><span className={`badge ${ev.status === 'LATE' ? 'warn' : 'ok'}`}>{ev.status}</span></td>
                <td className="mono">{ev.liveness_ear}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
