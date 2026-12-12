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
  weapon_kills: { weapon: string; kills: number }[];
  matches_with_weapon_data: number;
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

/** Nombre interno del juego -> nombre que ve el jugador */
export const WEAPON_LABEL: Record<string, string> = {
  ak47: 'AK-47', m4a1: 'M4A4', m4a1_silencer: 'M4A1-S', awp: 'AWP', ssg08: 'SSG 08', scar20: 'SCAR-20', g3sg1: 'G3SG1',
  famas: 'FAMAS', galilar: 'Galil AR', aug: 'AUG', sg556: 'SG 553',
  mp9: 'MP9', mac10: 'MAC-10', mp7: 'MP7', mp5sd: 'MP5-SD', ump45: 'UMP-45', p90: 'P90', bizon: 'PP-Bizon',
  nova: 'Nova', xm1014: 'XM1014', mag7: 'MAG-7', sawedoff: 'Sawed-Off', m249: 'M249', negev: 'Negev',
  deagle: 'Desert Eagle', revolver: 'R8 Revolver', glock: 'Glock-18', usp_silencer: 'USP-S', hkp2000: 'P2000',
  p250: 'P250', fiveseven: 'Five-SeveN', tec9: 'Tec-9', cz75a: 'CZ75-Auto', elite: 'Dual Berettas',
  knife: 'Cuchillo', taser: 'Zeus x27', hegrenade: 'Granada HE', inferno: 'Molotov / Incendiaria',
  molotov: 'Molotov', incgrenade: 'Incendiaria', flashbang: 'Flashbang', smokegrenade: 'Humo', decoy: 'Señuelo',
  world: 'Caída / Mundo',
};
export const weaponLabel = (w: string) => WEAPON_LABEL[w] || w.toUpperCase();

/** "de_mirage" -> "Mirage" */
export function mapLabel(map: string | null): string {
  if (!map) return 'Sin mapa';
  const name = map.replace(/^(de|cs|ar)_/i, '').replace(/_/g, ' ');
  return name.replace(/\b\w/g, c => c.toUpperCase());
}

/** Kills y muertes sumadas por mapa (solo partidos con estadísticas), de más a menos partidos jugados. */
export function killsDeathsByMap(matches: PlayerMatch[]) {
  const byMap = new Map<string, { name: string; Kills: number; Muertes: number; partidos: number }>();
  for (const m of matches) {
    if (!m.has_stats) continue;
    const name = mapLabel(m.map_name);
    const row = byMap.get(name) ?? { name, Kills: 0, Muertes: 0, partidos: 0 };
    row.Kills += m.kills ?? 0;
    row.Muertes += m.deaths ?? 0;
    row.partidos += 1;
    byMap.set(name, row);
  }
  return [...byMap.values()].sort((a, b) => b.partidos - a.partidos || a.name.localeCompare(b.name));
}

export const ROLE_LABEL: Record<string, string> = {
  Entry: 'Entry', AWP: 'AWPer', Support: 'Support', Lurker: 'Lurker', IGL: 'IGL', Coach: 'Coach', Analyst: 'Analista',
};
