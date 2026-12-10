import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import api from '../../services/api';
import { ArrowLeft, Edit, Play, Flag, RotateCcw, Trash2 } from 'lucide-react';
import DemoPanel from './DemoPanel';
import LineupEditor from './LineupEditor';
import {
  CS2_MAPS, MATCH_STATUS_LABEL, MATCH_STATUS_STYLE, errorMessage, formatDate, formatTime,
  toInputDateTime, useCanManageMatches,
} from './matchTypes';
import type { MatchDetail as MatchDetailData, Tournament } from './matchTypes';

export default function MatchDetail() {
  const { id } = useParams();
  const matchId = Number(id);
  const navigate = useNavigate();
  const canManage = useCanManageMatches();

  const [match, setMatch] = useState<MatchDetailData | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [editingInfo, setEditingInfo] = useState(false);
  const [editingLineup, setEditingLineup] = useState(false);
  // Cambia cada vez que se guarda la alineación, para que la validación de la demo la vuelva a leer
  const [lineupVersion, setLineupVersion] = useState(0);
  const [tournaments, setTournaments] = useState<Tournament[]>([]);
  const [form, setForm] = useState({ scheduled_time: '', map_name: '', tournament_id: '' });
  const [score, setScore] = useState({ a: '', b: '' });

  const fetchMatch = async () => {
    try {
      const res = await api.get(`/matches/${matchId}`);
      setMatch(res.data);
      setScore({ a: res.data.score_a ?? '', b: res.data.score_b ?? '' });
    } catch (err: any) {
      if (err?.response?.status === 404) setNotFound(true);
      else alert(errorMessage(err, 'Error cargando el partido'));
    }
  };

  useEffect(() => { fetchMatch(); }, [matchId]);

  const startEditInfo = async () => {
    if (!match) return;
    setForm({
      scheduled_time: toInputDateTime(match.scheduled_time),
      map_name: match.map_name || '',
      tournament_id: match.tournament ? String(match.tournament.id) : '',
    });
    try {
      const res = await api.get('/matches/tournaments');
      setTournaments(res.data);
    } catch { /* el select queda solo con el torneo actual */ }
    setEditingInfo(true);
  };

  const saveInfo = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.patch(`/matches/${matchId}`, {
        scheduled_time: form.scheduled_time,
        map_name: form.map_name || null,
        tournament_id: form.tournament_id ? Number(form.tournament_id) : null,
      });
      setMatch(res.data);
      setEditingInfo(false);
    } catch (err: any) {
      alert(errorMessage(err, 'Error guardando el partido'));
    }
  };

  const changeStatus = async (status: string) => {
    try {
      const res = await api.patch(`/matches/${matchId}/status`, { status });
      setMatch(res.data);
    } catch (err: any) {
      alert(errorMessage(err, 'Error cambiando el estado'));
    }
  };

  const saveScore = async () => {
    if (score.a === '' || score.b === '') return alert('Completá el resultado de ambos equipos');
    try {
      const res = await api.patch(`/matches/${matchId}`, { score_a: Number(score.a), score_b: Number(score.b) });
      setMatch(res.data);
    } catch (err: any) {
      alert(errorMessage(err, 'Error guardando el resultado'));
    }
  };

  const deleteMatch = async () => {
    if (!window.confirm('¿Eliminar este partido? Se borrarán su alineación, demo y estadísticas.')) return;
    try {
      await api.delete(`/matches/${matchId}`);
      navigate('/');
    } catch (err: any) {
      alert(errorMessage(err, 'Error eliminando el partido'));
    }
  };

  if (notFound) return <div className="p-8 max-w-7xl mx-auto text-gray-400">Partido no encontrado.</div>;
  if (!match) return <div className="p-8 max-w-7xl mx-auto text-gray-400">Cargando...</div>;

  const teamStat = (teamId: number) => match.team_stats.find(t => t.team_id === teamId);
  const demoScore = match.team_stats.length === 2
    ? { a: teamStat(match.team_a.id)?.rounds_won, b: teamStat(match.team_b.id)?.rounds_won }
    : null;
  const inputCls = 'w-full bg-[#0d1015] border border-gray-700 rounded px-3 py-2 text-sm text-white focus:border-hltv-accent outline-none';

  const lineupOf = (teamId: number) => match.lineups.filter(l => l.team_id === teamId);
  const statsOf = (teamId: number) => match.player_stats.filter(s => s.team_id === teamId);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      <Link to={match.status === 'FINISHED' ? '/resultados' : '/'} className="inline-flex items-center gap-1 text-sm text-gray-400 hover:text-white">
        <ArrowLeft className="w-4 h-4" /> Volver
      </Link>

      {/* Cabecera */}
      <section className="bg-[#1c2026] border border-gray-800 rounded-md p-6">
        <div className="flex flex-wrap justify-between items-center gap-2 text-sm text-gray-400 mb-4">
          <span>{match.tournament?.name || 'Partido amistoso'}</span>
          <span className={`px-2 py-0.5 rounded border font-bold text-xs ${MATCH_STATUS_STYLE[match.status]}`}>{MATCH_STATUS_LABEL[match.status]}</span>
        </div>
        <div className="flex items-center justify-center gap-6 md:gap-12">
          {[match.team_a, match.team_b].map((t, i) => (
            <div key={t.id} className={`flex flex-col items-center gap-2 flex-1 ${i === 1 ? 'order-3' : ''}`}>
              {t.logo_url
                ? <img src={t.logo_url} alt={t.name} className="w-16 h-16 object-contain" />
                : <div className="w-16 h-16 rounded bg-gray-700 flex items-center justify-center font-bold text-gray-300">{t.name.slice(0, 2).toUpperCase()}</div>}
              <span className="text-white font-bold text-lg text-center">{t.name}</span>
            </div>
          ))}
          <div className="order-2 text-center">
            <div className="text-3xl font-black text-white font-mono">
              {match.score_a !== null && match.score_b !== null ? `${match.score_a} : ${match.score_b}` : 'vs'}
            </div>
            <div className="text-sm text-white mt-2">{formatTime(match.scheduled_time)}</div>
            <div className="text-xs text-gray-500 capitalize">{formatDate(match.scheduled_time)}</div>
            {match.map_name && <div className="text-xs text-hltv-accent mt-1">{match.map_name}</div>}
          </div>
        </div>
      </section>

      {/* Gestión (solo admin / manage_matches) */}
      {canManage && (
        <section className="bg-[#1c2026] border border-hltv-accent/40 rounded-md p-5 space-y-4">
          <div className="flex flex-wrap justify-between items-center gap-2">
            <h2 className="text-white font-bold">Gestión del partido</h2>
            <div className="flex flex-wrap gap-2">
              {match.status === 'UPCOMING' && (
                <button onClick={() => changeStatus('LIVE')} className="flex items-center gap-1 bg-red-600 hover:bg-red-500 text-white px-3 py-1.5 rounded text-sm font-bold">
                  <Play className="w-4 h-4" /> Pasar a "En juego"
                </button>
              )}
              {match.status === 'LIVE' && (
                <>
                  <button onClick={() => changeStatus('UPCOMING')} className="flex items-center gap-1 bg-gray-700 hover:bg-gray-600 text-white px-3 py-1.5 rounded text-sm font-bold">
                    <RotateCcw className="w-4 h-4" /> Volver a "Próximo"
                  </button>
                  <button onClick={() => changeStatus('FINISHED')} className="flex items-center gap-1 bg-green-600 hover:bg-green-500 text-white px-3 py-1.5 rounded text-sm font-bold">
                    <Flag className="w-4 h-4" /> Finalizar
                  </button>
                </>
              )}
              {match.status === 'FINISHED' && (
                <button onClick={() => changeStatus('LIVE')} className="flex items-center gap-1 bg-gray-700 hover:bg-gray-600 text-white px-3 py-1.5 rounded text-sm font-bold">
                  <RotateCcw className="w-4 h-4" /> Volver a "En juego"
                </button>
              )}
              <button onClick={startEditInfo} className="flex items-center gap-1 bg-gray-700 hover:bg-gray-600 text-white px-3 py-1.5 rounded text-sm font-bold">
                <Edit className="w-4 h-4" /> Editar datos
              </button>
              <button onClick={deleteMatch} className="flex items-center gap-1 bg-red-500/10 hover:bg-red-500/20 text-red-300 px-3 py-1.5 rounded text-sm font-bold">
                <Trash2 className="w-4 h-4" /> Eliminar
              </button>
            </div>
          </div>

          {editingInfo && (
            <form onSubmit={saveInfo} className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end bg-[#13161b] p-4 rounded border border-gray-800">
              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Fecha y hora</label>
                <input type="datetime-local" required className={inputCls} value={form.scheduled_time} onChange={e => setForm({ ...form, scheduled_time: e.target.value })} />
              </div>
              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Mapa</label>
                <select className={inputCls} value={form.map_name} onChange={e => setForm({ ...form, map_name: e.target.value })}>
                  <option value="">Sin definir</option>
                  {CS2_MAPS.map(m => <option key={m} value={m}>{m}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-gray-400 uppercase mb-1">Torneo</label>
                <select className={inputCls} value={form.tournament_id} onChange={e => setForm({ ...form, tournament_id: e.target.value })}>
                  <option value="">Sin torneo</option>
                  {tournaments.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
                </select>
              </div>
              <div className="flex gap-2 justify-end">
                <button type="button" onClick={() => setEditingInfo(false)} className="px-3 py-2 text-sm font-bold text-gray-400 hover:text-white">Cancelar</button>
                <button className="bg-hltv-accent hover:bg-hltv-accentHover text-white px-4 py-2 rounded font-bold text-sm">Guardar</button>
              </div>
            </form>
          )}

          <div className="flex flex-wrap items-end gap-3 bg-[#13161b] p-4 rounded border border-gray-800">
            <div>
              <label className="block text-xs font-bold text-gray-400 uppercase mb-1">{match.team_a.name}</label>
              <input type="number" min={0} className={`${inputCls} w-24`} value={score.a} onChange={e => setScore({ ...score, a: e.target.value })} />
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-400 uppercase mb-1">{match.team_b.name}</label>
              <input type="number" min={0} className={`${inputCls} w-24`} value={score.b} onChange={e => setScore({ ...score, b: e.target.value })} />
            </div>
            <button onClick={saveScore} className="bg-hltv-accent hover:bg-hltv-accentHover text-white px-4 py-2 rounded font-bold text-sm">Guardar resultado</button>
            {demoScore && demoScore.a != null && demoScore.b != null && (
              <button
                onClick={() => setScore({ a: String(demoScore.a), b: String(demoScore.b) })}
                className="text-sm font-bold text-hltv-accent hover:text-white"
              >
                Usar rondas de la demo ({demoScore.a} : {demoScore.b})
              </button>
            )}
          </div>
        </section>
      )}

      {/* Alineaciones */}
      <section className="bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-3">
        <div className="flex justify-between items-center">
          <h2 className="text-white font-bold">Alineaciones</h2>
          {canManage && !editingLineup && (
            <button onClick={() => setEditingLineup(true)} className="flex items-center gap-1 text-sm font-bold text-hltv-accent hover:text-white">
              <Edit className="w-4 h-4" /> Ajustar alineación
            </button>
          )}
        </div>
        {editingLineup ? (
          <LineupEditor match={match} onCancel={() => setEditingLineup(false)} onSaved={() => { setEditingLineup(false); setLineupVersion(v => v + 1); fetchMatch(); }} />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[match.team_a, match.team_b].map(t => (
              <div key={t.id}>
                <div className="text-sm text-gray-400 font-bold mb-2">{t.name}</div>
                {lineupOf(t.id).length === 0 ? (
                  <p className="text-sm text-gray-500">Sin jugadores cargados.</p>
                ) : (
                  <ul className="space-y-1">
                    {lineupOf(t.id).map(l => (
                      <li key={l.pro.id} className="text-sm bg-[#13161b] rounded px-3 py-1.5 text-white">
                        {l.pro.nickname} <span className="text-gray-500 text-xs">{l.pro.full_name}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Estadísticas confirmadas (públicas) */}
      {match.player_stats.length > 0 && (
        <section className="bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-4">
          <h2 className="text-white font-bold">Estadísticas</h2>
          {[match.team_a, match.team_b].map(t => (
            <div key={t.id} className="overflow-x-auto">
              <div className="text-sm text-gray-400 font-bold mb-2">
                {t.name}
                {teamStat(t.id)?.rounds_won != null && <span className="ml-2 text-gray-500">· {teamStat(t.id)?.rounds_won} rondas</span>}
              </div>
              <table className="w-full text-sm">
                <thead className="text-xs text-gray-500 uppercase bg-[#13161b]">
                  <tr>
                    <th className="text-left px-3 py-2">Jugador</th>
                    <th className="px-3 py-2">K</th>
                    <th className="px-3 py-2">D</th>
                    <th className="px-3 py-2">A</th>
                    <th className="px-3 py-2">+/-</th>
                    <th className="px-3 py-2">ADR</th>
                    <th className="px-3 py-2">HS%</th>
                    <th className="px-3 py-2">KAST</th>
                    <th className="px-3 py-2">Rating</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800">
                  {statsOf(t.id).map(s => (
                    <tr key={s.pro.id} className="text-center text-gray-300">
                      <td className="text-left px-3 py-2 text-white font-medium">{s.pro.nickname}</td>
                      <td className="px-3 py-2">{s.kills}</td>
                      <td className="px-3 py-2">{s.deaths}</td>
                      <td className="px-3 py-2">{s.assists}</td>
                      <td className={`px-3 py-2 ${s.kills - s.deaths >= 0 ? 'text-green-400' : 'text-red-400'}`}>{s.kills - s.deaths > 0 ? '+' : ''}{s.kills - s.deaths}</td>
                      <td className="px-3 py-2">{s.adr ?? '-'}</td>
                      <td className="px-3 py-2">{s.hs_pct != null ? `${s.hs_pct}%` : '-'}</td>
                      <td className="px-3 py-2">{s.kast != null ? `${s.kast}%` : '-'}</td>
                      <td className="px-3 py-2 font-bold text-white">{s.rating ?? '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </section>
      )}

      {canManage && <DemoPanel matchId={matchId} lineupVersion={lineupVersion} onChanged={fetchMatch} />}
    </div>
  );
}
