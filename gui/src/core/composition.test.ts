import { describe, expect, it } from 'vitest';
import { compositionKey, isCompositionKey, missingRefs, dropMissingRefs, runModel, membersOfKey, withRecent, HISTORY_MAX } from './composition';
import { buildPath, parseRoute } from './urlRoute';

const A = 'fx/heater.yaml';
const B = 'fx/window.yaml';

describe('composition key', () => {
  it('is the set of members, whatever their order', () => {
    expect(compositionKey([A, B])).toBe(compositionKey([B, A]));
    expect(isCompositionKey(compositionKey([A, B]))).toBe(true);
    expect(isCompositionKey(A)).toBe(false);
  });
});

describe('the variables a session refers to', () => {
  const session = {
    plans: [{ id: 'p', inputEvents: [{ variable: 'leak_rate', value: 1 }, { variable: 'gone', value: 2 }] }],
    objectives: [{ variable: 'room_temp', direction: 'maximize' }, { variable: 'lost', direction: 'minimize' }],
    optResult: { pareto_front: [{ x: [1] }] },
  };
  const vars = new Set(['leak_rate', 'room_temp']);

  it('lists the ones the variables do not have', () => {
    expect(missingRefs(session, vars)).toEqual(['gone', 'lost']);
  });

  it('drops the entries that refer to them, and the result found for the old settings', () => {
    const out = dropMissingRefs(session, vars) as any;
    expect(out.plans[0].inputEvents.map((e: any) => e.variable)).toEqual(['leak_rate']);
    expect(out.objectives.map((o: any) => o.variable)).toEqual(['room_temp']);
    expect(out.optResult).toBeNull();
    expect(missingRefs(out, vars)).toEqual([]);
  });

  it('keeps a session that refers to nothing missing as it is', () => {
    const kept = { objectives: [{ variable: 'room_temp' }], optResult: { n: 1 } };
    expect(dropMissingRefs(kept, vars)).toEqual(kept);
  });
});

describe('a run names', () => {
  it('a model by its file and a composition by its data', () => {
    expect(runModel({ key: 'fx/heater.yaml', folder: 'fx' })).toEqual({ model_name: 'heater', folder: 'fx' });
    const raw = { imports: ['fx/heater', 'fx/window'] };
    expect(runModel({ key: compositionKey([A, B]), rawContent: raw, composition: {} })).toEqual({ model_name: 'composition', folder: null, model: raw });
  });
});

describe('a composition link', () => {
  it('names the members in order and the sources, and reads back the same', () => {
    const path = buildPath(compositionKey([A, B]), 'simulation', null, [], { members: [B, A], sources: { plans: '', simulation: A } });
    expect(path.startsWith('/composition/sim?')).toBe(true);
    const [pathname, search] = path.split('?');
    const route = parseRoute(pathname, `?${search}`)!;
    expect(route.composition).toEqual({ members: [B, A], sources: { simulation: A, plans: '' } });
    expect(route.key).toBe(compositionKey([A, B]));
    expect(route.tab).toBe('sim');
  });

  it('opens a plugin with the composition', () => {
    const path = buildPath(compositionKey([A, B]), 'intro', 've_graph', [], { members: [A, B], sources: {} });
    const [pathname, search] = path.split('?');
    expect(pathname).toBe('/composition/plugin/ve_graph');
    expect(parseRoute(pathname, `?${search}`)!.plugin).toBe('ve_graph');
  });

  it('is refused with fewer than two members, or a source that is not a member', () => {
    expect(parseRoute('/composition/sim', `?m=${A}`)).toBeNull();
    expect(parseRoute('/composition/sim', `?m=${A}&m=${B}&opt=other.yaml`)!.composition!.sources).toEqual({});
  });
});

describe('the history of a project', () => {
  it('puts the last first, and keeps one entry for a set of members, with the order and sources last used', () => {
    let h = withRecent([], { members: [A], sources: {} });
    h = withRecent(h, { members: [A, B], sources: {} });
    h = withRecent(h, { members: [B, A], sources: { plans: '' } });
    expect(h).toEqual([{ members: [B, A], sources: { plans: '' } }, { members: [A], sources: {} }]);
  });

  it('lets a step of a selection made one model at a time stand for the step before', () => {
    const C = 'fx/door.yaml';
    let h = withRecent([], { members: [A], sources: {} });
    h = withRecent(h, { members: [A, B], sources: {} });
    h = withRecent(h, { members: [A, B, C], sources: {} }, compositionKey([A, B]));
    expect(h.map(r => r.members)).toEqual([[A, B, C], [A]]);
  });

  it('keeps at most so many entries', () => {
    let h: ReturnType<typeof withRecent> = [];
    for (let i = 0; i < HISTORY_MAX + 5; i++) h = withRecent(h, { members: [`m${i}.yaml`], sources: {} });
    expect(h.length).toBe(HISTORY_MAX);
    expect(h[0].members).toEqual([`m${HISTORY_MAX + 4}.yaml`]);
  });

  it('reads the members of a composition key', () => {
    expect(membersOfKey(compositionKey([B, A]))).toEqual([A, B]);
    expect(membersOfKey(A)).toEqual([A]);
  });
});
