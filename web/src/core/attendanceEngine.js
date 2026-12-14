/**
 * Motor puro JS de BioGate IoT Attendance v2.0:
 * - Evaluación de turnos y tardanzas (ON_TIME / LATE)
 * - Gate Anti-Spoofing EAR (Eye Aspect Ratio)
 * - Cálculo de Aforo en Vivo / Lista de Evacuación
 * - Pre-Nómina (minutos trabajados, horas extra y puntualidad) + Exportadores CSV/HTML
 */

export function parseHhmmToMinutes(hhmm) {
  const [h, m] = String(hhmm || '00:00').split(':').map((x) => Number(x) || 0);
  return h * 60 + m;
}

export function evaluateShiftPunch({ direction = 'IN', eventTime = '08:30:00', shift }) {
  if (direction !== 'IN' || !shift) {
    return { status: 'ON_TIME', late_minutes: 0 };
  }
  const punchMin = parseHhmmToMinutes(String(eventTime).slice(0, 5));
  const startMin = parseHhmmToMinutes(shift.start_time);
  const tolerance = Number(shift.tolerance_min || 0);
  if (punchMin > startMin + tolerance) {
    return { status: 'LATE', late_minutes: punchMin - startMin };
  }
  return { status: 'ON_TIME', late_minutes: 0 };
}

export function checkLivenessEar(earScore, threshold = 0.21) {
  const score = Number(earScore || 0);
  const thresh = Number(threshold || 0.21);
  return {
    passed: score >= thresh,
    ear_score: Number(score.toFixed(3)),
    ear_threshold: thresh
  };
}

export function computeLiveOccupancy(events = [], targetDate = null) {
  const day = targetDate || new Date().toISOString().slice(0, 10);
  const dayEvents = (events || [])
    .filter((e) => e.event_date === day)
    .sort((a, b) => String(a.event_time).localeCompare(String(b.event_time)) || (a.id - b.id));

  const latestByEmp = new Map();
  for (const ev of dayEvents) {
    latestByEmp.set(ev.employee_id, ev);
  }

  const roster = [];
  const by_zone = {};
  for (const ev of latestByEmp.values()) {
    if (ev.direction === 'IN') {
      roster.push({
        employee_id: ev.employee_id,
        employee_name: ev.employee_name,
        department: ev.department,
        door_zone: ev.door_zone,
        camera_node_id: ev.camera_node_id,
        entered_at: ev.event_time,
        status: ev.status
      });
      by_zone[ev.door_zone] = (by_zone[ev.door_zone] || 0) + 1;
    }
  }

  return { date: day, total_inside: roster.length, by_zone, roster };
}

export function computePayrollReport(employees = [], shifts = [], events = []) {
  const shiftMap = new Map((shifts || []).map((s) => [s.id, s]));

  return (employees || []).map((emp) => {
    const shift = shiftMap.get(emp.shift_id) || {};
    const overtimeAfter = Number(shift.overtime_after_min || 480);
    const empEvents = (events || [])
      .filter((e) => e.employee_id === emp.id)
      .sort((a, b) => String(a.event_date).localeCompare(String(b.event_date)) || String(a.event_time).localeCompare(String(b.event_time)));

    const byDay = new Map();
    for (const ev of empEvents) {
      if (!byDay.has(ev.event_date)) byDay.set(ev.event_date, []);
      byDay.get(ev.event_date).push(ev);
    }

    let worked_minutes = 0;
    let overtime_minutes = 0;
    let late_minutes = 0;
    let justified_count = 0;
    let totalIn = 0;
    let cleanIn = 0;

    for (const dayEvs of byDay.values()) {
      let openInMin = null;
      let dayWorked = 0;
      for (const ev of dayEvs) {
        const evMin = parseHhmmToMinutes(String(ev.event_time).slice(0, 5));
        if (ev.direction === 'IN') {
          totalIn += 1;
          if (ev.status === 'LATE') {
            late_minutes += Number(ev.late_minutes || 0);
          } else if (ev.status === 'JUSTIFIED') {
            justified_count += 1;
            cleanIn += 1;
          } else {
            cleanIn += 1;
          }
          if (openInMin === null) openInMin = evMin;
        } else if (ev.direction === 'OUT' && openInMin !== null) {
          dayWorked += Math.max(0, evMin - openInMin);
          openInMin = null;
        }
      }
      worked_minutes += dayWorked;
      if (dayWorked > overtimeAfter) {
        overtime_minutes += dayWorked - overtimeAfter;
      }
    }

    const punctuality_pct = totalIn ? Number(((cleanIn / totalIn) * 100).toFixed(1)) : 100.0;

    return {
      employee_id: emp.id,
      code: emp.code,
      full_name: emp.full_name,
      department: emp.department,
      shift_name: shift.name || emp.shift_name || 'Turno Base',
      days_present: byDay.size,
      worked_minutes,
      overtime_minutes,
      late_minutes,
      justified_count,
      punctuality_pct
    };
  });
}

export function buildPayrollCsv(rows = []) {
  const header = 'code,full_name,department,shift_name,days_present,worked_minutes,overtime_minutes,late_minutes,justified_count,punctuality_pct';
  const body = (rows || []).map((r) =>
    [
      r.code,
      `"${String(r.full_name || '').replace(/"/g, '""')}"`,
      `"${String(r.department || '').replace(/"/g, '""')}"`,
      `"${String(r.shift_name || '').replace(/"/g, '""')}"`,
      r.days_present,
      r.worked_minutes,
      r.overtime_minutes,
      r.late_minutes,
      r.justified_count,
      r.punctuality_pct
    ].join(',')
  );
  return [header, ...body].join('\n');
}

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

export function buildEvacuationHtml(occupancy) {
  const rows = (occupancy?.roster || [])
    .map(
      (p) => `
      <tr>
        <td>${escapeHtml(p.employee_name)}</td>
        <td>${escapeHtml(p.department)}</td>
        <td>${escapeHtml(p.door_zone)}</td>
        <td>${escapeHtml(p.entered_at)}</td>
        <td>[ ] Presente en Punto de Reunión</td>
      </tr>`
    )
    .join('');

  return `<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Lista de Evacuación en Vivo · BioGate IoT</title>
  <style>
    body { font-family: system-ui, sans-serif; color: #0f172a; max-width: 860px; margin: 28px auto; padding: 0 18px; }
    table { width: 100%; border-collapse: collapse; margin-top: 16px; font-size: 14px; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
    th { background: #f1f5f9; }
  </style>
</head>
<body>
  <h1>BioGate IoT Attendance v2.0 · Lista de Evacuación / Aforo Activo</h1>
  <p><strong>Fecha:</strong> ${escapeHtml(occupancy?.date)} &nbsp;|&nbsp; <strong>Total Personas Dentro:</strong> ${Number(occupancy?.total_inside || 0)}</p>
  <table>
    <thead><tr><th>Colaborador</th><th>Departamento</th><th>Puerta de Ingreso</th><th>Hora Entrada</th><th>Verificación</th></tr></thead>
    <tbody>${rows || '<tr><td colspan="5">Sin personal dentro del recinto.</td></tr>'}</tbody>
  </table>
</body>
</html>`;
}
