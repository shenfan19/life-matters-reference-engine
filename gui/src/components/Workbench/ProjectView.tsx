// gui/src/components/Workbench/ProjectView.tsx
// One project: a whole workbench of its own (model tree, view rail, views, plugins) with the state that 1.x kept
// once for the page: the selected model, the run settings, the loaded models, the open folders and the mode.
// The model tree itself is the same for every project and comes from the workbench. A project tells the
// workbench what its tab shows and how its run is going (ADR 0169).

import React, { useEffect, useState } from 'react';
import Simulator from '../Simulator';
import type { DataNode, ModelFile, SimulationState } from '../../types';
import { readSP } from '../sim_tab/simUtils';

export const initialSimulationState: SimulationState = {
  status: 'idle', progress: 0, currentStep: 0, totalSteps: 1440,
  simulationData: [], dataPerRun: [], inputParams: {}, stateVariables: {}, sessionId: '',
  simStartDate: '2026-01-01', simEndDate: '2026-12-31', stepValue: 1, stepUnit: 'hour',
  optStepValue: 1, optStepUnit: 'hour',
  batchSize: 10, updateInterval: 50, simRuns: 1, mcSeed: null, sessionSeed: 0,
  optMcRuns: 1, optMcSeed: null,
};

// What a project tells the workbench: the title of its model for the tab, and its run for the status bar.
export interface ProjectReport {
  modelTitle: string | null;
  status: SimulationState['status'];
  progress: number;
}

interface Props {
  projectId: string;
  focused: boolean;
  isDarkMode: boolean;
  fontSize: number;
  storyTree: DataNode[];
  setStoryTree: (tree: DataNode[]) => void;
  onReport: (projectId: string, report: ProjectReport) => void;
}

const ProjectView: React.FC<Props> = ({ projectId, focused, isDarkMode, fontSize, storyTree, setStoryTree, onReport }) => {
  const [saved] = useState(() => readSP(projectId) || {});
  const [selectedModel, setSelectedModel] = useState<ModelFile | null>(null);
  const [confirmedModel, setConfirmedModel] = useState<ModelFile | null>(null);
  const [simState, setSimState] = useState<SimulationState>(initialSimulationState);
  const [expandedKeys, setExpandedKeys] = useState<React.Key[]>(() => saved.expandedKeys || ['models', 'scenarios']);
  const [storyViewMode, setStoryViewMode] = useState<'tree' | 'list'>('tree');
  const [storyFilter, setStoryFilter] = useState('');
  const [loadedModels, setLoadedModels] = useState<Record<string, ModelFile>>({});
  const [simMode, setSimMode] = useState<'sim' | 'opt'>(() => saved.mode === 'opt' ? 'opt' : 'sim');

  const modelTitle = confirmedModel?.title ?? null;
  const progress = Math.round(simState.progress);
  useEffect(() => {
    onReport(projectId, { modelTitle, status: simState.status, progress });
  }, [projectId, modelTitle, simState.status, progress]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <Simulator
      projectId={projectId} focused={focused}
      selectedModel={selectedModel} state={simState} setState={setSimState}
      isDarkMode={isDarkMode}
      storyTree={storyTree} setStoryTree={setStoryTree}
      expandedKeys={expandedKeys} setExpandedKeys={setExpandedKeys}
      storyViewMode={storyViewMode} setStoryViewMode={setStoryViewMode}
      storyFilter={storyFilter} setStoryFilter={setStoryFilter}
      loadedModels={loadedModels} setLoadedModels={setLoadedModels}
      setConfirmedModel={setConfirmedModel} onModelSelect={setSelectedModel}
      simMode={simMode} onSimModeChange={setSimMode}
      fontSize={fontSize}
    />
  );
};

export default React.memo(ProjectView);
