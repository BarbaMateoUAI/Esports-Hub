import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search, UserCircle } from 'lucide-react';
import api from '../../services/api';
import { errorMessage } from '../matches/matchTypes';
import { ROLE_LABEL } from './playerTypes';
import type { PlayerListItem } from './playerTypes';

export default function PlayersList() {
  const [players, setPlayers] = useState<PlayerListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [teamFilter, setTeamFilter] = useState('');

  const fetchPlayers = async () => {
    try {
      setLoading(true);
      setLoadError(null);
      const res = await api.get('/players');
      setPlayers(res.data);
    } catch (err: any) {
      setLoadError(err?.response
        ? errorMessage(err, 'Error cargando jugadores')
        : 'No se pudo conectar con el servidor. Verificá que el backend esté corriendo.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchPlayers(); }, []);

  const teams = useMemo(() => {
    const map = new Map<number, string>();
    players.forEach(p => p.current_team && map.set(p.current_team.id, p.current_team.name));
    return [...map.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  }, [players]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return players.filter(p => {
      if (term && !p.nickname.toLowerCase().includes(term) && !p.full_name.toLowerCase().includes(term)) return false;
      if (teamFilter === 'none') return !p.current_team;
      if (teamFilter) return String(p.current_team?.id) === teamFilter;
      return true;
    });
  }, [players, search, teamFilter]);

  const inputCls = 'bg-[#0d1015] border border-gray-700 rounded px-3 py-2 text-sm text-white focus:border-hltv-accent outline-none';

  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="flex flex-wrap justify-between items-center gap-4 mb-4">
        <h1 className="text-2xl font-bold border-l-4 border-hltv-accent pl-3 text-white">Jugadores</h1>
        <div className="flex flex-wrap gap-2">
          <div className="relative">
            <Search className="w-4 h-4 text-gray-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input className={`${inputCls} pl-9 w-56`} placeholder="Buscar por nick o nombre" value={search} onChange={e => setSearch(e.target.value)} />
          </div>
          <select className={inputCls} value={teamFilter} onChange={e => setTeamFilter(e.target.value)}>
            <option value="">Todos los equipos</option>
            {teams.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            <option value="none">Sin equipo</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="bg-[#1c2026] border border-gray-800 rounded-md p-6 text-center text-gray-400">Cargando...</div>
      ) : loadError ? (
        <div className="bg-[#1c2026] border border-red-500/30 rounded-md p-6 text-center text-red-300 space-y-3">
          <p>{loadError}</p>
          <button onClick={fetchPlayers} className="text-sm font-bold text-hltv-accent hover:text-white">Reintentar</button>
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-[#1c2026] border border-gray-800 rounded-md p-6 text-center text-gray-400">No se encontraron jugadores.</div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
          {filtered.map(p => (
            <Link
              key={p.id}
              to={`/players/${p.id}`}
              className="bg-[#1c2026] border border-gray-800 hover:border-hltv-accent rounded-md overflow-hidden transition-colors group"
            >
              <div className="aspect-square bg-[#13161b] flex items-center justify-center overflow-hidden">
                {p.photo_url
                  ? <img src={p.photo_url} alt={p.nickname} className="w-full h-full object-cover group-hover:scale-105 transition-transform" />
                  : <UserCircle className="w-20 h-20 text-gray-700" />}
              </div>
              <div className="p-3 space-y-1">
                <div className="text-white font-bold truncate">{p.nickname}</div>
                <div className="text-xs text-gray-500 truncate">{p.full_name}</div>
                <div className="flex items-center gap-1.5 text-xs text-gray-400 min-h-[1.25rem]">
                  {p.current_team?.logo_url && <img src={p.current_team.logo_url} alt="" className="w-4 h-4 object-contain" />}
                  <span className="truncate">{p.current_team?.name || 'Sin equipo'}</span>
                </div>
                {p.roles_in_game.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {p.roles_in_game.map(r => (
                      <span key={r} className="text-[10px] uppercase font-bold text-hltv-accent bg-hltv-accent/10 px-1.5 py-0.5 rounded">{ROLE_LABEL[r] || r}</span>
                    ))}
                  </div>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
