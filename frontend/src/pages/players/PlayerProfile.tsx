import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CalendarRange, UserCircle } from 'lucide-react';
import api from '../../services/api';
import { errorMessage } from '../matches/matchTypes';
import { ROLE_LABEL, formatDuration, formatShortDate } from './playerTypes';
import type { PlayerProfileData } from './playerTypes';

const toISODate = (d: Date) => {
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
};

const PRESETS: { label: string; range: () => [string, string] }[] = [
  { label: 'Todo', range: () => ['', ''] },
  { label: 'Últimos 30 días', range: () => { const d = new Date(); d.setDate(d.getDate() - 30); return [toISODate(d), '']; } },
  { label: 'Últimos 3 meses', range: () => { const d = new Date(); d.setMonth(d.getMonth() - 3); return [toISODate(d), '']; } },
  { label: 'Este año', range: () => [`${new Date().getFullYear()}-01-01`, ''] },
];

const RESULT_STYLE: Record<string, string> = {
  W: 'text-green-400 bg-green-500/10',
  L: 'text-red-400 bg-red-500/10',
  D: 'text-gray-300 bg-gray-500/10',
};
const RESULT_LABEL: Record<string, string> = { W: 'V', L: 'D', D: 'E' };

const StatTile = ({ label, value, hint }: { label: string; value: string; hint?: string }) => (
  <div className="bg-[#13161b] border border-gray-800 rounded p-3">
    <div className="text-[11px] uppercase font-bold text-gray-500 tracking-wide">{label}</div>
    <div className="text-xl font-black text-white mt-1">{value}</div>
    {hint && <div className="text-[11px] text-gray-500">{hint}</div>}
  </div>
);

const fmt = (v: number | null | undefined, suffix = '') => (v === null || v === undefined ? '-' : `${v}${suffix}`);

