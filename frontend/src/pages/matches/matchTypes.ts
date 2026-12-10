import { useEffect, useState } from 'react';
import api from '../../services/api';
import { useAuth } from '../../context/AuthContext';

export type MatchStatus = 'UPCOMING' | 'LIVE' | 'AWAITING_DEMO' | 'FINISHED';
export type DemoStatus = 'NO_DEMO' | 'PROCESSING' | 'PENDING_VALIDATION' | 'CONFIRMED' | 'ERROR';

export interface TeamSimple {
  id: number;
  name: string;
  country?: string | null;
  logo_url?: string | null;
}

export interface Tournament {
  id: number;
  name: string;
  start_date: string | null;
  end_date: string | null;
}

export interface ProSimple {
  id: number;
  nickname: string;
  full_name?: string | null;
  photo_url?: string | null;
}

export interface LineupEntry {
  team_id: number;
  pro: ProSimple;
}

export interface Match {
  id: number;
  tournament: Tournament | null;
  team_a: TeamSimple;
  team_b: TeamSimple;
  scheduled_time: string | null;
  map_name: string | null;
  status: MatchStatus;
  score_a: number | null;
  score_b: number | null;
  demo_status: DemoStatus;
}

export interface PlayerStat {
  pro: ProSimple;
  team_id: number | null;
  kills: number;
  deaths: number;
  assists: number;
  damage: number | null;
  adr: number | null;
  hs_pct: number | null;
  kast: number | null;
  rating: number | null;
}

export interface TeamStat {
  team_id: number;
  rounds_won: number | null;
  kills: number;
  deaths: number;
  assists: number;
  damage: number;
}

export interface MatchDetail extends Match {
  lineups: LineupEntry[];
  player_stats: PlayerStat[];
  team_stats: TeamStat[];
}

export interface DemoImport {
  id: number | null;
  status: DemoStatus;
  original_filename: string | null;
  error_message: string | null;
  demo_map_name: string | null;
  total_rounds: number | null;
  created_at: string | null;
  updated_at: string | null;
  confirmed_at: string | null;
}

export interface ParsedPlayer {
  id: number;
  parsed_name: string;
  kills: number;
  deaths: number;
  assists: number;
  damage: number;
  adr: number;
  hs_pct: number;
  kast: number | null;
  rating: number | null;
  pro_id: number | null;
  ignored: boolean;
  suggested: boolean;
}

export interface ParsedGroup {
  id: number;
  group_key: string;
  clan_name: string | null;
  starting_side: string | null;
  rounds_won: number | null;
  team_id: number | null;
  suggested: boolean;
  players: ParsedPlayer[];
}

export interface DemoValidation {
  demo_import: DemoImport;
  team_a: TeamSimple;
  team_b: TeamSimple;
  lineups: LineupEntry[];
  groups: ParsedGroup[];
  issues: { errors: string[]; warnings: string[] };
}

export const MATCH_STATUS_LABEL: Record<MatchStatus, string> = {
  UPCOMING: 'Próximo',
  LIVE: 'En juego',
  AWAITING_DEMO: 'Esperando demo',
  FINISHED: 'Terminado',
};

export const DEMO_STATUS_LABEL: Record<DemoStatus, string> = {
  NO_DEMO: 'Sin demo',
  PROCESSING: 'Procesando',
  PENDING_VALIDATION: 'Pendiente de validación',
  CONFIRMED: 'Confirmada',
  ERROR: 'Error',
};

export const MATCH_STATUS_STYLE: Record<MatchStatus, string> = {
  UPCOMING: 'bg-blue-500/10 text-blue-400 border-blue-500/30',
  LIVE: 'bg-red-500/10 text-red-400 border-red-500/30',
  AWAITING_DEMO: 'bg-yellow-500/10 text-yellow-300 border-yellow-500/30',
  FINISHED: 'bg-gray-500/10 text-gray-400 border-gray-500/30',
};

export const CS2_MAPS = ['de_mirage', 'de_inferno', 'de_nuke', 'de_ancient', 'de_anubis', 'de_dust2', 'de_train', 'de_overpass', 'de_vertigo'];

export function formatDate(value: string | null) {
  if (!value) return '-';
  return new Date(value).toLocaleDateString('es-AR', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' });
}

export function formatTime(value: string | null) {
  if (!value) return '-';
  return new Date(value).toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' });
}

/** Convierte una fecha ISO del backend al formato de <input type="datetime-local"> */
export function toInputDateTime(value: string | null) {
  return value ? value.slice(0, 16) : '';
}

export function errorMessage(err: any, fallback: string): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d: any) => d.msg).join('\n');
  if (detail?.errors) return detail.errors.join('\n');
  return fallback;
}

/**
 * Indica si el usuario puede gestionar partidos (Admin o permiso manage_matches).
 * Solo sirve para mostrar/ocultar la UI: el backend valida cada acción.
 */
export function useCanManageMatches() {
  const { token } = useAuth();
  const [canManage, setCanManage] = useState(false);

  useEffect(() => {
    if (!token) {
      setCanManage(false);
      return;
    }
    api.get('/matches/permissions')
      .then(res => setCanManage(!!res.data.can_manage))
      .catch(() => setCanManage(false));
  }, [token]);

  return canManage;
}
