import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Database, Download, LogIn, LogOut, RefreshCw, Search, ShieldAlert } from 'lucide-react';
import api from '../../services/api';
import { useAuth } from '../../context/AuthContext';

type AuditEvent = 'LOGIN' | 'LOGOUT' | 'LOGIN_FAILED' | 'DB_BACKUP';

interface AuditLog {
  id: number;
  user_id: number | null;
  email: string;
  event: AuditEvent;
  ip_address: string | null;
  user_agent: string | null;
  created_at: string;
}

const EVENT_INFO: Record<AuditEvent, { label: string; cls: string; Icon: typeof LogIn }> = {
  LOGIN: { label: 'Inicio de sesión', cls: 'text-green-300 bg-green-500/10', Icon: LogIn },
  LOGOUT: { label: 'Cierre de sesión', cls: 'text-blue-300 bg-blue-500/10', Icon: LogOut },
  LOGIN_FAILED: { label: 'Intento fallido', cls: 'text-red-300 bg-red-500/10', Icon: ShieldAlert },
  DB_BACKUP: { label: 'Backup de la base', cls: 'text-yellow-300 bg-yellow-500/10', Icon: Database },
};

/** Lee el nombre de archivo de Content-Disposition (el backend lo arma con fecha y hora). */
function filenameFrom(disposition: string | undefined): string {
  const match = disposition?.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  return match ? decodeURIComponent(match[1]) : `backup_${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, '')}.bak`;
}

const PAGE_SIZE = 50;

/** Resume el user-agent en "Navegador · Sistema" para que la tabla sea legible. */
function describeAgent(ua: string | null): string {
  if (!ua) return '-';
  const browser = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Chrome\//.test(ua) ? 'Chrome'
    : /Firefox\//.test(ua) ? 'Firefox' : /Safari\//.test(ua) ? 'Safari' : /python|curl|httpx/i.test(ua) ? 'Script' : 'Otro';
  const os = /Windows/.test(ua) ? 'Windows' : /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS'
    : /Mac OS/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : '';
  return [browser, os].filter(Boolean).join(' · ');
}

