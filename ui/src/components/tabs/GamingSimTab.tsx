import { useState } from 'react';
import { AlertTriangle, Hash, KeyRound, Mail, Reply, Send, Shield, ShieldCheck, Trash2 } from 'lucide-react';
import type { BootstrapData, ConnectionState, NatCgnatResult, SimStatusData, SmsMessage } from '../../types';
import { BTN_GHOST, ConfirmButton, FIELD, GuardBanner, SwitchRow } from './SharedPrimitives';

interface GamingSimTabProps {
  boot: BootstrapData;
  connection: ConnectionState;
  natCgnat: NatCgnatResult | null;
  fullconeEnabled: boolean | null;
  simStatus: SimStatusData | null;
  smsMessages: SmsMessage[];
  autoPin: boolean;
  ussd: { code?: string; reply?: string; error?: string } | null;
  actions: {
    setWatchdog: (name: string, enabled: boolean, value?: unknown) => void;
    sendUssd: (code: string) => void;
    deleteSms: (id: string) => void;
    markSmsRead: (id: string) => void;
    detectNatCgnat: () => void;
    setFullconeNat: (enable: boolean) => void;
    applyGamingNat: (pcIp: string, enable: boolean) => void;
    applyWindowsDns: (dns1: string | null, dns2: string | null) => void;
    refreshSimStatus: () => void;
    enterPin: (pin: string) => void;
    enterPuk: (puk: string, newPin: string) => void;
    fetchSms: () => void;
    sendSms: (phone: string, body: string) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

export function GamingSimTab({
  boot,
  connection,
  natCgnat,
  fullconeEnabled,
  simStatus,
  smsMessages,
  autoPin,
  ussd,
  actions,
  t,
}: GamingSimTabProps) {
  const [pcIp, setPcIp] = useState(boot.local_ip || '192.168.1.100');
  const [dnsIdx, setDnsIdx] = useState(0);
  const [pinInput, setPinInput] = useState('');
  const [pukInput, setPukInput] = useState('');
  const [newPinInput, setNewPinInput] = useState('');
  const [smsTo, setSmsTo] = useState('');
  const [smsBody, setSmsBody] = useState('');
  const [ussdCode, setUssdCode] = useState('');

  const connected = connection.connected;
  const caps = connection.capabilities;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-2.5">
      <div className="lg:col-span-6 flex flex-col gap-2">
        {/* STUN CGNAT Detector + Full-Cone NAT / DMZ */}
        <div className="instrument-well rounded-xl p-2.5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
              {t('CGNAT & Gaming NAT')}
            </h2>
            <button
              type="button"
              onClick={actions.detectNatCgnat}
              className="h-6 px-2.5 rounded-md bg-blue-600 hover:bg-blue-500 text-[11px] font-semibold text-white transition-colors cursor-pointer"
            >
              {t('Check CGNAT (STUN)')}
            </button>
          </div>

          {natCgnat && (
            <div
              className={`rounded-lg border px-2.5 py-1.5 text-[11px] space-y-1 ${
                natCgnat.cgnat_detected || !natCgnat.ok
                  ? 'bg-amber-500/10 border-amber-500/35 text-amber-200'
                  : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{t(natCgnat.nat_type)}</span>
                <span className="rf-num text-[10px] text-slate-300">{natCgnat.public_ip_masked}</span>
              </div>
              {natCgnat.cgnat_detected && (
                <div className="text-[10px] text-amber-200/90 leading-snug">
                  {t('Your carrier uses Symmetric CGNAT — DMZ or Full-Cone NAT on the router will not change NAT type in games.')}
                </div>
              )}
            </div>
          )}

          {caps.fullcone_nat ? (
            <div className="rounded-lg bg-[#090C11] border border-white/10">
              <SwitchRow
                checked={Boolean(fullconeEnabled)}
                disabled={!connected}
                onChange={(next) => actions.setFullconeNat(next)}
                label={t('TP-Link Full-Cone NAT')}
                description={t('For public IP / business SIM lines (DEV2_NAT_INTFSET + DEV2_ADT_WAN)')}
              />
            </div>
          ) : (
            <>
              {connected && !caps.dmz_upnp && caps.dmz_upnp_reason && <GuardBanner message={t(caps.dmz_upnp_reason)} />}
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-slate-400">{t("Your PC's IP:")}</span>
                <input
                  type="text"
                  value={pcIp}
                  onChange={(e) => setPcIp(e.target.value)}
                  dir="ltr"
                  className="rf-num h-8 w-32 rounded-lg bg-[#090C11] border border-white/10 px-2 text-xs text-center text-slate-100"
                />
                <button
                  type="button"
                  disabled={!connected || !caps.dmz_upnp}
                  onClick={() => actions.applyGamingNat(pcIp, true)}
                  className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-30 text-[11px] font-semibold text-white transition-colors cursor-pointer"
                >
                  {t('Open ports (DMZ)')}
                </button>
                <button
                  type="button"
                  disabled={!connected || !caps.dmz_upnp}
                  onClick={() => actions.applyGamingNat(pcIp, false)}
                  className="h-8 px-2.5 rounded-lg bg-rose-600/80 hover:bg-rose-500 disabled:opacity-30 text-[11px] font-semibold text-white transition-colors cursor-pointer"
                >
                  {t('Turn off')}
                </button>
              </div>
            </>
          )}
        </div>

        {/* Windows DNS Optimizer */}
        <div className="instrument-well rounded-xl p-2.5 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-100">{t('DNS & TCP Optimizer')}</span>
            <span
              className={`inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded border ${
                boot.is_admin
                  ? 'bg-emerald-500/12 text-emerald-300 border-emerald-500/35'
                  : 'bg-amber-500/12 text-amber-300 border-amber-500/35'
              }`}
            >
              {boot.is_admin ? <ShieldCheck className="w-3 h-3" strokeWidth={1.75} /> : <AlertTriangle className="w-3 h-3" strokeWidth={1.75} />}
              {boot.is_admin ? t('Administrator') : t('Standard user')}
            </span>
          </div>
          {!boot.is_admin && (
            <p className="text-[11px] text-amber-200/90 leading-snug">
              {t('Running without Administrator rights — Windows may ignore netsh DNS changes.')}
            </p>
          )}
          <div className="flex items-center gap-1.5">
            <select
              value={dnsIdx}
              aria-label="DNS"
              onChange={(e) => setDnsIdx(Number(e.target.value))}
              className="h-8 flex-1 min-w-0 rounded-lg bg-[#090C11] border border-white/10 px-2 text-xs text-slate-100 cursor-pointer"
            >
              {boot.dns_presets.map((d, idx) => (
                <option key={idx} value={idx} className="bg-slate-950">
                  {d.dns1 || 'DHCP'} — {t(d.desc)}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => {
                const p = boot.dns_presets[dnsIdx];
                actions.applyWindowsDns(p?.dns1 ?? null, p?.dns2 ?? null);
              }}
              className="h-8 px-3.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white transition-colors cursor-pointer shrink-0"
            >
              {t('Apply')}
            </button>
          </div>
        </div>

        {/* SIM Card Status & PIN/PUK */}
        <div className="instrument-well rounded-xl p-2.5 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <KeyRound className="w-3.5 h-3.5 text-amber-400" strokeWidth={1.75} />
              {t('SIM Card Status')}
              {connected && !caps.sim_pin_write && (
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900 text-slate-400 border border-white/10">
                  {t('Read-only')}
                </span>
              )}
            </span>
            <button
              type="button"
              disabled={!connected}
              onClick={actions.refreshSimStatus}
              className="h-6 px-2.5 rounded-md bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-[11px] text-slate-200 transition-colors cursor-pointer"
            >
              {t('Check')}
            </button>
          </div>

          <div className="text-[11px] font-medium" style={{ color: simStatus?.color || '#94A3B8' }}>
            {simStatus?.full ? t(simStatus.full) : t('SIM status: — (press Check)')}
          </div>
          {simStatus?.simlock && <div className="text-[11px] text-slate-400">{t(simStatus.simlock.text)}</div>}
          {connected && !caps.sim_pin_write && caps.sim_pin_reason && <GuardBanner message={t(caps.sim_pin_reason)} />}

          <div className="flex flex-wrap items-center gap-1.5">
            <input
              type="password"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              placeholder="PIN"
              aria-label="PIN"
              disabled={!caps.sim_pin_write}
              dir="ltr"
              className="rf-num h-7 w-16 rounded-md bg-[#090C11] border border-white/10 px-1.5 text-[11px] text-center text-slate-100 disabled:opacity-35"
            />
            <button
              type="button"
              disabled={!connected || !caps.sim_pin_write}
              onClick={() => actions.enterPin(pinInput)}
              className="h-7 px-2.5 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-30 text-[11px] font-medium text-white cursor-pointer"
            >
              {t('Enter PIN')}
            </button>
            <input
              type="password"
              value={pukInput}
              onChange={(e) => setPukInput(e.target.value)}
              placeholder={t('PUK (8 digits)')}
              aria-label={t('PUK (8 digits)')}
              disabled={!caps.sim_pin_write}
              dir="auto"
              className="h-7 w-28 flex-1 min-w-[104px] rounded-md bg-[#090C11] border border-white/10 px-2 text-[11px] text-center text-slate-100 disabled:opacity-35"
            />
            <input
              type="password"
              value={newPinInput}
              onChange={(e) => setNewPinInput(e.target.value)}
              placeholder={t('New PIN:')}
              aria-label={t('New PIN:')}
              disabled={!caps.sim_pin_write}
              dir="auto"
              className="h-7 w-24 min-w-[84px] rounded-md bg-[#090C11] border border-white/10 px-2 text-[11px] text-center text-slate-100 disabled:opacity-35"
            />
            <button
              type="button"
              disabled={!connected || !caps.sim_pin_write}
              onClick={() => actions.enterPuk(pukInput, newPinInput)}
              className="h-7 px-2.5 rounded-md bg-rose-600/80 hover:bg-rose-500 disabled:opacity-30 text-[11px] font-medium text-white cursor-pointer"
            >
              {t('Unlock with PUK')}
            </button>
          </div>
          {caps.sim_pin_write && (
            <div className="rounded-lg bg-[#090C11] border border-white/10">
              <SwitchRow
                checked={autoPin}
                onChange={(v) => actions.setWatchdog('auto_pin', v)}
                label={t('Enter the PIN for me every time')}
                description={t('Only while 3 tries are left, and never again after a refusal.')}
              />
            </div>
          )}
        </div>
      </div>

      {/* Right: SMS Inbox & Composer */}
      <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col gap-2.5 min-h-[260px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={!connected}
            onClick={actions.fetchSms}
            className="h-8 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-xs font-semibold text-white flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <Mail className="w-3.5 h-3.5" strokeWidth={1.75} />
            {t('Read SMS')}
          </button>
          <input
            type="text"
            value={smsTo}
            onChange={(e) => setSmsTo(e.target.value)}
            placeholder="900"
            aria-label={t('Send to')}
            dir="ltr"
            disabled={!caps.sms_send}
            className="rf-num h-8 w-20 rounded-lg bg-[#090C11] border border-white/10 px-2 text-xs text-center text-slate-100 disabled:opacity-35"
          />
          <input
            type="text"
            value={smsBody}
            onChange={(e) => setSmsBody(e.target.value)}
            placeholder={t('Message...')}
            aria-label={t('Message...')}
            disabled={!caps.sms_send}
            className="h-8 flex-1 min-w-[110px] rounded-lg bg-[#090C11] border border-white/10 px-2.5 text-xs text-slate-100 disabled:opacity-35"
          />
          <button
            type="button"
            disabled={!connected || !caps.sms_send || !smsTo.trim() || !smsBody.trim()}
            onClick={() => {
              actions.sendSms(smsTo, smsBody);
              setSmsBody('');
            }}
            className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-35 text-xs font-semibold text-white flex items-center gap-1 transition-colors cursor-pointer"
          >
            <Send className="w-3 h-3 icon-directional" strokeWidth={1.75} />
            {t('Send')}
          </button>
        </div>

        <div className="flex-1 overflow-y-auto rounded-lg bg-[#090C11] border border-white/10 p-2.5 space-y-2 max-h-[260px]">
          {smsMessages.length === 0 ? (
            <div className="py-12 text-center text-xs text-slate-500">{t('Press Read SMS to load messages.')}</div>
          ) : (
            smsMessages.map((m, i) => (
              <div
                key={m.id || `${m.phone}-${m.date}-${i}`}
                className={`rounded-lg bg-[#0F141D] border px-3 py-2 text-xs ${m.unread ? 'border-cyan-500/45' : 'border-white/10'}`}
              >
                <div className="flex items-center justify-between text-[11px] mb-1">
                  <bdi className="rf-num font-semibold text-cyan-300">{m.phone}</bdi>
                  <span className="flex items-center gap-1.5">
                    {m.unread && m.id && (
                      <button type="button" onClick={() => actions.markSmsRead(m.id!)} className="text-cyan-300 hover:text-cyan-100 cursor-pointer">
                        {t('Mark as read')}
                      </button>
                    )}
                    <span className="rf-num text-slate-500">{m.date}</span>
                    {caps.sms_send && (
                      <button
                        type="button"
                        title={t('Reply')}
                        aria-label={t('Reply')}
                        onClick={() => setSmsTo(m.phone)}
                        className="p-0.5 text-slate-500 hover:text-slate-200 cursor-pointer"
                      >
                        <Reply className="w-3.5 h-3.5 icon-directional" strokeWidth={1.75} />
                      </button>
                    )}
                    {m.id && (
                      <ConfirmButton
                        onConfirm={() => actions.deleteSms(m.id!)}
                        confirmLabel={t('Delete?')}
                        title={t('Delete')}
                        className="p-0.5 rounded text-slate-500 hover:text-rose-300 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                      </ConfirmButton>
                    )}
                  </span>
                </div>
                <p className="text-slate-200 whitespace-pre-wrap leading-relaxed select-text">
                  <bdi>{m.content}</bdi>
                </p>
              </div>
            ))
          )}
        </div>

        {caps.ussd && (
          <form
            className="space-y-1.5"
            onSubmit={(e) => {
              e.preventDefault();
              actions.sendUssd(ussdCode);
            }}
          >
            <div className="flex items-center gap-1.5">
              <label htmlFor="ussd" className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
                <Hash className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
                {t('Service codes (USSD)')}
              </label>
              <input id="ussd" type="text" value={ussdCode} onChange={(e) => setUssdCode(e.target.value)} placeholder="*166#" dir="ltr" className={`${FIELD} rf-num w-28 text-center ms-auto`} />
              <button type="submit" disabled={!connected || !ussdCode.trim()} className={BTN_GHOST}>
                {t('Send')}
              </button>
            </div>
            {ussd && (
              <p className={`rounded-lg bg-[#090C11] border border-white/10 p-2 text-[11px] whitespace-pre-wrap select-text ${ussd.error ? 'text-rose-300' : 'text-slate-200'}`}>
                <bdi>{ussd.error ?? ussd.reply}</bdi>
              </p>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