export default function PlayerProfile() {
  const { id } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const dateFrom = searchParams.get('desde') || '';
  const dateTo = searchParams.get('hasta') || '';

  const [player, setPlayer] = useState<PlayerProfileData | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [loading, setLoading] = useState(true);
  const [filterError, setFilterError] = useState<string | null>(null);

  useEffect(() => {
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setFilterError('La fecha "desde" no puede ser posterior a la fecha "hasta".');
      return;
    }
    setFilterError(null);
    const params = new URLSearchParams();
    if (dateFrom) params.set('date_from', dateFrom);
    if (dateTo) params.set('date_to', dateTo);
    setLoading(true);
    api.get(`/players/${id}?${params.toString()}`)
      .then(res => setPlayer(res.data))
      .catch(err => {
        if (err?.response?.status === 404) setNotFound(true);
        else setFilterError(errorMessage(err, 'Error cargando el jugador'));
      })
      .finally(() => setLoading(false));
  }, [id, dateFrom, dateTo]);

  const setRange = (from: string, to: string) => {
    const next = new URLSearchParams();
    if (from) next.set('desde', from);
    if (to) next.set('hasta', to);
    setSearchParams(next, { replace: true });
  };

  if (notFound) return <div className="p-8 max-w-7xl mx-auto text-gray-400">Jugador no encontrado.</div>;
  if (!player) return <div className="p-8 max-w-7xl mx-auto text-gray-400">{filterError || 'Cargando...'}</div>;

  const t = player.totals;
  const inputCls = 'bg-[#0d1015] border border-gray-700 rounded px-3 py-1.5 text-sm text-white focus:border-hltv-accent outline-none [color-scheme:dark]';
  const filtered = !!(dateFrom || dateTo);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      <Link to="/players" className="inline-flex items-center gap-1 text-sm text-gray-400 hover:text-white">
        <ArrowLeft className="w-4 h-4" /> Jugadores
      </Link>

      {/* Datos públicos */}
      <section className="bg-[#1c2026] border border-gray-800 rounded-md p-6 flex flex-col sm:flex-row gap-6">
        <div className="w-40 h-40 rounded-md overflow-hidden bg-[#13161b] flex items-center justify-center flex-shrink-0 self-center sm:self-start">
          {player.photo_url
            ? <img src={player.photo_url} alt={player.nickname} className="w-full h-full object-cover" />
            : <UserCircle className="w-24 h-24 text-gray-700" />}
        </div>
        <div className="space-y-3 min-w-0">
          <div>
            <h1 className="text-3xl font-black text-white">{player.nickname}</h1>
            <div className="text-gray-400">{player.full_name}</div>
          </div>
          <dl className="grid grid-cols-2 md:grid-cols-4 gap-x-8 gap-y-2 text-sm">
            <div><dt className="text-xs uppercase text-gray-500 font-bold">Equipo actual</dt>
              <dd className="text-white flex items-center gap-1.5">
                {player.current_team?.logo_url && <img src={player.current_team.logo_url} alt="" className="w-4 h-4 object-contain" />}
                {player.current_team?.name || 'Sin equipo'}
              </dd>
            </div>
            <div><dt className="text-xs uppercase text-gray-500 font-bold">País</dt><dd className="text-white">{player.country || '-'}</dd></div>
            <div><dt className="text-xs uppercase text-gray-500 font-bold">Edad</dt><dd className="text-white">{player.age ?? '-'}</dd></div>
            <div><dt className="text-xs uppercase text-gray-500 font-bold">Rol</dt>
              <dd className="text-white">{player.roles_in_game.length ? player.roles_in_game.map(r => ROLE_LABEL[r] || r).join(', ') : '-'}</dd>
            </div>
          </dl>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Estadísticas con filtro de fecha */}
        <section className="lg:col-span-2 bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-white font-bold">Estadísticas {filtered ? 'del período' : 'totales'}</h2>
            {loading && <span className="text-xs text-gray-500">Actualizando...</span>}
          </div>

          <div className="flex flex-wrap items-end gap-2 bg-[#13161b] border border-gray-800 rounded p-3">
            <CalendarRange className="w-4 h-4 text-gray-500 mb-2" />
            <label className="text-xs text-gray-400 font-bold">Desde
              <input type="date" className={`${inputCls} block mt-1`} value={dateFrom} max={dateTo || undefined} onChange={e => setRange(e.target.value, dateTo)} />
            </label>
            <label className="text-xs text-gray-400 font-bold">Hasta
              <input type="date" className={`${inputCls} block mt-1`} value={dateTo} min={dateFrom || undefined} onChange={e => setRange(dateFrom, e.target.value)} />
            </label>
            <div className="flex flex-wrap gap-1 ml-auto">
              {PRESETS.map(p => {
                const [f, to] = p.range();
                const active = f === dateFrom && to === dateTo;
                return (
                  <button key={p.label} onClick={() => setRange(f, to)}
                    className={`text-xs font-bold px-2.5 py-1.5 rounded ${active ? 'bg-hltv-accent text-white' : 'bg-gray-800 text-gray-400 hover:text-white'}`}>
                    {p.label}
                  </button>
                );
              })}
            </div>
          </div>
          {filterError && <p className="text-sm text-red-300">{filterError}</p>}

          {t.matches_with_stats === 0 ? (
            <p className="text-sm text-gray-500">
              {filtered ? 'No hay partidos con estadísticas en este período.' : 'Todavía no tiene partidos con estadísticas confirmadas.'}
            </p>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <StatTile label="Rating" value={fmt(t.rating)} />
              <StatTile label="K/D" value={fmt(t.kd)} hint={`${t.kills} / ${t.deaths}`} />
              <StatTile label="ADR" value={fmt(t.adr)} />
              <StatTile label="HS%" value={fmt(t.hs_pct, '%')} />
              <StatTile label="KAST" value={fmt(t.kast, '%')} />
              <StatTile label="Asistencias" value={String(t.assists)} />
              <StatTile label="Partidos" value={String(t.matches_with_stats)} />
              <StatTile label="Récord" value={`${t.wins}V ${t.draws}E ${t.losses}D`} hint="Victorias · Empates · Derrotas" />
            </div>
          )}
        </section>

        {/* Historial de equipos */}
        <section className="bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-3">
          <h2 className="text-white font-bold">Equipos</h2>
          {player.team_history.length === 0 ? (
            <p className="text-sm text-gray-500">No formó parte de ningún equipo todavía.</p>
          ) : (
            <ol className="relative border-l border-gray-700 ml-2 space-y-4">
              {player.team_history.map((h, i) => (
                <li key={`${h.team.id}-${i}`} className="ml-4">
                  <span className={`absolute -left-1.5 mt-1.5 w-3 h-3 rounded-full ${h.is_current ? 'bg-hltv-accent' : 'bg-gray-600'}`} />
                  <div className="flex items-center gap-2">
                    {h.team.logo_url && <img src={h.team.logo_url} alt="" className="w-5 h-5 object-contain" />}
                    <span className="text-white font-bold">{h.team.name}</span>
                    {h.is_current && <span className="text-[10px] uppercase font-bold text-hltv-accent">Actual</span>}
                  </div>
                  <div className="text-xs text-gray-400">
                    {formatShortDate(h.start_date)} — {h.is_current ? 'presente' : formatShortDate(h.end_date)}
                  </div>
                  <div className="text-xs text-gray-500">{formatDuration(h.days)}</div>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>

      {/* Partidos jugados */}
      <section className="bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-3">
        <h2 className="text-white font-bold">Partidos jugados {filtered && <span className="text-gray-500 font-normal text-sm">(período filtrado)</span>}</h2>
        {player.matches.length === 0 ? (
          <p className="text-sm text-gray-500">{filtered ? 'No jugó partidos en este período.' : 'Todavía no jugó partidos.'}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-gray-500 uppercase bg-[#13161b]">
                <tr>
                  <th className="text-left px-3 py-2">Fecha</th>
                  <th className="text-left px-3 py-2">Partido</th>
                  <th className="px-3 py-2">Resultado</th>
                  <th className="px-3 py-2">K-D</th>
                  <th className="px-3 py-2">A</th>
                  <th className="px-3 py-2">ADR</th>
                  <th className="px-3 py-2">HS%</th>
                  <th className="px-3 py-2">Rating</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-800">
                {player.matches.map(m => (
                  <tr key={m.match_id} className="text-center text-gray-300 hover:bg-[#232830]">
                    <td className="text-left px-3 py-2 whitespace-nowrap">{formatShortDate(m.scheduled_time)}</td>
                    <td className="text-left px-3 py-2">
                      <Link to={`/matches/${m.match_id}`} className="hover:text-hltv-accent">
                        <span className="text-white font-medium">{m.team.name}</span>
                        <span className="text-gray-500"> vs </span>
                        <span className="text-white font-medium">{m.opponent.name}</span>
                      </Link>
                      <div className="text-xs text-gray-500">{[m.map_name, m.tournament_name].filter(Boolean).join(' · ')}</div>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {m.team_score !== null && m.opponent_score !== null ? (
                        <span className={`px-2 py-0.5 rounded font-bold ${m.result ? RESULT_STYLE[m.result] : 'text-gray-400'}`}>
                          {m.result ? `${RESULT_LABEL[m.result]} ` : ''}{m.team_score}:{m.opponent_score}
                        </span>
                      ) : '-'}
                    </td>
                    {m.has_stats ? (
                      <>
                        <td className={`px-3 py-2 ${(m.kills ?? 0) - (m.deaths ?? 0) >= 0 ? 'text-green-400' : 'text-red-400'}`}>{m.kills}-{m.deaths}</td>
                        <td className="px-3 py-2">{m.assists}</td>
                        <td className="px-3 py-2">{fmt(m.adr)}</td>
                        <td className="px-3 py-2">{fmt(m.hs_pct, '%')}</td>
                        <td className="px-3 py-2 font-bold text-white">{fmt(m.rating)}</td>
                      </>
                    ) : (
                      <td colSpan={5} className="px-3 py-2 text-xs text-gray-500">Sin estadísticas cargadas</td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
