import React from 'react';
import { Smartphone, Server, ShieldCheck, Layers } from 'lucide-react';

export default function ArchitecturePage() {
  return (
    <div className="container">
      <div className="card" style={{ marginBottom: 18 }}>
        <span className="badge"><Layers size={13} /> Ecosistema Sincronizado Dual-Repo</span>
        <h1 style={{ margin: '10px 0 8px' }}>Arquitectura Edge-to-Hub (`android-mjpeg-camera-node` + `ai-facial-attendance-iot`)</h1>
        <p className="muted" style={{ lineHeight: 1.6 }}>
          Cada puerta utiliza un nodo Android dedicado que transmite video MJPEG y telemetría REST hacia el Hub central FastAPI/OpenCV,
          separando responsabilidades de captura Edge, reconocimiento 128D + Liveness EAR y gestión RRHH.
        </p>

        <div className="grid grid-3" style={{ marginTop: 16 }}>
          <div className="card" style={{ background: '#09101f' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
              <Smartphone size={16} color="#38bdf8" /> Nodo Edge Android v2.0
            </div>
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
              Expone <code>:8080/video</code>, <code>:8080/snapshot</code> y <code>:8080/health</code> (batería, FPS, lente).
              Envía enrolamientos en <code>Dispatchers.IO</code> con cabeceras <code>X-API-Key</code> y <code>X-Node-Id</code>.
            </p>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
              <Server size={16} color="#10b981" /> Hub FastAPI + SQLite WAL
            </div>
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
              Evalúa turnos y tolerancias de tardanza, bloquea suplantaciones EAR (<code>spoof_alerts</code>), calcula aforo en vivo y genera pre-nómina CSV.
            </p>
          </div>
          <div className="card" style={{ background: '#09101f' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 600 }}>
              <ShieldCheck size={16} color="#f59e0b" /> Vitrina Render + Privacidad
            </div>
            <p className="muted" style={{ fontSize: 13, lineHeight: 1.5 }}>
              En <code>VITE_APP_MODE=showcase</code> permite probar Kiosko, Guardia, RRHH y Admin sin webcam ni exposición de rostros reales.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
