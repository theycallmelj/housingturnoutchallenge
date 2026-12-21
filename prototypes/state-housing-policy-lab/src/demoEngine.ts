/** The engine behind the interface: the live model (runLiveSimulation). runDemoSimulation is the original fictional fixture, kept for its tests. */
import { createScenario, policyIds } from './scenario.ts';
import type { Scenario, DemoResult, Objective, Constraint, SearchPackage, PolicyId } from './scenario.ts';
import { DEMO_FIXTURES as FIX } from './demoFixtures.ts';
export * from './scenario.ts';
export * from './demoFixtures.ts';
export * from './demoAssistant.ts';
/** Arbitrary additive fixtures with explicit overlap/complementarity, rounded deterministically. */
export function runDemoSimulation(s: Scenario): DemoResult {
  const a = s.adu.enabled ? FIX.increment.adu * (s.adu.allowance === 'two' ? FIX.custom.twoAdus : 1) * (s.adu.geography === 'residential' ? FIX.custom.residential : 1) : 0;
  const m = s.middle.enabled ? s.middle.units * FIX.increment.middlePerUnit * (s.middle.stories === 2 ? FIX.custom.twoStories : 1) * (s.eligibility === 'larger' ? FIX.custom.largerMunicipalities : 1) : 0;
  const t = s.transit.enabled ? FIX.increment.transit * (s.transit.distance / 0.5) * (s.transit.stories / 6) : 0;
  const p = s.parking.enabled ? FIX.increment.parking * (1.5 - s.parking.spaces) / 1.5 : 0;
  const f = s.fees.enabled ? FIX.increment.fees * s.fees.reduction / 50 : 0;
  const overlap = a && m ? Math.min(a, m) * FIX.interaction.aduMiddleOverlap : 0;
  const complement = m && p ? Math.min(m, p) * FIX.interaction.middleParkingComplement : 0;
  const transitOverlap = t && m ? Math.min(t, m) * FIX.interaction.transitMiddleOverlap : 0;
  const incremental = Math.round((a + m + t + p + f - overlap + complement - transitOverlap) / 10) * 10;
  const capacity = Math.round((a * FIX.capacity.adu + m * FIX.capacity.middle + t * FIX.capacity.transit + p * FIX.capacity.parking + f * FIX.capacity.fees - overlap * FIX.capacity.interaction + complement * FIX.capacity.interaction - transitOverlap * FIX.capacity.interaction) / 10) * 10;
  const notes = [overlap ? 'ADUs and missing middle share an eligibility pool: the fixture subtracts an overlap adjustment.' : '', complement ? 'Parking relief complements missing middle: the fixture adds a combined-package adjustment.' : '', transitOverlap ? 'Transit and missing middle overlap: the fixture avoids adding their full standalone effects.' : ''].filter(Boolean);
  return { baseline: FIX.baseline, permitted: FIX.baseline + incremental, incremental, capacity, range: [Math.round(incremental * FIX.range.low / 10) * 10, Math.round(incremental * FIX.range.high / 10) * 10], notes: notes.length ? notes : ['This fixture adds enabled policy settings. Combined packages can include overlap and complementary adjustments.'] };
}
export function searchDemoPackages(s: Scenario, target: number, objective: Objective, constraint: Constraint): SearchPackage[] {
  const packages: SearchPackage[] = [];
  for (let mask = 1; mask < 32; mask++) {
    const next = createScenario(s.state);
    policyIds.forEach((key, i) => next[key].enabled = Boolean(mask & (1 << i)));
    const switches = policyIds.filter(key => next[key].enabled).length;
    if ((constraint === 'fewer' && switches > 2) || (constraint === 'transit' && !next.transit.enabled)) continue;
    const result = runDemoSimulation(next);
    if ((objective === 'capacity' ? result.capacity : result.incremental) >= target) packages.push({ scenario: next, result, switches });
  }
  return packages.sort((a, b) => a.switches - b.switches || a.result.incremental - b.result.incremental).slice(0, 3);
}
/** The live model: results from housing-web (/api/compare), cached per state. */
export interface LiveReform { id: string; low: number; central: number; high: number; completed: { central: number }; details: { zoning: { note: string } | null } }
export interface LiveCompare { state: { abbr: string; name: string }; baseline: { low: number; central: number; high: number }; scenarios: LiveReform[] }
const live: Record<string, LiveCompare> = {};
const MODEL_ID: Record<Exclude<PolicyId, 'fees'>, string> = { adu: 'adu', middle: 'missing_middle', transit: 'tod', parking: 'parking' };
export const LIVE_STATES: Record<string, string> = { Massachusetts: 'MA', 'New Hampshire': 'NH', Vermont: 'VT', Washington: 'WA' };
export function setLive(data: LiveCompare) { live[data.state.name] = data; }
export function hasLive(state: string) { return Boolean(live[state]); }
export async function loadLive(state: string): Promise<void> {
  const abbr = LIVE_STATES[state];
  if (!abbr || live[state]) return;
  const r = await fetch(`/api/compare?state=${abbr}`);
  if (!r.ok) throw new Error(`model returned HTTP ${r.status}`);
  setLive(await r.json());
}
const r10 = (n: number) => Math.round(n / 10) * 10;
/** Benchmark results for the enabled reforms. Each reform is modeled separately;
 * the package total adds them, an upper bound because the reforms overlap. Custom
 * settings (2 ADUs, 4 units, other distances) aren't modeled: results stay at the benchmark. */
