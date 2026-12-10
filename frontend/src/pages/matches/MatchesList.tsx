import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../../services/api';
import CreateMatchForm from './CreateMatchForm';
import { MATCH_STATUS_LABEL, MATCH_STATUS_STYLE, errorMessage, formatDate, formatTime, useCanManageMatches } from './matchTypes';
import type { Match, MatchStatus } from './matchTypes';

interface Props {
  title: string;
  statuses: MatchStatus[];
  emptyText: string;
  allowCreate?: boolean;
}

const TeamBadge = ({ name, logo, align }: { name: string; logo?: string | null; align: 'left' | 'right' }) => (
  <div className={`flex items-center gap-3 flex-1 min-w-0 ${align === 'right' ? 'flex-row-reverse text-right' : ''}`}>
    {logo ? (
      <img src={logo} alt={name} className="w-8 h-8 object-contain flex-shrink-0" />
    ) : (
      <div className="w-8 h-8 rounded bg-gray-700 flex items-center justify-center text-xs font-bold text-gray-300 flex-shrink-0">
        {name.slice(0, 2).toUpperCase()}
      </div>
    )}
    <span className="font-bold text-white truncate">{name}</span>
  </div>
);

export default function MatchesList({ title, statuses, emptyText, allowCreate = false }: Props) {
  const canManage = useCanManageMatches();
  const [matches, setMatches] = useState<Match[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const fetchMatches = useCallback(async () => {
    try {
      setLoading(true);
      setLoadError(null);
      const params = new URLSearchParams();
      statuses.forEach(s => params.append('status', s));
      const res = await api.get(`/matches?${params.toString()}`);
      setMatches(res.data);
    } catch (err: any) {
      setLoadError(err?.response
        ? errorMessage(err, 'Error cargando partidos')
        : 'No se pudo conectar con el servidor. Verificá que el backend esté corriendo.');
    } finally {
      setLoading(false);
    }
  }, [statuses.join(',')]);

  useEffect(() => { fetchMatches(); }, [fetchMatches]);

  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="flex flex-wrap justify-between items-center mb-4 gap-4">
        <h1 className="text-2xl font-bold border-l-4 border-hltv-accent pl-3 text-white">{title}</h1>
        {allowCreate && canManage && <CreateMatchForm onCreated={fetchMatches} />}
      </div>

      {loading ? (
        <div className="bg-[#1c2026] border border-gray-800 rounded-md p-6 text-center text-gray-400 shadow-lg">Cargando...</div>
      ) : loadError ? (
        <div className="bg-[#1c2026] border border-red-500/30 rounded-md p-6 text-center text-red-300 shadow-lg space-y-3">
          <p>{loadError}</p>
          <button onClick={fetchMatches} className="text-sm font-bold text-hltv-accent hover:text-white">Reintentar</button>
        </div>
      ) : matches.length === 0 ? (
        <div className="bg-[#1c2026] border border-gray-800 rounded-md p-6 text-center text-gray-400 shadow-lg">{emptyText}</div>
      ) : (
        <div className="bg-[#1c2026] border border-gray-800 rounded-md shadow-lg divide-y divide-gray-800">
          {matches.map(m => (
            <Link key={m.id} to={`/matches/${m.id}`} className="flex flex-col md:flex-row md:items-center gap-3 px-4 py-3 hover:bg-[#232830] transition-colors">
              <div className="md:w-36 flex-shrink-0">
                <div className="text-white font-bold text-sm">{formatTime(m.scheduled_time)}</div>
                <div className="text-xs text-gray-500 capitalize">{formatDate(m.scheduled_time)}</div>
              </div>
              <div className="flex items-center gap-4 flex-1 min-w-0">
                <TeamBadge name={m.team_a.name} logo={m.team_a.logo_url} align="right" />
                <span className="text-gray-400 font-mono text-sm w-16 text-center flex-shrink-0">
                  {m.score_a !== null && m.score_b !== null ? `${m.score_a} - ${m.score_b}` : 'vs'}
                </span>
                <TeamBadge name={m.team_b.name} logo={m.team_b.logo_url} align="left" />
              </div>
              <div className="md:w-56 flex-shrink-0 flex md:justify-end items-center gap-2 text-xs">
                {m.map_name && <span className="text-gray-400">{m.map_name}</span>}
                {m.tournament && <span className="text-gray-500 truncate max-w-[8rem]">{m.tournament.name}</span>}
                <span className={`px-2 py-0.5 rounded border font-bold ${MATCH_STATUS_STYLE[m.status]}`}>{MATCH_STATUS_LABEL[m.status]}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
