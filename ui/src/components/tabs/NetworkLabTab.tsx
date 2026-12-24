import { useState } from 'react';
import { AlertTriangle, Check, Globe2, Network, RefreshCw, Router, Smartphone, Wifi } from 'lucide-react';
import type {
  ConnectionState,
  DeviceRow,
  DnsBenchRow,
  Ipv4Ipv6Result,
  MtuProbeResult,
  TaskStatus,
  Wifi5GhzHealth,
} from '../../types';
import { BTN_GHOST, SwitchRow } from './SharedPrimitives';

interface NetworkLabTabProps {
  connection: ConnectionState;
  task: TaskStatus;
  dnsBench: DnsBenchRow[];
  ipv4Ipv6: Ipv4Ipv6Result | null;
  mtuProbe: MtuProbeResult | null;
  wifiHealth: Wifi5GhzHealth | null;
  devices: { rows?: DeviceRow[]; error?: string } | null;
  actions: {
    listDevices: () => void;
    runDnsBenchmark: () => void;
    applyWindowsDns: (dns1: string | null, dns2: string | null) => void;
    runIpv4VsIpv6: () => void;
    runMtuProbe: (host?: string) => void;
    getWifi5ghzHealth: () => void;
    setWifi5ghzSettings: (ofdma?: boolean, bandwidth?: string, channel?: string) => void;
  };
  t: (key: string, vars?: Record<string, string | number>) => string;
}

const withCurrent = (options: string[], current: string) => (options.includes(current) ? options : [current, ...options]);