export function runLiveSimulation(s: Scenario): DemoResult {
  const d = live[s.state];
  if (!d) return { baseline: 0, permitted: 0, incremental: 0, capacity: 0, range: [0, 0], notes: ['Loading results from the model…'] };
  const on = policyIds.filter(id => s[id].enabled).map(id => d.scenarios.find(r => r.id === MODEL_ID[id as Exclude<PolicyId, 'fees'>])).filter((r): r is LiveReform => Boolean(r));
  const sum = (f: (r: LiveReform) => number) => on.reduce((t, r) => t + f(r), 0);
  const incremental = r10(sum(r => r.central));
  const notes = [
    ...on.map(r => r.details.zoning?.note).filter((n): n is string => Boolean(n)),
    on.length > 1 ? 'These reforms are estimated one at a time. The package total adds them together, which overstates it: parking and transit reforms, for example, affect many of the same projects.' : '',
    s.mode === 'custom' ? 'Custom settings aren\'t modeled yet. Results use each reform\'s challenge benchmark.' : '',
  ].filter(Boolean);
  return {
    baseline: r10(d.baseline.central), permitted: r10(d.baseline.central + sum(r => r.central)), incremental,
    capacity: r10(sum(r => r.completed.central)), range: [r10(sum(r => r.low)), r10(sum(r => r.high))],
    notes: notes.length ? notes : ['Turn on a reform to see its result.'],
  };
}
export function searchLivePackages(s: Scenario, target: number, objective: Objective, constraint: Constraint): SearchPackage[] {
  const packages: SearchPackage[] = [];
  for (let mask = 1; mask < 1 << policyIds.length; mask++) {
    const next = createScenario(s.state);
    policyIds.forEach((key, i) => next[key].enabled = Boolean(mask & (1 << i)));
    const switches = policyIds.filter(key => next[key].enabled).length;
    if ((constraint === 'fewer' && switches > 2) || (constraint === 'transit' && !next.transit.enabled)) continue;
    const result = runLiveSimulation(next);
    if ((objective === 'capacity' ? result.capacity : result.incremental) >= target) packages.push({ scenario: next, result, switches });
  }
  return packages.sort((a, b) => a.switches - b.switches || a.result.incremental - b.result.incremental).slice(0, 3);
}
export interface HousingLabAdapter {
  simulate(s: Scenario): DemoResult;
  compare(scenarios: Scenario[]): DemoResult[];
  retrievePolicy(state: string): { status: 'connected' | 'unconnected'; message: string };
  search(s: Scenario, target: number, objective: Objective, constraint: Constraint): SearchPackage[];
}
/** Kept under its original name so the interface code is unchanged; it now runs the live model. */
export const demoAdapter: HousingLabAdapter = {
  simulate: runLiveSimulation,
  compare: scenarios => scenarios.map(runLiveSimulation),
  retrievePolicy: state => hasLive(state) ? { status: 'connected', message: `Model results for ${state}: Census permits and population, the state's zoning atlas, and measured transit access` } : { status: 'unconnected', message: 'Loading model results…' },
  search: searchLivePackages,
};
