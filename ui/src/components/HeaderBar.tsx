import { useState } from 'react';
import {
  BookmarkPlus,
  Eye,
  EyeOff,
  Loader2,
  Pencil,
  Plug,
  Power,
  RotateCcw,
  Trash2,
  Waves,
} from 'lucide-react';
import { ConfirmButton } from './tabs/SharedPrimitives';
import type { ConnectionState, LangCode, ProfileEntry, RouterModelConfig } from '../types';

interface HeaderBarProps {
  version: string;
  demoMode: boolean;
  lang: LangCode;
  onChangeLang: (lang: LangCode) => void;
  profiles: Record<string, ProfileEntry>;
  activeProfile: string;
  onSelectProfile: (name: string) => void;
  onSaveProfile: (name: string) => void;
  onRenameProfile: (oldName: string, newName: string) => void;
  onDeleteProfile: (name: string) => void;
  models: Record<string, RouterModelConfig>;
  model: string;
  onChangeModel: (model: string) => void;
  ip: string;
  onChangeIp: (ip: string) => void;
  password: string;
  onChangePassword: (pwd: string) => void;
  connection: ConnectionState;
  busy: boolean;
  onConnect: () => void;
  onDisconnect: () => void;
  onReboot: () => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const LANG_OPTIONS: Array<{ code: LangCode; label: string }> = [
  { code: 'ar', label: 'AR' },
  { code: 'en', label: 'EN' },
  { code: 'es', label: 'ES' },
];

export function HeaderBar({
  version,
  demoMode,
  lang,
  onChangeLang,
  profiles,
  activeProfile,
  onSelectProfile,
  onSaveProfile,
  onRenameProfile,
  onDeleteProfile,
  models,
  model,
  onChangeModel,
  ip,
  onChangeIp,
  password,
  onChangePassword,
  connection,
  busy,
  onConnect,
  onDisconnect,
  onReboot,
  t,
}: HeaderBarProps) {
  const [showPwd, setShowPwd] = useState(false);
  const [profileEditMode, setProfileEditMode] = useState<'save' | 'rename' | null>(null);
  const [draftName, setDraftName] = useState('');
  const [confirmReboot, setConfirmReboot] = useState(false);

  const isConnected = connection.connected;
  const isConnecting = connection.status === 'connecting';
  const isReconnecting = connection.status === 'reconnecting';

  const statusColor = busy || isReconnecting
    ? 'bg-amber-400'
    : isConnecting
      ? 'bg-sky-400'
      : isConnected
        ? 'bg-emerald-400'
        : 'bg-rose-500';

  const statusTextClass = busy || isReconnecting
    ? 'text-amber-300'
    : isConnecting
      ? 'text-sky-300'
      : isConnected
        ? 'text-emerald-300'
        : 'text-rose-400';

  const statusLabel = isConnecting
    ? t('Connecting...')
    : isReconnecting
      ? t('Reconnecting...')
      : connection.status === 'failed'
      ? t('Connection failed')
      : isConnected
        ? t('Connected')
        : t('Not connected');

  const profileNames = Object.keys(profiles);

  const openEditor = (mode: 'save' | 'rename') => {
    setDraftName(activeProfile || '');
    setProfileEditMode(mode);
  };

  const commitEditor = () => {
    const clean = draftName.trim();
    if (!clean) return;
    if (profileEditMode === 'save') {
      onSaveProfile(clean);
    } else if (profileEditMode === 'rename') {
      onRenameProfile(activeProfile, clean);
    }
    setProfileEditMode(null);
  };

  const handleRebootClick = () => {
    if (!confirmReboot) {
      setConfirmReboot(true);
      window.setTimeout(() => setConfirmReboot(false), 3500);
      return;
    }
    setConfirmReboot(false);
    onReboot();
  };

  return (
    <header className="instrument-card rounded-2xl px-4 py-2.5 flex flex-col gap-2 shrink-0">
      {/* Row 1: Brand, Profiles (select/save/rename/delete), Language Pill, Live Status */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3 min-w-0">
          <div className="flex items-center gap-2 pe-3 border-e border-[#1B2840]">
            <div className="w-7 h-7 rounded-lg bg-slate-900 border border-cyan-500/35 flex items-center justify-center text-cyan-300 shrink-0">
              <Waves className="w-4 h-4" strokeWidth={2.2} />
            </div>
            <div className="flex items-baseline gap-1.5 whitespace-nowrap">
              <span className="text-sm font-bold text-slate-50">
                {lang === 'ar' ? 'موجة' : 'Mawja'}
              </span>
              {lang === 'ar' && <span className="rf-num text-[11px] text-slate-400">Mawja</span>}
              <span className="rf-num text-[10px] font-medium text-slate-300 bg-[#080D18] border border-white/10 px-1.5 py-0.5 rounded">
                v{version}
              </span>
              {isConnected && (connection.device_info?.model_name || connection.device_info?.software_version) && (
                <span
                  className="hidden md:inline-flex rf-num text-[10px] font-medium text-cyan-200 bg-cyan-500/10 border border-cyan-500/25 px-1.5 py-0.5 rounded max-w-[230px] truncate"
                  title={`${connection.device_info.model_name || ''} ${connection.device_info.hardware_version || ''} ${connection.device_info.software_version || ''}`}
                >
                  <bdi dir="ltr">
                    {[connection.device_info.model_name, connection.device_info.software_version?.split(' ')[0]]
                      .filter(Boolean)
                      .join(' · ')}
                  </bdi>
                </span>
              )}
              {demoMode && (
                <span className="text-[10px] font-medium text-amber-300 bg-amber-500/10 border border-amber-500/30 px-1.5 py-0.5 rounded">
                  {t('Demo preview')}
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-1.5 min-w-0">
            <label htmlFor="profile-select" className="text-xs text-slate-400 whitespace-nowrap">
              {t('Profile:')}
            </label>
            <select
              id="profile-select"
              value={activeProfile}
              onChange={(e) => {
                setProfileEditMode(null);
                onSelectProfile(e.target.value);
              }}
              className="h-7 rounded-lg bg-[#080D18] border border-[#1B2840] hover:border-slate-600 px-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500/70 transition-colors cursor-pointer min-w-[138px]"
            >
              {profileNames.map((name) => (
                <option key={name} value={name} className="bg-slate-950">
                  {name}
                </option>
              ))}
            </select>

            {profileEditMode ? (
              <div className="flex items-center gap-1 bg-[#080D18] border border-cyan-500/60 rounded-lg px-1.5 py-0.5">
                <input
                  type="text"
                  value={draftName}
                  onChange={(e) => setDraftName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') commitEditor();
                    if (e.key === 'Escape') setProfileEditMode(null);
                  }}
                  placeholder={profileEditMode === 'rename' ? t('New name') : t('Profile name')}
                  autoFocus
                  className="w-28 bg-transparent text-xs text-slate-100 focus:outline-none px-1"
                />
                <button
                  type="button"
                  onClick={commitEditor}
                  className="px-2 py-0.5 text-[11px] font-medium rounded bg-blue-600 hover:bg-blue-500 text-white cursor-pointer"
                >
                  {t('Save')}
                </button>
                <button
                  type="button"
                  onClick={() => setProfileEditMode(null)}
                  className="px-1.5 py-0.5 text-[11px] text-slate-400 hover:text-slate-200 cursor-pointer"
                >
                  {t('Cancel')}
                </button>
              </div>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => openEditor('save')}
                  title={t('Save profile')}
                  className="h-7 px-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] text-xs text-slate-200 flex items-center gap-1 transition-colors cursor-pointer active:scale-[0.98]"
                >
                  <BookmarkPlus className="w-3.5 h-3.5 text-slate-300" />
                  <span className="hidden xl:inline">{t('Save')}</span>
                </button>
                <button
                  type="button"
                  onClick={() => openEditor('rename')}
                  title={t('Rename profile')}
                  aria-label={t('Rename profile')}
                  className="h-7 w-7 rounded-lg bg-slate-900 hover:bg-slate-800 border border-[#1B2840] text-slate-300 hover:text-slate-100 flex items-center justify-center transition-colors cursor-pointer active:scale-[0.98]"
                >
                  <Pencil className="w-3 h-3" />
                </button>
                <ConfirmButton
                  onConfirm={() => onDeleteProfile(activeProfile)}
                  confirmLabel={t('Delete this profile?')}
                  disabled={profileNames.length <= 1}
                  title={t('Delete')}
                  className="h-7 w-7 rounded-lg bg-slate-900 hover:bg-rose-500/15 hover:border-rose-500/40 hover:text-rose-300 disabled:opacity-35 disabled:cursor-not-allowed border border-[#1B2840] text-slate-400 flex items-center justify-center transition-colors cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </ConfirmButton>
              </>
            )}
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          {/* Instant zero-restart AR | EN | ES language switcher */}
          <div
            className="flex items-center rounded-lg bg-[#080D18] border border-[#1B2840] p-0.5"
            role="group"
            aria-label={t('Language')}
          >
            {LANG_OPTIONS.map((opt) => {
              const active = lang === opt.code;
              return (
                <button
                  key={opt.code}
                  type="button"
                  onClick={() => onChangeLang(opt.code)}
                  aria-pressed={active}
                  className={`rf-num px-2 py-0.5 text-[11px] font-semibold rounded-md transition-colors cursor-pointer ${
                    active ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          {/* Pulsing Live Status Dot */}
          <div className="flex items-center gap-2 h-7 px-2.5 rounded-lg bg-[#080D18] border border-[#1B2840]">
            <span className="relative flex h-2.5 w-2.5 items-center justify-center">
              {(isConnected || isConnecting || isReconnecting || busy) && (
                <span className={`status-ring absolute inline-flex h-full w-full rounded-full ${statusColor}`} />
              )}
              <span className={`relative inline-flex h-2 w-2 rounded-full ${statusColor}`} />
            </span>
            <span className={`text-xs font-medium whitespace-nowrap ${statusTextClass}`}>
              {statusLabel}
            </span>
          </div>
        </div>
      </div>

      {/* Row 2: Model, IP, Password + Reveal, Connect/Disconnect, Reboot */}
      <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#1B2840]/80">
        <div className="flex items-center gap-1.5 flex-1 min-w-[220px]">
          <label htmlFor="model-select" className="text-xs text-slate-400 whitespace-nowrap">
            {t('Model:')}
          </label>
          <select
            id="model-select"
            value={model}
            onChange={(e) => onChangeModel(e.target.value)}
            className="h-8 flex-1 min-w-0 rounded-lg bg-[#080D18] border border-[#1B2840] hover:border-slate-600 px-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500/70 transition-colors cursor-pointer"
          >
            {Object.keys(models).map((m) => (
              <option key={m} value={m} className="bg-slate-950">
                {m}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-1.5">
          <label htmlFor="ip-input" className="rf-num text-xs text-slate-400">
            IP
          </label>
          <input
            id="ip-input"
            type="text"
            value={ip}
            onChange={(e) => onChangeIp(e.target.value)}
            spellCheck={false}
            dir="ltr"
            className="rf-num h-8 w-[124px] rounded-lg bg-[#080D18] border border-[#1B2840] px-2.5 text-xs text-center text-slate-100 focus:outline-none focus:border-cyan-500/70 transition-colors"
            placeholder="192.168.1.1"
          />
        </div>

        <div className="flex items-center gap-1.5">
          <label htmlFor="pwd-input" className="text-xs text-slate-400 whitespace-nowrap">
            {t('Password:')}
          </label>
          <div className="relative flex items-center" dir="ltr">
            <input
              id="pwd-input"
              type={showPwd ? 'text' : 'password'}
              value={password}
              onChange={(e) => onChangePassword(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !isConnecting) onConnect();
              }}
              placeholder={t('Password')}
              dir="ltr"
              className="font-mono h-8 w-[148px] rounded-lg bg-[#080D18] border border-[#1B2840] ps-2.5 pe-8 text-xs text-slate-100 focus:outline-none focus:border-cyan-500/70 transition-colors"
            />
            <button
              type="button"
              onClick={() => setShowPwd((v) => !v)}
              title={showPwd ? t('Hide password') : t('Show password')}
              aria-label={showPwd ? t('Hide password') : t('Show password')}
              className="absolute end-1.5 p-1 text-slate-400 hover:text-slate-200 cursor-pointer"
            >
              {showPwd ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        <div className="flex items-center gap-1.5 ms-auto">
          {isConnected || isReconnecting ? (
            <button
              type="button"
              onClick={onDisconnect}
              className="h-8 px-3 rounded-lg bg-slate-900 hover:bg-rose-500/15 border border-[#1B2840] hover:border-rose-500/40 text-xs font-medium text-slate-200 hover:text-rose-200 flex items-center gap-1.5 transition-colors cursor-pointer active:scale-[0.98]"
            >
              <Power className="w-3.5 h-3.5" />
              {isReconnecting ? t('Stop trying') : t('Disconnect')}
            </button>
          ) : (
            <button
              type="button"
              onClick={onConnect}
              disabled={isConnecting}
              className="h-8 px-4 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-60 text-xs font-semibold text-white flex items-center gap-1.5 transition-colors cursor-pointer active:scale-[0.98]"
            >
              {isConnecting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plug className="w-3.5 h-3.5" />}
              {isConnecting ? t('Connecting...') : t('Connect')}
            </button>
          )}

          <button
            type="button"
            onClick={handleRebootClick}
            disabled={!isConnected}
            className={`h-8 px-2.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed active:scale-[0.98] ${
              confirmReboot
                ? 'bg-amber-500/20 border-amber-400 text-amber-200'
                : 'bg-slate-900 hover:bg-amber-500/15 border-[#1B2840] hover:border-amber-500/40 text-slate-200'
            }`}
          >
            <RotateCcw className="w-3.5 h-3.5" />
            {confirmReboot ? t('Confirm reboot?') : t('Reboot')}
          </button>
        </div>
      </div>
    </header>
  );
}
