import {
  checkLivenessEar,
  computeLiveOccupancy,
  computePayrollReport,
  evaluateShiftPunch
} from '../core/attendanceEngine.js';

export const APP_MODE = import.meta.env.VITE_APP_MODE === 'production' ? 'production' : 'showcase';
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

export const DEMO_USERS = [
  {
    id: 1,
    email: 'admin@biogate.local',
    full_name: 'Admin BioGate',
    role: 'admin',
    role_label: 'Administrador del Sistema',
    workspace: '/admin',
    description: 'Gestión RBAC, llaves X-API-Key para nodos Android, umbral EAR/128D y bitácora audit_logs.'
  },
  {
    id: 2,
    email: 'rrhh@biogate.local',
    full_name: 'Lic. Coordinación RRHH',
    role: 'rrhh',
    role_label: 'RRHH / Coordinador',
    workspace: '/rrhh',
    description: 'Turnos y tolerancias, justificación de tardanzas, Pre-Nómina CSV y Derecho al Olvido biométrico.'
  },
  {
    id: 3,
    email: 'guardia@biogate.local',
    full_name: 'Tec. Guardia de Puerta',
    role: 'operador',
    role_label: 'Operador / Guardia',
    workspace: '/guardia',
    description: 'Telemetría Edge Android (/health: batería/FPS), Aforo en vivo / Evacuación y alertas Anti-Spoofing EAR.'
  }
];