export default function AuditLogs() {
  const { roles } = useAuth();
  const isAdmin = !!roles?.includes('Admin');
  const [backingUp, setBackingUp] = useState(false);
  const [backupError, setBackupError] = useState<string | null>(null);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [event, setEvent] = useState<'' | AuditEvent>('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const fetchLogs = async () => {
    try {
      setLoading(true);
      setError(null);
      const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (appliedSearch.trim()) params.set('search', appliedSearch.trim());
      if (event) params.set('event', event);
      if (dateFrom) params.set('date_from', dateFrom);
      if (dateTo) params.set('date_to', dateTo);
      const res = await api.get(`/admin/audit?${params.toString()}`);
      setLogs(res.data.items);
      setTotal(res.data.total);
    } catch (err: any) {
      if (err?.response?.status === 403) setError('No tenés permiso para ver la auditoría (requiere el permiso "view_audit").');
      else setError(err?.response?.data?.detail || 'Error cargando los registros de auditoría');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchLogs(); }, [page, appliedSearch, event, dateFrom, dateTo]);

  const downloadBackup = async () => {
    if (!window.confirm('Se va a descargar una copia completa de la base de datos (incluye datos de usuarios y hashes de contraseñas). Guardala en un lugar seguro. ¿Continuar?')) return;
    try {
      setBackingUp(true);
      setBackupError(null);
      const res = await api.get('/admin/audit/backup', { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = filenameFrom(res.headers['content-disposition']);
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      fetchLogs(); // la descarga queda registrada en la auditoría
    } catch (err: any) {
      // Con responseType 'blob' el error JSON también llega como blob
      let detail: string | undefined;
      try { detail = JSON.parse(await err?.response?.data?.text())?.detail; } catch { /* sin detalle */ }
      setBackupError(detail || 'No se pudo generar el backup de la base de datos');
    } finally {
      setBackingUp(false);
    }
  };

  // Cualquier cambio de filtro vuelve a la primera página
  const updateFilter = (fn: () => void) => { fn(); setPage(1); };

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const inputCls = 'bg-[#0d1015] border border-gray-700 rounded px-3 py-2 text-sm text-white focus:border-hltv-accent outline-none [color-scheme:dark]';

  return (
    <div className="p-6 space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Auditoría</h1>
          <p className="text-xs text-gray-500">Inicios y cierres de sesión de los usuarios, intentos de inicio fallidos y descargas de backup.</p>
        </div>
        <div className="flex items-center gap-4">
          {isAdmin && (
            <button
              onClick={downloadBackup}
              disabled={backingUp}
              title="Descarga un archivo .bak con toda la base de datos (se restaura con pg_restore)"
              className="flex items-center gap-1.5 text-sm font-bold px-3 py-2 rounded bg-hltv-accent/10 text-hltv-accent hover:bg-hltv-accent hover:text-white disabled:opacity-50 disabled:cursor-wait"
            >
              {backingUp ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              {backingUp ? 'Generando backup...' : 'Descargar backup de la base'}
            </button>
          )}
          <button onClick={fetchLogs} className="flex items-center gap-1 text-sm font-bold text-gray-400 hover:text-white">
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Actualizar
          </button>
        </div>
      </div>

      {backupError && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-3 text-sm text-red-300 flex justify-between gap-3">
          <span>{backupError}</span>
          <button onClick={() => setBackupError(null)} className="text-red-300 hover:text-white font-bold">×</button>
        </div>
      )}

      <div className="flex flex-wrap gap-2 items-end bg-[#1c2026] border border-gray-800 rounded-lg p-3">
        <form onSubmit={e => { e.preventDefault(); updateFilter(() => setAppliedSearch(search)); }} className="relative">
          <Search className="w-4 h-4 text-gray-500 absolute left-3 top-1/2 -translate-y-1/2" />
          <input className={`${inputCls} pl-9 w-64`} placeholder="Buscar por email (Enter)" value={search} onChange={e => setSearch(e.target.value)} />
        </form>
        <select className={inputCls} value={event} onChange={e => updateFilter(() => setEvent(e.target.value as '' | AuditEvent))}>
          <option value="">Todos los eventos</option>
          <option value="LOGIN">Inicios de sesión</option>
          <option value="LOGOUT">Cierres de sesión</option>
          <option value="LOGIN_FAILED">Intentos fallidos</option>
          <option value="DB_BACKUP">Backups de la base</option>
        </select>
        <label className="text-xs text-gray-400 font-bold">Desde
          <input type="date" className={`${inputCls} block mt-1`} value={dateFrom} max={dateTo || undefined} onChange={e => updateFilter(() => setDateFrom(e.target.value))} />
        </label>
        <label className="text-xs text-gray-400 font-bold">Hasta
          <input type="date" className={`${inputCls} block mt-1`} value={dateTo} min={dateFrom || undefined} onChange={e => updateFilter(() => setDateTo(e.target.value))} />
        </label>
        {(appliedSearch || event || dateFrom || dateTo) && (
          <button
            onClick={() => updateFilter(() => { setSearch(''); setAppliedSearch(''); setEvent(''); setDateFrom(''); setDateTo(''); })}
            className="text-sm font-bold text-hltv-accent hover:text-white px-2 py-2"
          >
            Limpiar filtros
          </button>
        )}
      </div>

      {error ? (
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4 text-sm text-red-300">{error}</div>
      ) : (
        <div className="bg-[#1c2026] border border-gray-800 rounded-lg overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-xs text-gray-500 uppercase bg-[#13161b]">
              <tr>
                <th className="text-left px-4 py-3">Fecha y hora</th>
                <th className="text-left px-4 py-3">Evento</th>
                <th className="text-left px-4 py-3">Usuario</th>
                <th className="text-left px-4 py-3">IP</th>
                <th className="text-left px-4 py-3">Navegador</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {logs.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-6 text-center text-gray-500">{loading ? 'Cargando...' : 'No hay registros para estos filtros.'}</td></tr>
              ) : logs.map(log => {
                const info = EVENT_INFO[log.event];
                return (
                  <tr key={log.id} className="hover:bg-[#232830]">
                    <td className="px-4 py-2.5 text-gray-300 whitespace-nowrap">
                      {new Date(log.created_at).toLocaleString('es-AR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`inline-flex items-center gap-1.5 text-xs font-bold px-2 py-1 rounded ${info.cls}`}>
                        <info.Icon className="w-3.5 h-3.5" /> {info.label}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <button
                        onClick={() => updateFilter(() => { setSearch(log.email); setAppliedSearch(log.email); })}
                        className="text-white hover:text-hltv-accent" title="Ver solo este usuario"
                      >
                        {log.email}
                      </button>
                      {log.user_id === null && log.event === 'LOGIN_FAILED' && <span className="ml-2 text-[10px] text-gray-500 uppercase">email inexistente</span>}
                    </td>
                    <td className="px-4 py-2.5 text-gray-400 font-mono text-xs">{log.ip_address || '-'}</td>
                    <td className="px-4 py-2.5 text-gray-400 text-xs" title={log.user_agent || ''}>{describeAgent(log.user_agent)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {!error && total > 0 && (
        <div className="flex items-center justify-between text-sm text-gray-400">
          <span>{total} registro{total === 1 ? '' : 's'}</span>
          <div className="flex items-center gap-2">
            <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="p-1.5 rounded hover:bg-gray-800 disabled:opacity-30"><ChevronLeft className="w-4 h-4" /></button>
            <span>Página {page} de {totalPages}</span>
            <button disabled={page >= totalPages} onClick={() => setPage(p => p + 1)} className="p-1.5 rounded hover:bg-gray-800 disabled:opacity-30"><ChevronRight className="w-4 h-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}