export function NetworkLabTab({
  connection,
  task,
  dnsBench,
  ipv4Ipv6,
  mtuProbe,
  wifiHealth,
  devices,
  actions,
  t,
}: NetworkLabTabProps) {
  // null: the user has not touched it, so it shows what the router uses and is not sent
  const [bwChoice, setBwChoice] = useState<string | null>(null);
  const [chChoice, setChChoice] = useState<string | null>(null);
  const bandwidth = bwChoice ?? wifiHealth?.bandwidth ?? 'Auto';
  const channel = chChoice ?? (wifiHealth && !wifiHealth.auto_channel ? wifiHealth.channel : 'Auto');

  const connected = connection.connected;
  const caps = connection.capabilities;
  const busy = task.busy;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
      {/* Left: Live DNS Bench + IPv4 vs IPv6 + Path MTU */}
      <div className="lg:col-span-6 flex flex-col gap-2.5">
        {/* Live DNS Benchmark */}
        <div className="instrument-well rounded-xl p-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Network className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
              {t('Live DNS Benchmark')}
            </h2>
            <button
              type="button"
              onClick={actions.runDnsBenchmark}
              className="h-7 px-3 rounded-lg bg-blue-600 hover:bg-blue-500 text-[11px] font-semibold text-white flex items-center gap-1 transition-colors cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" strokeWidth={1.75} />
              {t('Test DNS Speed')}
            </button>
          </div>

          {dnsBench.length === 0 ? (
            <div className="text-[11px] text-slate-500 py-2">
              {t('Compares Router DNS vs OpenDNS, Quad9, Cloudflare, and Google in real time.')}
            </div>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-white/10">
              <table className="w-full text-[11px] text-start">
                <thead className="bg-[#0B1220] text-slate-400 border-b border-white/10">
                  <tr>
                    <th className="py-1 px-2 text-start font-medium">{t('Resolver')}</th>
                    <th className="py-1 px-2 text-start font-medium">IP</th>
                    <th className="py-1 px-2 text-start font-medium">{t('Avg')}</th>
                    <th className="py-1 px-2 text-start font-medium">{t('Loss')}</th>
                    <th className="py-1 px-2 text-end" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 rf-num">
                  {dnsBench.map((row) => (
                    <tr key={row.ip} className={row.recommended ? 'bg-emerald-500/8' : ''}>
                      <td className="py-1 px-2 font-sans font-medium text-slate-100">
                        {row.name}
                        {row.recommended && (
                          <span className="ms-1.5 text-[9px] px-1 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/35">
                            {t('Fastest')}
                          </span>
                        )}
                      </td>
                      <td className="py-1 px-2 text-slate-400">{row.ip}</td>
                      <td className="py-1 px-2 text-cyan-300">{row.avg_ms != null ? `${row.avg_ms}ms` : '--'}</td>
                      <td className="py-1 px-2 text-slate-400">{row.fail_pct}%</td>
                      <td className="py-1 px-2 text-end font-sans">
                        <button
                          type="button"
                          onClick={() => actions.applyWindowsDns(row.is_router ? null : row.ip, null)}
                          className="px-2 py-0.5 rounded bg-slate-800 hover:bg-blue-600 text-[10px] text-slate-100 transition-colors cursor-pointer"
                        >
                          {t('Apply')}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* IPv4 vs IPv6 International Path + Path MTU */}
        <div className="instrument-well rounded-xl p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
              <Globe2 className="w-3.5 h-3.5 text-emerald-400" strokeWidth={1.75} />
              {t('International Path: IPv4 vs IPv6 & MTU')}
            </h2>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={busy}
                onClick={actions.runIpv4VsIpv6}
                className="h-7 px-2.5 rounded-lg bg-emerald-600/25 hover:bg-emerald-600/40 border border-emerald-500/40 disabled:opacity-35 text-[11px] font-medium text-emerald-200 transition-colors cursor-pointer"
              >
                {t('Test IPv4 vs IPv6')}
              </button>
              <button
                type="button"
                onClick={() => actions.runMtuProbe('1.1.1.1')}
                className="h-7 px-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 text-[11px] font-medium text-slate-200 transition-colors cursor-pointer"
              >
                {t('Probe MTU')}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 rf-num">
            <div className="rounded-lg bg-[#090C11] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">Cloudflare Colo</div>
              <div className="text-sm font-semibold text-cyan-300 mt-0.5">{ipv4Ipv6?.colo || '--'}</div>
            </div>
            <div className="rounded-lg bg-[#090C11] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">IPv4</div>
              <div className="text-xs font-semibold text-sky-300 mt-0.5">
                {ipv4Ipv6?.ipv4_mbps != null ? `${ipv4Ipv6.ipv4_mbps} Mbps` : '--'}
                {ipv4Ipv6?.ipv4_ping_ms != null ? ` · ${ipv4Ipv6.ipv4_ping_ms}ms` : ''}
              </div>
            </div>
            <div className="rounded-lg bg-[#090C11] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">IPv6</div>
              <div className="text-xs font-semibold text-emerald-300 mt-0.5">
                {ipv4Ipv6?.ipv6_available
                  ? `${ipv4Ipv6.ipv6_mbps ?? '--'} Mbps · ${ipv4Ipv6.ipv6_ping_ms ?? '--'}ms`
                  : ipv4Ipv6
                    ? t('Unavailable')
                    : '--'}
              </div>
            </div>
            <div className="rounded-lg bg-[#090C11] border border-white/10 p-2">
              <div className="font-sans text-[10px] text-slate-400">Path MTU</div>
              <div className="text-sm font-semibold text-amber-300 mt-0.5">
                {mtuProbe?.mtu ? `${mtuProbe.mtu} B` : '--'}
              </div>
            </div>
          </div>

          {ipv4Ipv6?.speedup_ratio && ipv4Ipv6.speedup_ratio > 1.2 && (
            <div className="text-[11px] text-emerald-300 bg-emerald-500/10 border border-emerald-500/25 rounded-lg px-2.5 py-1.5">
              {t('IPv6 international path is {ratio}x faster than IPv4.', { ratio: ipv4Ipv6.speedup_ratio })}
            </div>
          )}
        </div>
      </div>

      {/* Right: 5 GHz Wi-Fi & VR / Quest Client Health */}
      <div className="lg:col-span-6 instrument-well rounded-xl p-3 flex flex-col justify-between gap-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
            <Wifi className="w-3.5 h-3.5 text-sky-400" strokeWidth={1.75} />
            {t('5 GHz Wi-Fi & VR / Quest Health')}
          </h2>
          <button
            type="button"
            disabled={!connected || !caps.wifi_5ghz}
            onClick={actions.getWifi5ghzHealth}
            className="h-7 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 border border-white/10 disabled:opacity-35 text-[11px] font-medium text-cyan-200 flex items-center gap-1 transition-colors cursor-pointer"
          >
            <Router className="w-3 h-3" strokeWidth={1.75} />
            {t('Read 5 GHz Radio')}
          </button>
        </div>

        {/* Radio Summary Strip */}
        <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5 rf-num text-[11px]">
          <div className="rounded-lg bg-[#090C11] border border-white/10 px-2 py-1.5">
            <div className="font-sans text-[9px] text-slate-500">{t('Channel')}</div>
            <div className="font-semibold text-slate-100 mt-0.5">{wifiHealth?.channel ?? '--'}</div>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10 px-2 py-1.5">
            <div className="font-sans text-[9px] text-slate-500">{t('Width')}</div>
            <div className="font-semibold text-sky-300 mt-0.5">{wifiHealth?.bandwidth ?? '--'}</div>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10 px-2 py-1.5">
            <div className="font-sans text-[9px] text-slate-500">OFDMA</div>
            <div className={`font-semibold mt-0.5 ${wifiHealth?.ofdma ? 'text-emerald-300' : 'text-amber-300'}`}>
              {wifiHealth ? (wifiHealth.ofdma ? 'ON' : 'OFF') : '--'}
            </div>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10 px-2 py-1.5">
            <div className="font-sans text-[9px] text-slate-500">MU-MIMO</div>
            <div className="font-semibold text-slate-200 mt-0.5">
              {wifiHealth ? (wifiHealth.mu_mimo ? 'ON' : 'OFF') : '--'}
            </div>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10 px-2 py-1.5">
            <div className="font-sans text-[9px] text-slate-500">TxBF</div>
            <div className="font-semibold text-slate-200 mt-0.5">
              {wifiHealth ? (wifiHealth.txbf ? 'ON' : 'OFF') : '--'}
            </div>
          </div>
          <div className="rounded-lg bg-[#090C11] border border-white/10 px-2 py-1.5">
            <div className="font-sans text-[9px] text-slate-500">TWT</div>
            <div className="font-semibold text-slate-200 mt-0.5">
              {wifiHealth ? (wifiHealth.twt ? 'ON' : 'OFF') : '--'}
            </div>
          </div>
        </div>

        {/* Connected 5 GHz Clients Table */}
        <div className="overflow-x-auto rounded-lg border border-white/10 flex-1 min-h-[120px] bg-[#090C11]">
          <table className="w-full text-[11px] text-start">
            <thead className="bg-[#0F141D] text-slate-400 border-b border-white/10">
              <tr>
                <th className="py-1.5 px-2.5 text-start font-medium">{t('Device')}</th>
                <th className="py-1.5 px-2 text-start font-medium">RSSI</th>
                <th className="py-1.5 px-2 text-start font-medium">DL PHY</th>
                <th className="py-1.5 px-2 text-start font-medium">UL PHY</th>
                <th className="py-1.5 px-2.5 text-end font-medium">{t('Status')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5 rf-num">
              {!wifiHealth || wifiHealth.clients.length === 0 ? (
                <tr>
                  <td colSpan={5} dir="auto" className="py-6 text-center font-sans text-slate-500">
                    {t('Press Read 5 GHz Radio to inspect connected Wi-Fi clients.')}
                  </td>
                </tr>
              ) : (
                wifiHealth.clients.map((c, idx) => (
                  <tr key={`${c.mac_masked}-${idx}`} className={c.weak_signal ? 'bg-rose-500/10' : ''}>
                    <td className="py-1.5 px-2.5 font-sans text-slate-100">
                      <div>{c.hostname}</div>
                      <div className="rf-num text-[9px] text-slate-500">{c.mac_masked}</div>
                    </td>
                    <td className={`py-1.5 px-2 font-semibold ${c.weak_signal ? 'text-rose-300' : 'text-emerald-300'}`}>
                      {c.rssi_dbm != null ? `${c.rssi_dbm} dBm` : '--'}
                    </td>
                    <td className="py-1.5 px-2 text-sky-300">{c.dl_phy_mbps != null ? `${c.dl_phy_mbps}M` : '--'}</td>
                    <td className="py-1.5 px-2 text-cyan-300">{c.ul_phy_mbps != null ? `${c.ul_phy_mbps}M` : '--'}</td>
                    <td className="py-1.5 px-2.5 text-end font-sans">
                      {c.weak_signal ? (
                        <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-300 border border-rose-500/35">
                          <AlertTriangle className="w-3 h-3" strokeWidth={1.75} />
                          {t('Weak')}
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/35">
                          <Check className="w-3 h-3" strokeWidth={1.75} />
                          OK
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Safe 5 GHz Radio Controls */}
        <div className="rounded-lg bg-[#090C11] border border-white/10 p-2 flex flex-wrap items-center gap-2">
          <div className="flex-1 min-w-[140px]">
            <SwitchRow
              checked={Boolean(wifiHealth?.ofdma)}
              disabled={!connected || !caps.wifi_5ghz}
              onChange={(next) => actions.setWifi5ghzSettings(next, undefined, undefined)}
              label="OFDMA"
            />
          </div>
          <select
            value={bandwidth}
            aria-label={t('Width')}
            onChange={(e) => setBwChoice(e.target.value)}
            disabled={!connected || !caps.wifi_5ghz}
            className="h-7 rounded-md bg-[#0F141D] border border-white/10 px-2 text-[11px] text-slate-200 disabled:opacity-35"
          >
            {withCurrent(['Auto', '80MHz', '160MHz'], bandwidth).map((v) => (
              <option key={v} value={v} className="bg-slate-950">{v.replace('MHz', ' MHz')}</option>
            ))}
          </select>
          <select
            value={channel}
            aria-label={t('Channel')}
            onChange={(e) => setChChoice(e.target.value)}
            disabled={!connected || !caps.wifi_5ghz}
            className="h-7 rounded-md bg-[#0F141D] border border-white/10 px-2 text-[11px] text-slate-200 disabled:opacity-35"
          >
            {withCurrent(['Auto', '36', '44', '149'], channel).map((v) => (
              <option key={v} value={v} className="bg-slate-950">Ch {v}</option>
            ))}
          </select>
          <button
            type="button"
            disabled={!connected || !caps.wifi_5ghz || (bwChoice === null && chChoice === null)}
            onClick={() => {
              actions.setWifi5ghzSettings(undefined, bwChoice ?? undefined, chChoice ?? undefined);
              setBwChoice(null);
              setChChoice(null);
            }}
            className="h-7 px-3 rounded-md bg-blue-600 hover:bg-blue-500 disabled:opacity-35 text-[11px] font-semibold text-white transition-colors cursor-pointer"
          >
            {t('Apply')}
          </button>
        </div>
      </div>

      {/* Everything connected to the router */}
      <div className="lg:col-span-12 instrument-well rounded-xl p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold text-slate-100 flex items-center gap-1.5">
            <Smartphone className="w-3.5 h-3.5 text-cyan-400" strokeWidth={1.75} />
            {t('Connected devices')}
            {devices?.rows && <span className="rf-num text-slate-400">{devices.rows.length}</span>}
          </h2>
          <button type="button" disabled={!connected} onClick={actions.listDevices} className={BTN_GHOST}>
            <RefreshCw className="w-3 h-3" strokeWidth={1.75} />
            {devices ? t('Refresh') : t('Show devices')}
          </button>
        </div>
        {devices?.error && <p className="text-[11px] text-rose-300">{devices.error}</p>}
        {devices?.rows?.length === 0 && <p className="text-[11px] text-slate-500">{t('The router did not list any device.')}</p>}
        {devices?.rows && devices.rows.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-1.5">
            {devices.rows.map((d) => (
              <div key={d.mac || d.ip} className="rounded-lg bg-[#090C11] border border-white/10 px-2.5 py-1.5 text-[11px] flex items-center gap-2 min-w-0">
                {d.link === 'lan' ? (
                  <Network className="w-3.5 h-3.5 text-slate-400 shrink-0" strokeWidth={1.75} aria-label="LAN" />
                ) : (
                  <Wifi className="w-3.5 h-3.5 text-sky-400 shrink-0" strokeWidth={1.75} aria-label="Wi-Fi" />
                )}
                <div className="min-w-0 flex-1">
                  <div className="text-slate-100 truncate"><bdi>{d.name || t('Unnamed device')}</bdi></div>
                  <div className="rf-num text-[10px] text-slate-500 truncate text-start">{`${d.ip}  ${d.mac}`}</div>
                </div>
                {d.band && <span className="rf-num text-[10px] text-slate-400 shrink-0">{d.band}</span>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
