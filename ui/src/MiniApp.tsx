import { useEffect, useMemo, useState } from 'react';
import { waitForPyWebView } from './api';
import { SERIES_4G, SERIES_5G } from './components/Charts';
import { createTranslator } from './i18nExtra';
import type { BootstrapData, ConnectionState, SignalData } from './types';

/** The small always-on-top window (index.html#mini). */
export function MiniApp() {
  const [boot, setBoot] = useState<BootstrapData | null>(null);
  const [connection, setConnection] = useState<ConnectionState | null>(null);
  const [signal, setSignal] = useState<SignalData | null>(null);

  useEffect(() => {
    window.__mawjaDispatch = (event, payload) => {
      if (event === 'signal') setSignal(payload as SignalData | null);
      if (event === 'connection') setConnection(payload as ConnectionState);
    };
    void waitForPyWebView().then(async ({ api }) => {
      const data = (await api?.get_bootstrap())?.data;
      if (!data) return;
      document.documentElement.lang = data.language;
      document.documentElement.dir = data.dir;
      setBoot(data);
      setConnection(data.connection);
      setSignal(data.signal);
    });
    return () => {
      delete window.__mawjaDispatch;
    };
  }, []);

  const t = useMemo(() => createTranslator(boot?.language ?? 'en', boot?.translations ?? { en: {}, ar: {}, es: {} }), [boot]);

  if (!connection?.connected || !signal) {
    return (
      <div className="h-full flex items-center justify-center bg-[#090C11] text-xs text-slate-400">
        {connection?.status === 'reconnecting' ? t('Reconnecting...') : t('Not connected')}
      </div>
    );
  }

  const links = [
    { name: '4G', color: SERIES_4G, rsrp: signal.rsrp_4g_num, sinr: signal.sinr_4g_num },
    { name: '5G', color: SERIES_5G, rsrp: signal.nr_active ? signal.rsrp_5g_num : null, sinr: signal.nr_active ? signal.sinr_5g_num : null },
  ];
  return (
    <div className="h-full bg-[#090C11] p-2.5 flex flex-col gap-2 overflow-hidden">
      <div className="flex items-center justify-between gap-2 text-[11px]">
        <bdi dir="ltr" className="font-semibold text-slate-100 truncate">{signal.band_disp}</bdi>
        <span className="text-slate-400 shrink-0">{t(signal.quality)}</span>
      </div>
      <div className="grid grid-cols-2 gap-2 flex-1">
        {links.map((l) => (
          <div key={l.name} className="rounded-lg bg-[#141B27] border border-white/10 px-2.5 py-1.5 flex flex-col justify-center" dir="ltr">
            <span className="flex items-center gap-1.5 text-[10px] text-slate-400">
              <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: l.rsrp == null ? '#475569' : l.color }} />
              {l.name}
            </span>
            <span className="text-xl font-semibold text-slate-50 leading-tight">{l.rsrp ?? '--'}</span>
            <span className="text-[10px] text-slate-400">{`dBm · SINR ${l.sinr ?? '--'}`}</span>
          </div>
        ))}
      </div>
      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-300" dir="ltr">
        <span className="rf-num">{`↓ ${signal.rx_formatted ?? '--'}`}</span>
        <span className="rf-num">{`↑ ${signal.tx_formatted ?? '--'}`}</span>
      </div>
    </div>
  );
}