function createSeededState() {
  const today = new Date().toISOString().slice(0, 10);
  const shifts = [
    { id: 1, name: 'Turno Mañana', start_time: '08:30', end_time: '17:30', tolerance_min: 10, overtime_after_min: 480 },
    { id: 2, name: 'Turno Administrativo', start_time: '08:00', end_time: '16:30', tolerance_min: 15, overtime_after_min: 480 },
    { id: 3, name: 'Turno Nocturno', start_time: '22:00', end_time: '06:00', tolerance_min: 10, overtime_after_min: 480 }
  ];

  const employees = [
    { id: 1, code: 'EMP-101', full_name: 'Dra. Elena Vargas', department: 'Ingeniería', shift_id: 1, shift_name: 'Turno Mañana', is_active: true, biometric_consent_signed: true, template_status: 'ENROLLED' },
    { id: 2, code: 'EMP-102', full_name: 'Ing. Carlos Mendoza', department: 'Infraestructura', shift_id: 1, shift_name: 'Turno Mañana', is_active: true, biometric_consent_signed: true, template_status: 'ENROLLED' },
    { id: 3, code: 'EMP-103', full_name: 'Lic. Valeria Rojas', department: 'Finanzas', shift_id: 2, shift_name: 'Turno Administrativo', is_active: true, biometric_consent_signed: true, template_status: 'ENROLLED' },
    { id: 4, code: 'EMP-104', full_name: 'Tec. Diego Salazar', department: 'Laboratorio IoT', shift_id: 1, shift_name: 'Turno Mañana', is_active: true, biometric_consent_signed: true, template_status: 'ENROLLED' }
  ];

  const events = [
    {
      id: 1,
      employee_id: 1,
      employee_name: 'Dra. Elena Vargas',
      department: 'Ingeniería',
      camera_node_id: 'puerta-principal',
      door_zone: 'Hall Central',
      direction: 'IN',
      status: 'ON_TIME',
      late_minutes: 0,
      liveness_ear: 0.31,
      confidence: 0.96,
      event_date: today,
      event_time: '08:26:12'
    },
    {
      id: 2,
      employee_id: 2,
      employee_name: 'Ing. Carlos Mendoza',
      department: 'Infraestructura',
      camera_node_id: 'puerta-principal',
      door_zone: 'Hall Central',
      direction: 'IN',
      status: 'LATE',
      late_minutes: 24,
      liveness_ear: 0.29,
      confidence: 0.93,
      event_date: today,
      event_time: '08:54:05'
    },
    {
      id: 3,
      employee_id: 3,
      employee_name: 'Lic. Valeria Rojas',
      department: 'Finanzas',
      camera_node_id: 'lab-vision-02',
      door_zone: 'Ala Administrativa',
      direction: 'IN',
      status: 'ON_TIME',
      late_minutes: 0,
      liveness_ear: 0.33,
      confidence: 0.95,
      event_date: today,
      event_time: '08:05:00'
    },
    {
      id: 4,
      employee_id: 3,
      employee_name: 'Lic. Valeria Rojas',
      department: 'Finanzas',
      camera_node_id: 'lab-vision-02',
      door_zone: 'Ala Administrativa',
      direction: 'OUT',
      status: 'ON_TIME',
      late_minutes: 0,
      liveness_ear: 0.32,
      confidence: 0.95,
      event_date: today,
      event_time: '17:15:00'
    }
  ];

  return {
    today,
    shifts,
    employees,
    events,
    users: DEMO_USERS.map((u) => ({ ...u, is_active: true })),
    nodes: [
      { node_id: 'puerta-principal', label: 'Android Motorola Edge 40', door_zone: 'Hall Central', stream_url: 'http://192.168.1.41:8080/video', health_url: 'http://192.168.1.41:8080/health', status: 'ONLINE', battery_pct: 92, fps: 15.0, lens_facing: 'front' },
      { node_id: 'lab-vision-02', label: 'Android Xiaomi Note 12', door_zone: 'Ala Administrativa', stream_url: 'http://192.168.1.42:8080/video', health_url: 'http://192.168.1.42:8080/health', status: 'ONLINE', battery_pct: 78, fps: 14.8, lens_facing: 'back' },
      { node_id: 'almacen-norte', label: 'Android Samsung A54', door_zone: 'Almacén Norte', stream_url: 'http://192.168.1.43:8080/video', health_url: 'http://192.168.1.43:8080/health', status: 'DEGRADED', battery_pct: 19, fps: 11.2, lens_facing: 'back' }
    ],
    spoofAlerts: [
      {
        id: 1,
        camera_node_id: 'puerta-principal',
        door_zone: 'Hall Central',
        suspected_name: 'Ing. Carlos Mendoza',
        ear_score: 0.11,
        ear_threshold: 0.21,
        confidence: 0.88,
        status: 'OPEN',
        created_at: `${today}T08:19:40Z`
      }
    ],
    auditLogs: [
      { id: 2, actor_email: 'puerta-principal', actor_role: 'system', action: 'SPOOF_BLOCKED', target_type: 'spoof_alert', target_id: '1', details: { ear_score: 0.11 }, created_at: `${today}T08:19:40Z` },
      { id: 1, actor_email: 'admin@biogate.local', actor_role: 'admin', action: 'NODE_REGISTERED', target_type: 'camera_node', target_id: 'puerta-principal', details: {}, created_at: `${today}T07:50:00Z` }
    ]
  };
}

class DemoAdapter {
  constructor() {
    this.state = createSeededState();
  }

  _audit(actor, action, targetType, targetId, details = {}) {
    this.state.auditLogs.unshift({
      id: (this.state.auditLogs[0]?.id || 0) + 1,
      actor_email: actor?.email || 'kiosk@biogate.local',
      actor_role: actor?.role || 'system',
      action,
      target_type: targetType,
      target_id: String(targetId),
      details,
      created_at: new Date().toISOString()
    });
  }

  async loginWithDemoRole(role) {
    const user = DEMO_USERS.find((u) => u.role === role) || DEMO_USERS[0];
    return { access_token: `demo.${user.role}.token`, user };
  }

  async getKioskStatus() {
    const occ = computeLiveOccupancy(this.state.events, this.state.today);
    return {
      total_inside: occ.total_inside,
      active_nodes: this.state.nodes.filter((n) => n.status === 'ONLINE').length,
      recent_masked_events: [...this.state.events].reverse().slice(0, 4)
    };
  }

