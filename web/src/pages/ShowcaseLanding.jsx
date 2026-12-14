import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ScanFace, ShieldCheck, Smartphone, Users, FileSpreadsheet, Settings2, ArrowRight } from 'lucide-react';
import { DEMO_USERS } from '../services/dataAdapter.js';
import { useAuth } from '../context/authState.js';

const ICONS = {
  admin: Settings2,
  rrhh: FileSpreadsheet,
  operador: Smartphone
};

export default function ShowcaseLanding() {
  const { mode, loginWithRole } = useAuth();
  const navigate = useNavigate();

  const openRole = async (role, workspace) => {
    await loginWithRole(role);
    navigate(workspace);
  };

  return (
    <div className="container">
      <section className="card" style={{ padding: 28, marginBottom: 20 }}>
        <span className="badge">
          <ScanFace size={13} /> Ecosistema Edge-to-Hub · 128D + Liveness EAR + Android MJPEG Node
        </span>
        <h1 style={{ fontSize: 34, margin: '8px 0 10px', lineHeight: 1.15 }}>
          BioGate IoT Attendance v2.0
        </h1>
        <p className="muted" style={{ fontSize: 16, maxWidth: 840, lineHeight: 1.6 }}>
          Control biométrico multi-puerta que conecta smartphones Android dedicados (<code>android-mjpeg-camera-node</code> v2.0)
          con un Hub central RBAC de asistencia, turnos, anti-suplantación ocular (EAR), aforo de evacuación en vivo,
          pre-nómina exportable y consentimiento biométrico con Derecho al Olvido.
        </p>

        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 18 }}>
          <Link to="/kiosko" className="btn btn-primary">
            <ShieldCheck size={16} /> Abrir Kiosko de Puerta (/kiosko)
          </Link>
          <Link to="/arquitectura" className="btn">
            <Smartphone size={16} /> Ver Arquitectura Edge Android + Hub
          </Link>
        </div>

        <div className="grid grid-4" style={{ marginTop: 22 }}>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Anti-Spoofing Ocular</div>
            <div className="kpi-val">EAR Gate</div>
            <div className="muted" style={{ fontSize: 12 }}>Bloquea fotos y registra alerta</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Seguridad Industrial</div>
            <div className="kpi-val">Aforo Vivo</div>
            <div className="muted" style={{ fontSize: 12 }}>Lista de evacuación imprimible</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Nómina & Turnos</div>
            <div className="kpi-val">Pre-Nómina</div>
            <div className="muted" style={{ fontSize: 12 }}>Justificaciones + Horas Extra CSV</div>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div className="muted" style={{ fontSize: 12 }}>Privacidad Biométrica</div>
            <div className="kpi-val">Olvido v2</div>
            <div className="muted" style={{ fontSize: 12 }}>Consentimiento + revocación</div>
          </div>
        </div>
      </section>

      <h2 style={{ margin: '24px 0 12px' }}>
        {mode === 'showcase' ? 'Consolas Desacopladas por Rol (Acceso en 1 Clic)' : 'Consolas del Ecosistema'}
      </h2>
      <div className="grid grid-3">
        {DEMO_USERS.map((u) => {
          const Icon = ICONS[u.role] || Users;
          return (
            <div key={u.role} className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 12 }}>
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                  <span className="badge"><Icon size={13} /> {u.role_label}</span>
                  <span className="mono muted">{u.workspace}</span>
                </div>
                <p className="muted" style={{ fontSize: 14, lineHeight: 1.5, margin: '8px 0 0' }}>
                  {u.description}
                </p>
              </div>
              {mode === 'showcase' ? (
                <button type="button" className="btn btn-primary" onClick={() => openRole(u.role, u.workspace)}>
                  Entrar como {u.role_label} <ArrowRight size={14} />
                </button>
              ) : (
                <Link to="/login" className="btn btn-primary">
                  Iniciar Sesión <ArrowRight size={14} />
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
