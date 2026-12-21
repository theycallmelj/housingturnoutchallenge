// Tests for the live-model adapter behind the interface.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createScenario, policyIds, runLiveSimulation, searchLivePackages, setLive } from '../src/demoEngine.ts';

const reform = (id: string, low: number, central: number, high: number, done: number, note?: string) =>
  ({ id, low, central, high, completed: { central: done }, details: { zoning: note ? { note } : null } });
setLive({
  state: { abbr: 'VT', name: 'Vermont' },
  baseline: { low: 8900, central: 9760, high: 12880 },
  scenarios: [reform('adu', 60, 321, 1670, 241, 'Zoning note'), reform('missing_middle', 30, 200, 990, 100), reform('tod', 0, 0, 0, 0), reform('parking', 0, 80, 310, 49)],
});

test('the fee card is hidden; four reforms remain', () => {
  assert.deepEqual(policyIds, ['adu', 'middle', 'transit', 'parking']);
});

test('one reform shows its own benchmark result and zoning note', () => {
  const s = createScenario('Vermont');
  s.adu.enabled = true;
  const r = runLiveSimulation(s);
  assert.equal(r.baseline, 9760);
  assert.equal(r.incremental, 320);
  assert.equal(r.permitted, 10080);
  assert.equal(r.capacity, 240); // homes completed by 2030
  assert.deepEqual(r.range, [60, 1670]);
  assert.ok(r.notes.includes('Zoning note'));
});

test('a package adds reforms and says the total overstates it', () => {
  const s = createScenario('Vermont');
  s.adu.enabled = true; s.parking.enabled = true;
  const r = runLiveSimulation(s);
  assert.equal(r.incremental, 400);
  assert.ok(r.notes.some((n) => n.includes('overstates')));
});

test('custom settings are flagged as not modeled', () => {
  const s = createScenario('Vermont');
  s.mode = 'custom'; s.middle.enabled = true; s.middle.units = 4;
  assert.ok(runLiveSimulation(s).notes.some((n) => n.includes("aren't modeled")));
});

test('a state without results yet shows loading, not numbers', () => {
  const r = runLiveSimulation(createScenario('Washington'));
  assert.equal(r.incremental, 0);
  assert.ok(r.notes[0].startsWith('Loading'));
});

test('goal search uses the live results', () => {
  const rows = searchLivePackages(createScenario('Vermont'), 400, 'permitted', 'fewer');
  assert.ok(rows.length > 0 && rows.every((r) => r.result.incremental >= 400 && r.switches <= 2));
});
