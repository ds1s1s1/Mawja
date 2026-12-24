import { useState } from 'react';
import { Copy, Cpu, ExternalLink, Keyboard, Send, Sparkles, Thermometer } from 'lucide-react';
import type { BootstrapData, ConnectionState, SshHealthResult, TaskStatus } from '../../types';
import { SwitchRow } from './SharedPrimitives';

interface HelpProTabProps {
  boot: BootstrapData;
  connection: ConnectionState;
  task: TaskStatus;
  assistantText: string;
  assistantHasAction: boolean;
  telemetryEnabled: boolean;
  proSshEnabled: boolean;
  sshHealth: SshHealthResult | null;
  actions: {
    runSmartAssistant: (modeType: string) => void;
    executeAdvisorAutofix: () => void;
    setTelemetryEnabled: (enabled: boolean) => void;
    sendDiagnosticReport: () => void;
    copyDiagnosticReport: (openIssues: boolean) => void;
    openRepo: () => void;
    setProSshEnabled: (enabled: boolean) => void;
    runSshHardwareHealth: (host?: string, username?: string, password?: string, port?: number) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function HelpProTab({
  boot,
  connection,
  task,
  assistantText,
  assistantHasAction,
  telemetryEnabled,
  proSshEnabled,
  sshHealth,
  actions,
  t,
}: HelpProTabProps) {
  const [sshUser, setSshUser] = useState('admin');
  const [sshPwd, setSshPwd] = useState('');

  const connected = connection.connected;
  const busy = task.busy;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
      {/* Left: Smart Assistant (incl. DEV2_IQOS check) + Keyboard Shortcuts */}
      <div className="lg:col-span-7 flex flex-col gap-2.5">
        <div className="instrument-well rounded-xl p-3 flex flex-col gap-2 flex-1">
          <h2 className="text-xs font-semibold text-cyan-300 flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Assistant: checks your signal and tells you what to do')}
          </h2>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              disabled={!connected}
              onClick={() => actions.runSmartAssistant('auto_diagnose')}
              className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 text-xs font-semibold text-white transition-colors cursor-pointer"
            >
              {t('Check my connection')}
            </button>
            <button
              type="button"
              disabled={!connected}
              onClick={() => actions.runSmartAssistant('slow_speed')}
              className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-xs text-slate-200 transition-colors cursor-pointer"
            >
              {t('Slow speed, strong signal')}
            </button>
            <button
              type="button"
              disabled={!connected}
              onClick={() => actions.runSmartAssistant('high_ping')}
              className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-xs text-slate-200 transition-colors cursor-pointer"
            >
              {t('High ping in games')}
            </button>
            <button
              type="button"
              disabled={!connected || busy || !assistantHasAction}
              onClick={actions.executeAdvisorAutofix}
              className="ms-auto h-8 px-3 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-35 text-xs font-semibold text-slate-950 transition-colors cursor-pointer"
            >
              {t('Apply the suggested fix')}
            </button>
          </div>

          <div className="flex-1 rounded-lg bg-[#090C11] border border-white/10 p-3 text-xs text-slate-200 whitespace-pre-wrap leading-relaxed min-h-[105px] select-text">
            {assistantText ||
              t(
                'Welcome to the assistant.\nIf you\'re not sure which band to pick, or you get slow downloads or high ping in games, press "Check my connection" above. It reads the router\'s signal, checks the tower and suggests a fix you can apply with one click.',
              )}
          </div>
        </div>

        <div className="instrument-well rounded-xl px-3 py-2 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-medium text-slate-300 flex items-center gap-1.5">
            <Keyboard className="w-3.5 h-3.5 text-slate-400" strokeWidth={1.75} />
            {t('Keyboard shortcuts')}
          </span>
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
            <span className="flex items-center gap-1.5">
              <kbd className="kbd-cap">Ctrl+R</kbd>
              {t('Refresh signal')}
            </span>
            <span className="flex items-center gap-1.5">
              <kbd className="kbd-cap">Ctrl+1..9</kbd>
              {t('Switch tabs')}
            </span>
            <span className="flex items-center gap-1.5">
              <kbd className="kbd-cap">Ctrl+L</kbd>
              {t('Toggle log drawer')}
            </span>
          </div>
        </div>
      </div>

      {/* Right: Optional Read-Only LAN SSH Hardware Health + Telemetry + Diagnostics */}
      <div className="lg:col-span-5 flex flex-col gap-2.5">
        <div className="instrument-well rounded-xl p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Cpu className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
              {t('Pro Mode: Read-Only Hardware Health (LAN SSH)')}
            </span>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10">
            <SwitchRow
              checked={proSshEnabled}
              onChange={actions.setProSshEnabled}
              label={t('Enable read-only SSH probe')}
              description={t('Reads thermal zones, CPU/SoftIRQ & HWNAT only; never modifies kernel.')}
            />
          </div>
          {proSshEnabled && (
            <div className="space-y-2">
              <div className="flex items-center gap-1.5">
                <input
                  type="text"
                  value={sshUser}
                  onChange={(e) => setSshUser(e.target.value)}
                  placeholder="admin"
                  aria-label={t('SSH user')}
                  dir="ltr"
                  className="rf-num h-7 w-24 rounded-md bg-[#090C11] border border-white/10 px-2 text-[11px] text-slate-100"
                />
                <input
                  type="password"
                  value={sshPwd}
                  onChange={(e) => setSshPwd(e.target.value)}
                  placeholder={t('SSH password (optional if key)')}
                  aria-label={t('SSH password (optional if key)')}
                  dir="ltr"
                  className="rf-num h-7 flex-1 min-w-0 rounded-md bg-[#090C11] border border-white/10 px-2 text-[11px] text-slate-100"
                />
                <button
                  type="button"
                  onClick={() => actions.runSshHardwareHealth(connection.ip, sshUser, sshPwd, 22)}
                  className="h-7 px-3 rounded-md bg-blue-600 hover:bg-blue-500 text-[11px] font-semibold text-white cursor-pointer"
                >
                  {t('Probe')}
                </button>
              </div>
              {sshHealth && (
                <div className="rounded-lg bg-[#090C11] border border-white/10 p-2 text-[11px] space-y-1">
                  {sshHealth.error ? (
                    <div className="text-rose-300">{sshHealth.error}</div>
                  ) : (
                    <>
                      <div className="flex flex-wrap items-center gap-3 rf-num text-slate-200">
                        <span className="flex items-center gap-1 text-amber-300">
                          <Thermometer className="w-3 h-3" strokeWidth={1.75} />
                          Max {sshHealth.max_c ?? '--'}°C
                        </span>
                        <span>CPU {sshHealth.cpu_pct ?? '--'}%</span>
                        <span>HWNAT {sshHealth.hwnat_sessions ?? '--'}</span>
                        <span>{sshHealth.qdisc}</span>
                      </div>
                      <div className="text-emerald-300">{sshHealth.verdict_text}</div>
                    </>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="instrument-well rounded-xl p-3 flex flex-col justify-between gap-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-100">{t('Help and feedback')}</span>
            <span className="rf-num text-[11px] font-semibold text-cyan-300">Mawja v{boot.version}</span>
          </div>

          <div className="rounded-lg bg-[#090C11] border border-white/10 p-2 space-y-1">
            <div className="flex items-center justify-between px-1">
              <span className="text-[11px] font-medium text-slate-300">{t('Privacy-safe telemetry')}</span>
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded border ${
                  boot.telemetry_endpoint_configured
                    ? 'bg-emerald-500/12 text-emerald-300 border-emerald-500/35'
                    : 'bg-slate-900 text-slate-400 border-white/10'
                }`}
              >
                {boot.telemetry_endpoint_configured ? t('Ready') : t('Not configured')}
              </span>
            </div>
            <SwitchRow
              checked={telemetryEnabled}
              onChange={actions.setTelemetryEnabled}
              label={t('Send anonymous crash reports (opt-in)')}
              description={t('No passwords, cookies, cell IDs, IMEI, IPs, or SMS content are ever sent.')}
            />
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={actions.sendDiagnosticReport}
              className="h-8 rounded-lg bg-teal-600/25 hover:bg-teal-600/40 border border-teal-500/40 text-[11px] font-semibold text-teal-100 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
            >
              <Send className="w-3 h-3 icon-directional" strokeWidth={1.75} />
              {t('Send diagnostic report')}
            </button>
            <button
              type="button"
              onClick={() => actions.copyDiagnosticReport(true)}
              className="h-8 rounded-lg bg-rose-600/85 hover:bg-rose-500 text-[11px] font-semibold text-white flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
            >
              <Copy className="w-3 h-3" strokeWidth={1.75} />
              {t('Copy diagnostics')}
            </button>
          </div>
          <button
            type="button"
            onClick={actions.openRepo}
            className="w-full h-8 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 text-[11px] text-slate-300 flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
          >
            <ExternalLink className="w-3 h-3" strokeWidth={1.75} />
            {t('Project page on GitHub')}
          </button>
        </div>
      </div>
    </div>
  );
}
