import { useEffect, useMemo, useRef, useState } from 'react';
import api from '../../services/api';
import { AlertTriangle, CheckCircle, XCircle } from 'lucide-react';
import { errorMessage } from './matchTypes';
import type { DemoValidation as DemoValidationData } from './matchTypes';

interface Props {
  matchId: number;
  lineupVersion: number;
  onConfirmed: () => void;
}

const IGNORE = 'ignore';
const EXPECTED_PLAYERS = 5;

export default function DemoValidation({ matchId, lineupVersion, onConfirmed }: Props) {
  const [data, setData] = useState<DemoValidationData | null>(null);
  const [groupTeams, setGroupTeams] = useState<Record<number, string>>({});
  const [playerValues, setPlayerValues] = useState<Record<number, string>>({});
  const [step, setStep] = useState<1 | 2>(1);
  const [saving, setSaving] = useState(false);
  const [serverErrors, setServerErrors] = useState<string[]>([]);

  // Última selección local (sin guardar), para no perderla al recargar por un cambio de alineación
  const localRef = useRef({ groupTeams, playerValues });
  localRef.current = { groupTeams, playerValues };

  const load = async (keepLocal = false) => {
    try {
      const res = await api.get(`/matches/${matchId}/demo/validation`);
      applyData(res.data, keepLocal);
    } catch (err: any) {
      alert(errorMessage(err, 'Error cargando la validación'));
    }
  };

  /**
   * keepLocal: conserva lo que el admin eligió y todavía no guardó, siempre que siga siendo válido
   * con la alineación nueva; el resto se completa con lo guardado o sugerido por el servidor.
   */
  const applyData = (d: DemoValidationData, keepLocal = false) => {
    const prev = localRef.current;
    const lineupIds: Record<string, Set<string>> = {};
    d.lineups.forEach(l => { (lineupIds[String(l.team_id)] ||= new Set()).add(String(l.pro.id)); });

    const gt: Record<number, string> = {};
    d.groups.forEach(g => {
      gt[g.id] = keepLocal && prev.groupTeams[g.id] ? prev.groupTeams[g.id] : g.team_id ? String(g.team_id) : '';
    });

    const pv: Record<number, string> = {};
    const used = new Set<string>();
    const isValid = (groupId: number, v: string | undefined) =>
      !!v && (v === IGNORE || !!lineupIds[gt[groupId]]?.has(v));

    // 1) Selecciones locales que siguen siendo válidas
    if (keepLocal) {
      d.groups.forEach(g => g.players.forEach(p => {
        const local = prev.playerValues[p.id];
        if (isValid(g.id, local) && (local === IGNORE || !used.has(local))) {
          pv[p.id] = local;
          if (local !== IGNORE) used.add(local);
        }
      }));
    }
    // 2) Lo guardado o sugerido por el servidor, sin repetir jugadores ya elegidos
    d.groups.forEach(g => g.players.forEach(p => {
      if (pv[p.id] !== undefined) return;
      const server = p.ignored ? IGNORE : p.pro_id ? String(p.pro_id) : '';
      if (isValid(g.id, server) && (server === IGNORE || !used.has(server))) {
        pv[p.id] = server;
        if (server !== IGNORE) used.add(server);
      } else {
        pv[p.id] = '';
      }
    }));

    setData(d);
    setGroupTeams(gt);
    setPlayerValues(pv);
  };

  useEffect(() => { load(lineupVersion > 0); }, [matchId, lineupVersion]);

  const teamsById = useMemo(() => {
    if (!data) return {} as Record<number, string>;
    return { [data.team_a.id]: data.team_a.name, [data.team_b.id]: data.team_b.name };
  }, [data]);

  const lineupByTeam = useMemo(() => {
    const map: Record<string, { id: number; nickname: string }[]> = {};
    data?.lineups.forEach(l => {
      (map[String(l.team_id)] ||= []).push({ id: l.pro.id, nickname: l.pro.nickname });
    });
    return map;
  }, [data]);

  // Validaciones en vivo (el backend vuelve a validar al confirmar)
  const { errors, warnings } = useMemo(() => {
    const errs: string[] = [];
    const warns: string[] = [];
    if (!data) return { errors: errs, warnings: warns };

    const assigned = data.groups.map(g => groupTeams[g.id]).filter(Boolean);
    data.groups.forEach(g => {
      if (!groupTeams[g.id]) errs.push(`El grupo ${g.group_key} no tiene equipo asignado.`);
      if (g.players.length !== EXPECTED_PLAYERS) {
        warns.push(`El grupo ${g.group_key} tiene ${g.players.length} jugadores detectados (se esperaban ${EXPECTED_PLAYERS}).`);
      }
    });
    if (new Set(assigned).size !== assigned.length) errs.push('Los dos grupos no pueden asignarse al mismo equipo.');

    const seen: Record<string, string> = {};
    data.groups.forEach(g => g.players.forEach(p => {
      const v = playerValues[p.id];
      if (!v) errs.push(`'${p.parsed_name}' debe asignarse a un jugador o marcarse como "ignorar".`);
      else if (v !== IGNORE) {
        if (seen[v]) errs.push(`Un mismo jugador está asignado a '${seen[v]}' y a '${p.parsed_name}'.`);
        else seen[v] = p.parsed_name;
        const lineup = lineupByTeam[groupTeams[g.id]] || [];
        if (groupTeams[g.id] && !lineup.some(l => String(l.id) === v)) {
          errs.push(`'${p.parsed_name}' está asignado a un jugador fuera de la alineación de su equipo.`);
        }
      }
    }));
    return { errors: errs, warnings: warns };
  }, [data, groupTeams, playerValues, lineupByTeam]);

  const teamErrors = errors.filter(e => e.includes('grupo'));

  const buildPayload = () => ({
    groups: (data?.groups || []).map(g => ({ group_id: g.id, team_id: groupTeams[g.id] ? Number(groupTeams[g.id]) : null })),
    players: (data?.groups || []).flatMap(g => g.players.map(p => {
      const v = playerValues[p.id];
      return { parsed_player_id: p.id, pro_id: v && v !== IGNORE ? Number(v) : null, ignored: v === IGNORE };
    })),
  });

  const handleGroupTeamChange = (groupId: number, teamId: string) => {
    if (!data) return;
    const next = { ...groupTeams, [groupId]: teamId };
    // Con dos equipos, asignar uno implica el otro para el grupo restante
    const other = data.groups.find(g => g.id !== groupId);
    if (other && teamId) {
      const otherTeam = [data.team_a.id, data.team_b.id].find(id => String(id) !== teamId);
      if (!next[other.id] || next[other.id] === teamId) next[other.id] = String(otherTeam);
    }
    // Si cambia el equipo, las asignaciones a jugadores de otra alineación dejan de ser válidas
    const nextPlayers = { ...playerValues };
    data.groups.forEach(g => {
      if (next[g.id] !== groupTeams[g.id]) {
        const lineup = lineupByTeam[next[g.id]] || [];
        g.players.forEach(p => {
          const v = nextPlayers[p.id];
          if (v && v !== IGNORE && !lineup.some(l => String(l.id) === v)) nextPlayers[p.id] = '';
        });
      }
    });
    setGroupTeams(next);
    setPlayerValues(nextPlayers);
  };

  const saveDraft = async () => {
    try {
      setSaving(true);
      const res = await api.put(`/matches/${matchId}/demo/assignments`, buildPayload());
      applyData(res.data);
      setServerErrors([]);
    } catch (err: any) {
      alert(errorMessage(err, 'Error guardando la asignación'));
    } finally {
      setSaving(false);
    }
  };

  const goToStep2 = async () => {
    if (teamErrors.length) return;
    // Guardamos la asignación de equipos y recargamos para obtener sugerencias con la alineación correcta
    try {
      setSaving(true);
      const payload = buildPayload();
      const res = await api.put(`/matches/${matchId}/demo/assignments`, { groups: payload.groups, players: [] });
      const d: DemoValidationData = res.data;
      setData(d);
      // Mantener lo que el admin ya eligió; completar con sugerencias donde esté vacío
      const pv = { ...playerValues };
      d.groups.forEach(g => g.players.forEach(p => {
        if (!pv[p.id] && p.pro_id) pv[p.id] = String(p.pro_id);
      }));
      setPlayerValues(pv);
      setStep(2);
    } catch (err: any) {
      alert(errorMessage(err, 'Error guardando los equipos'));
    } finally {
      setSaving(false);
    }
  };

  const confirm = async () => {
    if (errors.length) return;
    if (warnings.length && !window.confirm(`Advertencias:\n\n${warnings.join('\n')}\n\n¿Confirmar de todos modos?`)) return;
    try {
      setSaving(true);
      await api.post(`/matches/${matchId}/demo/confirm`, buildPayload());
      setServerErrors([]);
      onConfirmed();
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      if (detail?.errors) setServerErrors(detail.errors);
      else alert(errorMessage(err, 'Error confirmando la validación'));
    } finally {
      setSaving(false);
    }
  };

  if (!data) return <div className="text-gray-400 text-sm">Cargando validación...</div>;

  const selectCls = 'bg-[#0d1015] border border-gray-700 rounded px-2 py-1.5 text-sm text-white focus:border-hltv-accent outline-none';
  const usedValues = new Set(Object.values(playerValues).filter(v => v && v !== IGNORE));

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm">
        <button onClick={() => setStep(1)} className={`px-3 py-1 rounded font-bold ${step === 1 ? 'bg-hltv-accent text-white' : 'bg-gray-800 text-gray-400'}`}>
          1. Asignar equipos
        </button>
        <span className="text-gray-600">›</span>
        <button onClick={goToStep2} disabled={teamErrors.length > 0} className={`px-3 py-1 rounded font-bold disabled:opacity-40 ${step === 2 ? 'bg-hltv-accent text-white' : 'bg-gray-800 text-gray-400'}`}>
          2. Asignar jugadores
        </button>
        {data.demo_import.demo_map_name && (
          <span className="ml-auto text-xs text-gray-500">Mapa en la demo: {data.demo_import.demo_map_name} · {data.demo_import.total_rounds} rondas</span>
        )}
      </div>

      {step === 1 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data.groups.map(g => (
            <div key={g.id} className="bg-[#13161b] border border-gray-800 rounded p-4 space-y-3">
              <div className="flex justify-between items-start">
                <div>
                  <div className="text-white font-bold">Grupo {g.group_key} {g.clan_name && <span className="text-hltv-accent">· {g.clan_name}</span>}</div>
                  <div className="text-xs text-gray-500">
                    Arrancó como {g.starting_side?.toUpperCase() || '?'} · {g.rounds_won ?? '?'} rondas ganadas · {g.players.length} jugadores
                  </div>
                </div>
                {g.suggested && groupTeams[g.id] === String(g.team_id) && (
                  <span className="text-[10px] uppercase font-bold text-yellow-400 bg-yellow-500/10 px-2 py-0.5 rounded">Sugerido</span>
                )}
              </div>
              <ul className="text-sm text-gray-300 space-y-0.5">
                {g.players.map(p => <li key={p.id}>{p.parsed_name} <span className="text-gray-500 text-xs">({p.kills}/{p.deaths})</span></li>)}
              </ul>
              <select className={`${selectCls} w-full`} value={groupTeams[g.id] || ''} onChange={e => handleGroupTeamChange(g.id, e.target.value)}>
                <option value="">¿Qué equipo es?</option>
                <option value={data.team_a.id}>{data.team_a.name}</option>
                <option value={data.team_b.id}>{data.team_b.name}</option>
              </select>
            </div>
          ))}
        </div>
      )}

      {step === 2 && (
        <div className="space-y-4">
          {data.groups.map(g => {
            const lineup = lineupByTeam[groupTeams[g.id]] || [];
            return (
              <div key={g.id} className="bg-[#13161b] border border-gray-800 rounded overflow-hidden">
                <div className="px-4 py-2 bg-[#1c2026] text-sm font-bold text-white">
                  Grupo {g.group_key} → {teamsById[Number(groupTeams[g.id])] || 'sin equipo'}
                </div>
                <table className="w-full text-sm">
                  <thead className="text-xs text-gray-500 uppercase">
                    <tr>
                      <th className="text-left px-4 py-2">Nombre en la demo</th>
                      <th className="px-2 py-2">K</th>
                      <th className="px-2 py-2">D</th>
                      <th className="px-2 py-2">Daño</th>
                      <th className="text-left px-4 py-2">Jugador de la web</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-800">
                    {g.players.map(p => {
                      const value = playerValues[p.id] || '';
                      const isSuggestion = p.suggested && value === String(p.pro_id);
                      return (
                        <tr key={p.id}>
                          <td className="px-4 py-2 text-white font-medium">{p.parsed_name}</td>
                          <td className="px-2 py-2 text-center text-gray-300">{p.kills}</td>
                          <td className="px-2 py-2 text-center text-gray-300">{p.deaths}</td>
                          <td className="px-2 py-2 text-center text-gray-300">{p.damage}</td>
                          <td className="px-4 py-2">
                            <div className="flex items-center gap-2">
                              <select className={selectCls} value={value} onChange={e => setPlayerValues({ ...playerValues, [p.id]: e.target.value })}>
                                <option value="">Sin asignar</option>
                                {lineup.map(l => (
                                  <option key={l.id} value={l.id} disabled={usedValues.has(String(l.id)) && value !== String(l.id)}>
                                    {l.nickname}{usedValues.has(String(l.id)) && value !== String(l.id) ? ' (ya asignado)' : ''}
                                  </option>
                                ))}
                                <option value={IGNORE}>Ignorar</option>
                              </select>
                              {isSuggestion && <span className="text-[10px] uppercase font-bold text-yellow-400">Sugerido</span>}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
                {lineup.length === 0 && (
                  <p className="px-4 py-2 text-xs text-yellow-400">La alineación de este equipo está vacía: agregá jugadores en la sección Alineaciones.</p>
                )}
              </div>
            );
          })}
        </div>
      )}

      {warnings.length > 0 && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded p-3 text-sm text-yellow-300 space-y-1">
          {warnings.map(w => <div key={w} className="flex gap-2"><AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />{w}</div>)}
        </div>
      )}
      {(step === 2 ? [...new Set([...errors, ...serverErrors])] : teamErrors).length > 0 && (
        <div className="bg-red-500/10 border border-red-500/30 rounded p-3 text-sm text-red-300 space-y-1">
          {(step === 2 ? [...new Set([...errors, ...serverErrors])] : teamErrors).map(e => (
            <div key={e} className="flex gap-2"><XCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />{e}</div>
          ))}
        </div>
      )}

      <div className="flex justify-end gap-2">
        {step === 1 ? (
          <button onClick={goToStep2} disabled={saving || teamErrors.length > 0} className="bg-hltv-accent hover:bg-hltv-accentHover disabled:opacity-40 text-white px-4 py-2 rounded font-bold text-sm">
            Siguiente
          </button>
        ) : (
          <>
            <button onClick={saveDraft} disabled={saving} className="bg-gray-700 hover:bg-gray-600 disabled:opacity-40 text-white px-4 py-2 rounded font-bold text-sm">
              Guardar borrador
            </button>
            <button onClick={confirm} disabled={saving || errors.length > 0} className="flex items-center gap-2 bg-green-600 hover:bg-green-500 disabled:opacity-40 text-white px-4 py-2 rounded font-bold text-sm">
              <CheckCircle className="w-4 h-4" /> Confirmar stats
            </button>
          </>
        )}
      </div>
    </div>
  );
}
