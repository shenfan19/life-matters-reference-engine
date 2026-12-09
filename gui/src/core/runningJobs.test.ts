import { describe, expect, it } from 'vitest';
import { blockingJobs, type RunningJob } from './runningJobs';

const limits = { total: 2, optimization: 1 };
const sim = (projectId: string): RunningJob => ({ projectId, kind: 'simulation', title: projectId });
const opt = (projectId: string): RunningJob => ({ projectId, kind: 'optimization', title: projectId });

describe('the runs of a browser window', () => {
  it('let a project start while the others hold less than the limit', () => {
    expect(blockingJobs([sim('a')], 'b', 'simulation', limits)).toEqual([]);
    expect(blockingJobs([sim('a')], 'b', 'optimization', limits)).toEqual([]);
  });

  it('hold a third run back, naming the two that hold the limit', () => {
    expect(blockingJobs([sim('a'), opt('b')], 'c', 'simulation', limits).map(j => j.projectId)).toEqual(['a', 'b']);
  });

  it('hold a second optimization back while a simulation may still start', () => {
    expect(blockingJobs([opt('a')], 'b', 'optimization', limits).map(j => j.projectId)).toEqual(['a']);
    expect(blockingJobs([opt('a')], 'b', 'simulation', limits)).toEqual([]);
  });

  it('do not count the run of the project itself, which a new run replaces', () => {
    expect(blockingJobs([sim('a'), opt('b')], 'a', 'simulation', limits)).toEqual([]);
  });

  it('hold nothing back where the server gives no limits', () => {
    expect(blockingJobs([sim('a'), sim('b'), sim('c')], 'd', 'optimization', null)).toEqual([]);
  });
});
