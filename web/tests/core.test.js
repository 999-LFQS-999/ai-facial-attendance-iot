import test from 'node:test';
import assert from 'node:assert/strict';

import {
  buildEvacuationHtml,
  buildPayrollCsv,
  checkLivenessEar,
  computeLiveOccupancy,
  computePayrollReport,
  evaluateShiftPunch
} from '../src/core/attendanceEngine.js';

test('Shift tardiness, EAR anti-spoofing and live occupancy rules work accurately', () => {
  const shift = { id: 1, name: 'Mañana', start_time: '08:30', end_time: '17:30', tolerance_min: 10, overtime_after_min: 480 };

  assert.deepEqual(evaluateShiftPunch({ direction: 'IN', eventTime: '08:39:00', shift }), {
    status: 'ON_TIME',
    late_minutes: 0
  });
  assert.deepEqual(evaluateShiftPunch({ direction: 'IN', eventTime: '08:52:00', shift }), {
    status: 'LATE',
    late_minutes: 22
  });

  assert.equal(checkLivenessEar(0.11, 0.21).passed, false);
  assert.equal(checkLivenessEar(0.31, 0.21).passed, true);

  const events = [
    { id: 1, employee_id: 1, employee_name: 'Elena', department: 'IT', door_zone: 'Hall', camera_node_id: 'cam-1', direction: 'IN', status: 'ON_TIME', event_date: '2026-12-13', event_time: '08:25:00' },
    { id: 2, employee_id: 2, employee_name: 'Carlos', department: 'Ops', door_zone: 'Lab', camera_node_id: 'cam-2', direction: 'IN', status: 'ON_TIME', event_date: '2026-12-13', event_time: '08:30:00' },
    { id: 3, employee_id: 2, employee_name: 'Carlos', department: 'Ops', door_zone: 'Lab', camera_node_id: 'cam-2', direction: 'OUT', status: 'ON_TIME', event_date: '2026-12-13', event_time: '12:00:00' }
  ];

  const occ = computeLiveOccupancy(events, '2026-12-13');
  assert.equal(occ.total_inside, 1);
  assert.equal(occ.roster[0].employee_name, 'Elena');
  assert.match(buildEvacuationHtml(occ), /Lista de Evacuación/);
});

test('Pre-payroll excludes JUSTIFIED tardiness and calculates overtime + CSV', () => {
  const employees = [{ id: 1, code: 'EMP-01', full_name: 'Elena Vargas', department: 'Ingeniería', shift_id: 1 }];
  const shifts = [{ id: 1, name: 'Mañana', start_time: '08:30', end_time: '17:30', tolerance_min: 10, overtime_after_min: 480 }];
  const events = [
    { id: 1, employee_id: 1, direction: 'IN', status: 'JUSTIFIED', late_minutes: 22, event_date: '2026-12-13', event_time: '08:52:00' },
    { id: 2, employee_id: 1, direction: 'OUT', status: 'ON_TIME', late_minutes: 0, event_date: '2026-12-13', event_time: '18:02:00' }
  ];

  const rows = computePayrollReport(employees, shifts, events);
  assert.equal(rows[0].worked_minutes, 550);
  assert.equal(rows[0].overtime_minutes, 70);
  assert.equal(rows[0].late_minutes, 0);
  assert.equal(rows[0].justified_count, 1);
  assert.match(buildPayrollCsv(rows), /EMP-01,"Elena Vargas"/);
});
