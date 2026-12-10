import { useEffect, useState } from 'react';
import api from '../../services/api';
import { Plus, X } from 'lucide-react';
import { CS2_MAPS, errorMessage } from './matchTypes';
import type { TeamSimple, Tournament } from './matchTypes';

interface Props {
  onCreated: () => void;
}

export default function CreateMatchForm({ onCreated }: Props) {
  const [open, setOpen] = useState(false);
  const [teams, setTeams] = useState<TeamSimple[]>([]);
  const [tournaments, setTournaments] = useState<Tournament[]>([]);
  const [teamA, setTeamA] = useState('');
  const [teamB, setTeamB] = useState('');
  const [scheduled, setScheduled] = useState('');
  const [tournamentId, setTournamentId] = useState('');
  const [mapName, setMapName] = useState('');
  const [saving, setSaving] = useState(false);

  const [newTournament, setNewTournament] = useState(false);
  const [tName, setTName] = useState('');
  const [tStart, setTStart] = useState('');
  const [tEnd, setTEnd] = useState('');

  useEffect(() => {
    if (!open) return;
    Promise.all([api.get('/teams'), api.get('/matches/tournaments')])
      .then(([t, tr]) => {
        setTeams(t.data);
        setTournaments(tr.data);
      })
      .catch(err => alert(errorMessage(err, 'Error cargando equipos o torneos')));
  }, [open]);

  const reset = () => {
    setTeamA(''); setTeamB(''); setScheduled(''); setTournamentId(''); setMapName('');
    setNewTournament(false); setTName(''); setTStart(''); setTEnd('');
  };

  const handleCreateTournament = async () => {
    if (!tName.trim()) return alert('El torneo necesita un nombre');
    try {
      const res = await api.post('/matches/tournaments', {
        name: tName,
        start_date: tStart ? `${tStart}T00:00:00` : null,
        end_date: tEnd ? `${tEnd}T00:00:00` : null,
      });
      setTournaments([res.data, ...tournaments]);
      setTournamentId(String(res.data.id));
      setNewTournament(false); setTName(''); setTStart(''); setTEnd('');
    } catch (err: any) {
      alert(errorMessage(err, 'Error creando el torneo'));
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!teamA || !teamB || !scheduled) return alert('Elegí ambos equipos y la fecha y hora');
    if (teamA === teamB) return alert('Los dos equipos no pueden ser el mismo');
    try {
      setSaving(true);
      await api.post('/matches', {
        team_a_id: Number(teamA),
        team_b_id: Number(teamB),
        scheduled_time: scheduled,
        tournament_id: tournamentId ? Number(tournamentId) : null,
        map_name: mapName || null,
      });
      reset();
      setOpen(false);
      onCreated();
    } catch (err: any) {
      alert(errorMessage(err, 'Error creando el partido'));
    } finally {
      setSaving(false);
    }
  };

  const inputCls = 'w-full bg-[#0d1015] border border-gray-700 rounded px-3 py-2 text-sm text-white focus:border-hltv-accent outline-none';

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="flex items-center gap-2 bg-hltv-accent hover:bg-hltv-accentHover text-white px-4 py-2 rounded font-bold text-sm transition-colors"
      >
        <Plus className="w-4 h-4" /> Nuevo partido
      </button>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="basis-full bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-4 shadow-lg">
      <div className="flex justify-between items-center">
        <h2 className="text-white font-bold">Cargar partido</h2>
        <button type="button" onClick={() => { reset(); setOpen(false); }} className="text-gray-400 hover:text-white">
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Equipo A *</label>
          <select className={inputCls} value={teamA} onChange={e => setTeamA(e.target.value)}>
            <option value="">Seleccionar...</option>
            {teams.map(t => <option key={t.id} value={t.id} disabled={String(t.id) === teamB}>{t.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Equipo B *</label>
          <select className={inputCls} value={teamB} onChange={e => setTeamB(e.target.value)}>
            <option value="">Seleccionar...</option>
            {teams.map(t => <option key={t.id} value={t.id} disabled={String(t.id) === teamA}>{t.name}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Fecha y hora *</label>
          <input type="datetime-local" className={inputCls} value={scheduled} onChange={e => setScheduled(e.target.value)} />
        </div>
        <div>
          <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Mapa (opcional)</label>
          <select className={inputCls} value={mapName} onChange={e => setMapName(e.target.value)}>
            <option value="">Sin definir</option>
            {CS2_MAPS.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
        <div className="md:col-span-2">
          <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Torneo (opcional)</label>
          <div className="flex gap-2">
            <select className={inputCls} value={tournamentId} onChange={e => setTournamentId(e.target.value)}>
              <option value="">Sin torneo</option>
              {tournaments.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
            <button type="button" onClick={() => setNewTournament(!newTournament)} className="px-3 text-sm font-bold text-hltv-accent hover:text-white whitespace-nowrap">
              + Torneo
            </button>
          </div>
        </div>
      </div>

      {newTournament && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-2 items-end bg-[#13161b] p-3 rounded border border-gray-800">
          <input className={inputCls} placeholder="Nombre del torneo" value={tName} onChange={e => setTName(e.target.value)} />
          <input type="date" className={inputCls} value={tStart} onChange={e => setTStart(e.target.value)} title="Inicio" />
          <input type="date" className={inputCls} value={tEnd} onChange={e => setTEnd(e.target.value)} title="Fin" />
          <button type="button" onClick={handleCreateTournament} className="bg-gray-700 hover:bg-gray-600 text-white rounded px-3 py-2 text-sm font-bold">
            Crear torneo
          </button>
        </div>
      )}

      <p className="text-xs text-gray-500">La alineación se inicializa con el plantel actual de cada equipo; podés ajustarla desde el detalle del partido.</p>

      <div className="flex justify-end">
        <button disabled={saving} className="bg-hltv-accent hover:bg-hltv-accentHover disabled:opacity-50 text-white px-5 py-2 rounded font-bold text-sm">
          {saving ? 'Creando...' : 'Crear partido'}
        </button>
      </div>
    </form>
  );
}