  async triggerKioskPunch({ employeeId, cameraNodeId = 'puerta-principal', livenessEar = 0.31, forcedTime = null, direction = null }) {
    const emp = this.state.employees.find((e) => e.id === Number(employeeId));
    if (!emp) throw new Error('Empleado no encontrado');
    if (!emp.biometric_consent_signed || emp.template_status === 'REVOKED') {
      throw new Error('Empleado revocado por Derecho al Olvido: fichaje biométrico bloqueado.');
    }

    const node = this.state.nodes.find((n) => n.node_id === cameraNodeId) || this.state.nodes[0];
    const earCheck = checkLivenessEar(livenessEar, 0.21);
    if (!earCheck.passed) {
      const alert = {
        id: (this.state.spoofAlerts[0]?.id || 0) + 1,
        camera_node_id: node.node_id,
        door_zone: node.door_zone,
        suspected_name: emp.full_name,
        ear_score: earCheck.ear_score,
        ear_threshold: 0.21,
        confidence: 0.91,
        status: 'OPEN',
        created_at: new Date().toISOString()
      };
      this.state.spoofAlerts.unshift(alert);
      this._audit({ email: node.node_id, role: 'system' }, 'SPOOF_BLOCKED', 'spoof_alert', alert.id, { ear_score: earCheck.ear_score });
      return { accepted: false, spoof_blocked: true, reason: 'Liveness EAR < 0.21: posible fotografía o pantalla', alert };
    }

    const shift = this.state.shifts.find((s) => s.id === emp.shift_id);
    const todayEvents = this.state.events.filter((e) => e.employee_id === emp.id && e.event_date === this.state.today);
    const lastEv = todayEvents[todayEvents.length - 1];
    const resolvedDir = direction || (lastEv?.direction === 'IN' ? 'OUT' : 'IN');
    const eventTime = forcedTime || new Date().toTimeString().slice(0, 8);
    const evalRes = evaluateShiftPunch({ direction: resolvedDir, eventTime, shift });

    const newEv = {
      id: Math.max(0, ...this.state.events.map((e) => e.id)) + 1,
      employee_id: emp.id,
      employee_name: emp.full_name,
      department: emp.department,
      camera_node_id: node.node_id,
      door_zone: node.door_zone,
      direction: resolvedDir,
      status: evalRes.status,
      late_minutes: evalRes.late_minutes,
      liveness_ear: earCheck.ear_score,
      confidence: 0.95,
      event_date: this.state.today,
      event_time: eventTime
    };
    this.state.events.push(newEv);
    return { accepted: true, spoof_blocked: false, event: newEv };
  }

  async getOccupancy() {
    return computeLiveOccupancy(this.state.events, this.state.today);
  }

  async listNodes() {
    return structuredClone(this.state.nodes);
  }

  async listSpoofAlerts() {
    return structuredClone(this.state.spoofAlerts);
  }

  async reviewSpoofAlert(alertId, note, actor) {
    const alert = this.state.spoofAlerts.find((a) => a.id === alertId);
    if (!alert) throw new Error('Alerta no encontrada');
    alert.status = 'REVIEWED';
    alert.reviewed_by = actor.email;
    alert.review_note = note;
    this._audit(actor, 'SPOOF_ALERT_REVIEWED', 'spoof_alert', alertId, { note });
    return structuredClone(alert);
  }

  async listEmployees() {
    return structuredClone(this.state.employees);
  }

  async createEmployee(payload, actor) {
    if (!payload.biometric_consent_signed) {
      throw new Error('Consentimiento biométrico firmado obligatorio para enrolar rostro.');
    }
    const shift = this.state.shifts.find((s) => s.id === Number(payload.shift_id)) || this.state.shifts[0];
    const emp = {
      id: Math.max(0, ...this.state.employees.map((e) => e.id)) + 1,
      code: payload.code.trim().toUpperCase(),
      full_name: payload.full_name.trim(),
      department: payload.department.trim(),
      shift_id: shift.id,
      shift_name: shift.name,
      is_active: true,
      biometric_consent_signed: true,
      template_status: 'ENROLLED'
    };
    this.state.employees.push(emp);
    this._audit(actor, 'EMPLOYEE_ENROLLED', 'employee', emp.id, { code: emp.code });
    return emp;
  }

