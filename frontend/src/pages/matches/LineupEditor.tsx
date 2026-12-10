import { useEffect, useState } from 'react';
import api from '../../services/api';
import { X } from 'lucide-react';
import { errorMessage } from './matchTypes';
import type { MatchDetail } from './matchTypes';

interface PlayerOption {
  id: number;
  nickname: string;
  full_name: string | null;
  current_team_id: number | null;
  current_team_name: string | null;
}

interface Props {
  match: MatchDetail;
  onSaved: () => void;
  onCancel: () => void;
}

export default function LineupEditor({ match, onSaved, onCancel }: Props) {
  const [players, setPlayers] = useState<PlayerOption[]>([]);
  const [lineA, setLineA] = useState<number[]>(match.lineups.filter(l => l.team_id === match.team_a.id).map(l => l.pro.id));
  const [lineB, setLineB] = useState<number[]>(match.lineups.filter(l => l.team_id === match.team_b.id).map(l => l.pro.id));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get('/matches/players')
      .then(res => setPlayers(res.data))
      .catch(err => alert(errorMessage(err, 'Error cargando jugadores')));
  }, []);

  const byId = Object.fromEntries(players.map(p => [p.id, p]));
  const nameOf = (id: number) => byId[id]?.nickname || match.lineups.find(l => l.pro.id === id)?.pro.nickname || `#${id}`;
  const used = new Set([...lineA, ...lineB]);

  const save = async () => {
    try {
      setSaving(true);
      await api.put(`/matches/${match.id}/lineup`, { team_a_pro_ids: lineA, team_b_pro_ids: lineB });
      onSaved();
    } catch (err: any) {
      alert(errorMessage(err, 'Error guardando la alineación'));
    } finally {
      setSaving(false);
    }
  };

  const column = (teamName: string, teamId: number, ids: number[], setIds: (v: number[]) => void) => (
    <div className="bg-[#13161b] border border-gray-800 rounded p-4 space-y-2">
      <div className="text-white font-bold">{teamName} <span className="text-xs text-gray-500">({ids.length})</span></div>
      {ids.map(id => (
        <div key={id} className="flex justify-between items-center text-sm bg-[#1c2026] rounded px-3 py-1.5">
          <span className="text-gray-200">{nameOf(id)}</span>
          <button onClick={() => setIds(ids.filter(x => x !== id))} className="text-gray-500 hover:text-red-400">
            <X className="w-4 h-4" />
          </button>
        </div>
      ))}
      <select
        className="w-full bg-[#0d1015] border border-gray-700 rounded px-2 py-1.5 text-sm text-white"
        value=""
        onChange={e => e.target.value && setIds([...ids, Number(e.target.value)])}
      >
        <option value="">+ Agregar jugador</option>
        {[...players]
          .sort((a, b) => Number(b.current_team_id === teamId) - Number(a.current_team_id === teamId))
          .map(p => (
            <option key={p.id} value={p.id} disabled={used.has(p.id)}>
              {p.nickname}{p.current_team_name ? ` (${p.current_team_name})` : ' (sin equipo)'}
            </option>
          ))}
      </select>
    </div>
  );

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {column(match.team_a.name, match.team_a.id, lineA, setLineA)}
        {column(match.team_b.name, match.team_b.id, lineB, setLineB)}
      </div>
      <div className="flex justify-end gap-2">
        <button onClick={onCancel} className="px-4 py-2 rounded text-sm font-bold text-gray-400 hover:text-white">Cancelar</button>
        <button onClick={save} disabled={saving} className="bg-hltv-accent hover:bg-hltv-accentHover disabled:opacity-50 text-white px-4 py-2 rounded font-bold text-sm">
          {saving ? 'Guardando...' : 'Guardar alineación'}
        </button>
      </div>
    </div>
  );
}
