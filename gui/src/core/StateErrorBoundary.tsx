// StateErrorBoundary.tsx — what is drawn instead of a blank page when the app throws while drawing.
// The usual cause that survives a reload is interface state saved in the browser, so the screen offers to set it
// aside (savedState.ts) and open again; a plain reload is offered too.
import { Component, type ErrorInfo, type ReactNode } from 'react';
import { useI18n } from './i18n';
import { setAsideInterfaceState } from './savedState';

function Fallback({ error }: { error: Error }) {
  const { t } = useI18n();
  const box: React.CSSProperties = { maxWidth: 560, margin: '80px auto', padding: 24, fontFamily: 'sans-serif', lineHeight: 1.6 };
  return (
    <div style={box} data-testid="state-error-screen">
      <h2 style={{ marginTop: 0 }}>{t('saved_state.error_title')}</h2>
      <p>{t('saved_state.error_body')}</p>
      <p style={{ display: 'flex', gap: 8 }}>
        <button data-testid="state-error-reset" onClick={() => { setAsideInterfaceState(); location.reload(); }}>
          {t('saved_state.reset')}
        </button>
        <button onClick={() => location.reload()}>{t('saved_state.reload')}</button>
      </p>
      <pre style={{ fontSize: 12, opacity: 0.7, whiteSpace: 'pre-wrap' }}>{String(error?.message || error)}</pre>
    </div>
  );
}

export class StateErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('[StateErrorBoundary]', error, info.componentStack); }
  render() { return this.state.error ? <Fallback error={this.state.error} /> : this.props.children; }
}
