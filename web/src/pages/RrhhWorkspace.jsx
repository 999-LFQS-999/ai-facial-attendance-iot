import React, { useCallback, useEffect, useState } from 'react';
import { FileSpreadsheet, Download, CheckCircle2, UserX } from 'lucide-react';
import { dataAdapter } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';
import { buildPayrollCsv } from '../core/attendanceEngine.js';

export default function RrhhWorkspace() {
  const { user } = useAuth();
  const [events, setEvents] = useState([]);
  const [payroll, setPayroll] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [shifts, setShifts] = useState([]);
  const [feedback, setFeedback] = useState('');

  const refresh = useCallback(async () => {
    const [ev, pay, emp, sh] = await Promise.all([
      dataAdapter.listAttendance(),
      dataAdapter.getPayrollReport(),
      dataAdapter.listEmployees(),
      dataAdapter.listShifts()
    ]);
    setEvents(ev);
    setPayroll(pay);
    setEmployees(emp);
    setShifts(sh);
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleJustify = async (eventId) => {
    const reason = window.prompt('Motivo de justificación de tardanza:', 'Certificado médico / comisión');
    if (!reason) return;
    await dataAdapter.justifyAttendance(eventId, 'Certificado Médico', reason, user);
    setFeedback(`Tardanza #${eventId} justificada y descontada de penalizaciones en Pre-Nómina.`);
    await refresh();
  };

  const handleRevoke = async (empId, fullName) => {
    await dataAdapter.revokeBiometrics(empId, 'Solicitud de Derecho al Olvido RRHH', user);
    setFeedback(`Consentimiento biométrico de ${fullName} revocado (plantilla facial deshabilitada).`);
    await refresh();
  };

  const exportCsv = () => {
    const csv = buildPayrollCsv(payroll);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'biogate_pre_nomina.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="container">
      <div style={{ marginBottom: 16 }}>
        <span className="badge ok"><FileSpreadsheet size={13} /> Consola RRHH / Coordinador · /rrhh</span>
        <h1 style={{ margin: '8px 0 4px' }}>Turnos, Justificaciones de Tardanza, Pre-Nómina & Derecho al Olvido</h1>
      </div>

      {feedback && <div className="alert ok">{feedback}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
          <h2 style={{ margin: 0 }}>Pre-Nómina (Minutos Trabajados, Horas Extra & Puntualidad)</h2>
          <button type="button" className="btn btn-primary" onClick={exportCsv}>
            <Download size={14} /> Exportar Pre-Nómina CSV
          </button>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table className="table">
            <thead>
              <tr><th>Código</th><th>Colaborador</th><th>Depto.</th><th>Turno</th><th>Trabajado (min)</th><th>Extras (min)</th><th>Tardanza (min)</th><th>Justif.</th><th>Puntualidad</th></tr>
            </thead>
            <tbody>
              {payroll.map((r) => (
                <tr key={r.employee_id}>
                  <td className="mono">{r.code}</td>
                  <td><strong>{r.full_name}</strong></td>
                  <td>{r.department}</td>
                  <td>{r.shift_name}</td>
                  <td className="mono">{r.worked_minutes}</td>
                  <td className="mono">{r.overtime_minutes}</td>
                  <td className="mono">{r.late_minutes}</td>
                  <td className="mono">{r.justified_count}</td>
                  <td><span className="badge ok">{r.punctuality_pct}%</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Marcaciones & Justificación de Tardanzas</h2>
          <table className="table">
            <thead><tr><th>Colaborador</th><th>Hora</th><th>Sentido</th><th>Estado</th><th>Acción</th></tr></thead>
            <tbody>
              {events.map((ev) => (
                <tr key={ev.id}>
                  <td><strong>{ev.employee_name}</strong><div className="muted" style={{ fontSize: 12 }}>{ev.door_zone}</div></td>
                  <td className="mono">{ev.event_time}</td>
                  <td>{ev.direction}</td>
                  <td>
                    <span className={`badge ${ev.status === 'LATE' ? 'warn' : 'ok'}`}>
                      {ev.status}{ev.late_minutes > 0 && ev.status === 'LATE' ? ` (+${ev.late_minutes}m)` : ''}
                    </span>
                  </td>
                  <td>
                    {ev.status === 'LATE' ? (
                      <button type="button" className="btn btn-ok" onClick={() => handleJustify(ev.id)}>
                        <CheckCircle2 size={14} /> Justificar
                      </button>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0 }}>Consentimiento Biométrico & Turnos Activos</h2>
          <div style={{ marginBottom: 12, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {shifts.map((s) => (
              <span key={s.id} className="badge">{s.name}: {s.start_time}-{s.end_time} (±{s.tolerance_min}m)</span>
            ))}
          </div>
          <table className="table">
            <thead><tr><th>Colaborador</th><th>Plantilla</th><th>Derecho al Olvido</th></tr></thead>
            <tbody>
              {employees.map((e) => (
                <tr key={e.id}>
                  <td><strong>{e.full_name}</strong><div className="mono muted">{e.code}</div></td>
                  <td><span className={`badge ${e.template_status === 'ENROLLED' ? 'ok' : 'danger'}`}>{e.template_status}</span></td>
                  <td>
                    <button
                      type="button"
                      className="btn btn-danger"
                      disabled={e.template_status === 'REVOKED'}
                      onClick={() => handleRevoke(e.id, e.full_name)}
                    >
                      <UserX size={14} /> Revocar Biometría
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
