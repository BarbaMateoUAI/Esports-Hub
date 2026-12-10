export interface PublicTeam {
  id: number;
  name: string;
  country?: string | null;
  logo_url?: string | null;
}

export interface PlayerListItem {
  id: number;
  nickname: string;
  full_name: string;
  photo_url: string | null;
  country: string | null;
  roles_in_game: string[];
  current_team: PublicTeam | null;
}

export interface TeamPeriod {
  team: PublicTeam;
  start_date: string | null;
  end_date: string | null;
  is_current: boolean;
  days: number;
}

export interface PlayerMatch {
  match_id: number;
  scheduled_time: string | null;
  status: 'UPCOMING' | 'LIVE' | 'AWAITING_DEMO' | 'FINISHED';
  map_name: string | null;
  tournament_name: string | null;
  team: PublicTeam;
  opponent: PublicTeam;
  team_score: number | null;
  opponent_score: number | null;
  result: 'W' | 'L' | 'D' | null;
  has_stats: boolean;
  kills: number | null;
  deaths: number | null;
  assists: number | null;
  adr: number | null;
  hs_pct: number | null;
  rating: number | null;
}

export interface PlayerTotals {
  matches_with_stats: number;
  wins: number;
  draws: number;
  losses: number;
  kills: number;
  deaths: number;
  assists: number;
  kd: number | null;
  adr: number | null;
  hs_pct: number | null;
  kast: number | null;
  rating: number | null;
}

export interface PlayerProfileData {
  id: number;
  nickname: string;
  full_name: string;
  photo_url: string | null;
  country: string | null;
  age: number | null;
  roles_in_game: string[];
  current_team: PublicTeam | null;
  team_history: TeamPeriod[];
  matches: PlayerMatch[];
  totals: PlayerTotals;
}

/** "1 año y 3 meses", "5 meses", "12 días" */
export function formatDuration(days: number): string {
  if (days < 31) return `${days} ${days === 1 ? 'día' : 'días'}`;
  const totalMonths = Math.floor(days / 30.44);
  const years = Math.floor(totalMonths / 12);
  const months = totalMonths % 12;
  const y = years ? `${years} ${years === 1 ? 'año' : 'años'}` : '';
  const m = months ? `${months} ${months === 1 ? 'mes' : 'meses'}` : '';
  return [y, m].filter(Boolean).join(' y ');
}

export function formatShortDate(value: string | null) {
  if (!value) return '-';
  return new Date(value).toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

export const ROLE_LABEL: Record<string, string> = {
  Entry: 'Entry', AWP: 'AWPer', Support: 'Support', Lurker: 'Lurker', IGL: 'IGL', Coach: 'Coach', Analyst: 'Analista',
};