  async revokeBiometrics(employeeId, reason, actor) {
    const emp = this.state.employees.find((e) => e.id === Number(employeeId));
    if (!emp) throw new Error('Empleado no encontrado');
    emp.biometric_consent_signed = false;
    emp.template_status = 'REVOKED';
    this._audit(actor, 'BIOMETRIC_CONSENT_REVOKED', 'employee', emp.id, { reason });
    return structuredClone(emp);
  }

  async listShifts() {
    return structuredClone(this.state.shifts);
  }

  async listAttendance() {
    return [...this.state.events].reverse();
  }

  async justifyAttendance(eventId, category, reason, actor) {
    const ev = this.state.events.find((e) => e.id === Number(eventId));
    if (!ev) throw new Error('Evento no encontrado');
    ev.status = 'JUSTIFIED';
    ev.justification_category = category;
    ev.justification_reason = reason;
    ev.justified_by = actor.email;
    this._audit(actor, 'ATTENDANCE_JUSTIFIED', 'attendance_event', eventId, { category, reason });
    return structuredClone(ev);
  }

  async getPayrollReport() {
    return computePayrollReport(this.state.employees, this.state.shifts, this.state.events);
  }

  async listUsers() {
    return structuredClone(this.state.users);
  }

  async listAuditLogs() {
    return structuredClone(this.state.auditLogs);
  }
}

class ApiAdapter {
  constructor() {
    this.token = null;
  }

  setToken(token) {
    this.token = token;
  }

  async _fetch(path, options = {}) {
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (this.token) headers.Authorization = `Bearer ${this.token}`;
    const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Error HTTP ${res.status}`);
    return data;
  }

  async loginCredentials(email, password) {
    const data = await this._fetch('/api/v2/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });
    this.setToken(data.access_token);
    return data;
  }

  async getKioskStatus() {
    return this._fetch('/api/v2/kiosk/status');
  }

  async triggerKioskPunch({ employeeId, cameraNodeId = 'puerta-principal', livenessEar = 0.31, direction = null }) {
    return this._fetch('/api/v2/kiosk/punch', {
      method: 'POST',
      body: JSON.stringify({
        employee_id: Number(employeeId),
        camera_node_id: cameraNodeId,
        liveness_ear: livenessEar,
        direction
      })
    });
  }

  async getOccupancy() {
    return this._fetch('/api/v2/occupancy');
  }

  async listNodes() {
    const d = await this._fetch('/api/v2/nodes');
    return d.nodes || [];
  }

  async listSpoofAlerts() {
    const d = await this._fetch('/api/v2/spoof-alerts');
    return d.alerts || [];
  }

  async reviewSpoofAlert(alertId, note) {
    return this._fetch(`/api/v2/spoof-alerts/${alertId}/review`, {
      method: 'POST',
      body: JSON.stringify({ note })
    });
  }

  async listEmployees() {
    const d = await this._fetch('/api/v2/employees');
    return d.employees || [];
  }

  async createEmployee(payload) {
    return this._fetch('/api/v2/employees', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
  }

  async revokeBiometrics(employeeId, reason) {
    return this._fetch(`/api/v2/employees/${employeeId}/revoke-biometrics`, {
      method: 'POST',
      body: JSON.stringify({ reason })
    });
  }

  async listShifts() {
    const d = await this._fetch('/api/v2/shifts');
    return d.shifts || [];
  }

  async listAttendance() {
    const d = await this._fetch('/api/v2/attendance');
    return d.events || [];
  }

  async justifyAttendance(eventId, category, reason) {
    return this._fetch(`/api/v2/attendance/${eventId}/justify`, {
      method: 'POST',
      body: JSON.stringify({ category, reason })
    });
  }

  async getPayrollReport() {
    const d = await this._fetch('/api/v2/reports/payroll');
    return d.rows || [];
  }

  async listUsers() {
    const d = await this._fetch('/api/v2/admin/users');
    return d.users || [];
  }

  async listAuditLogs() {
    const d = await this._fetch('/api/v2/admin/audit-logs');
    return d.entries || [];
  }
}

export const dataAdapter = APP_MODE === 'production' ? new ApiAdapter() : new DemoAdapter();
