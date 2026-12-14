import { Fragment, useEffect, useState } from 'react';
import { ArrowRight, ChevronDown, ChevronLeft, ChevronRight, RefreshCw, Search } from 'lucide-react';
import api from '../../services/api';

type TableName = 'contracts' | 'transfer_offers';
type Operation = 'INSERT' | 'UPDATE' | 'DELETE' | 'SNAPSHOT';

interface FieldChange { field: string; old: unknown; new: unknown; }

interface DataChange {
  id: number;
  table_name: TableName;
  record_id: number;
  record_label: string;
  operation: Operation;
  action: string;
  user_id: number | null;
  user_email: string;
  changed_at: string;
  changes: FieldChange[];
}

const PAGE_SIZE = 50;

const FIELD_LABELS: Record<string, string> = {
  status: 'Estado', salary: 'Salario', duration_months: 'Duración (meses)', buyout_clause: 'Cláusula de rescisión',
  start_date: 'Inicio', end_date: 'Fin', amount: 'Monto del traspaso', proposed_salary: 'Salario propuesto',
  proposed_duration_months: 'Duración propuesta (meses)', proposed_buyout_clause: 'Cláusula propuesta',
  team_id: 'Equipo', from_team_id: 'Equipo de origen', to_team_id: 'Equipo de destino', pro_id: 'Jugador',
  transfer_offer_id: 'Oferta de traspaso', is_renegotiation: 'Renegociación', is_deleted: 'Dado de baja',
};

const STATUS_LABELS: Record<string, string> = {
  PENDING: 'Pendiente', ACTIVE: 'Activo', FINISHED: 'Finalizado', REJECTED: 'Rechazado',
  COUNTER_OFFER: 'Contraoferta', ACCEPTED: 'Aceptada', NEGOTIATING: 'En negociación',
};

const MONEY_FIELDS = new Set(['salary', 'buyout_clause', 'amount', 'proposed_salary', 'proposed_buyout_clause']);

const ACTION_CLS: Record<string, string> = {
  'Estado inicial': 'text-gray-300 bg-gray-500/15',
  'Alta': 'text-green-300 bg-green-500/10',
  'Modificación': 'text-blue-300 bg-blue-500/10',
  'Baja lógica': 'text-orange-300 bg-orange-500/10',
  'Recuperación': 'text-teal-300 bg-teal-500/10',
  'Eliminación definitiva': 'text-red-300 bg-red-500/10',
};

function formatValue(field: string, value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'boolean') return value ? 'Sí' : 'No';
  if (field === 'status' && typeof value === 'string') return STATUS_LABELS[value] || value;
  if (MONEY_FIELDS.has(field) && typeof value === 'number') return `$${value.toLocaleString('es-AR', { maximumFractionDigits: 2 })}`;
  if ((field === 'start_date' || field === 'end_date') && typeof value === 'string') return new Date(value).toLocaleDateString('es-AR');
  if (field.endsWith('_id') && typeof value === 'number') return `#${value}`;
  return String(value);
}

const formatDateTime = (iso: string) => new Date(iso).toLocaleString('es-AR', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
});

/** Trazabilidad de elementos críticos: altas, modificaciones y bajas de contratos y ofertas con sus valores originales y nuevos. */
export default function DataChangeLogs() {
  const [items, setItems] = useState<DataChange[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());

  const [tableName, setTableName] = useState<'' | TableName>('');
  const [operation, setOperation] = useState<'' | Operation>('');
  const [recordId, setRecordId] = useState('');
  const [search, setSearch] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const fetchChanges = async () => {
    try {
      setLoading(true);
      setError(null);
      const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
      if (tableName) params.set('table_name', tableName);
      if (operation) params.set('operation', operation);
      if (recordId) params.set('record_id', recordId);
      if (appliedSearch.trim()) params.set('search', appliedSearch.trim());
      if (dateFrom) params.set('date_from', dateFrom);
      if (dateTo) params.set('date_to', dateTo);
      const res = await api.get(`/admin/audit/changes?${params.toString()}`);
      setItems(res.data.items);
      setTotal(res.data.total);
    } catch (err: any) {
      if (err?.response?.status === 403) setError('No tenés permiso para ver la auditoría (requiere el permiso "view_audit").');
      else setError(err?.response?.data?.detail || 'Error cargando la trazabilidad');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchChanges(); }, [page, tableName, operation, recordId, appliedSearch, dateFrom, dateTo]);

  const updateFilter = (fn: () => void) => { fn(); setPage(1); };
  const toggle = (id: number) => setExpanded(prev => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });
  const showHistory = (c: DataChange) => updateFilter(() => { setTableName(c.table_name); setRecordId(String(c.record_id)); });

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const inputCls = 'bg-[#0d1015] border border-gray-700 rounded px-3 py-2 text-sm text-white focus:border-hltv-accent outline-none [color-scheme:dark]';
  const hasFilters = tableName || operation || recordId || appliedSearch || dateFrom || dateTo;

  return (
    <div className="p-6 space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Trazabilidad</h1>
          <p className="text-xs text-gray-500">Altas, modificaciones y bajas de contratos y ofertas de traspaso, con quién las hizo, cuándo y los valores originales y nuevos.</p>
        </div>
        <button onClick={fetchChanges} className="flex items-center gap-1 text-sm font-bold text-gray-400 hover:text-white">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Actualizar
        </button>
      </div>

      <div className="flex flex-wrap gap-2 items-end bg-[#1c2026] border border-gray-800 rounded-lg p-3">
        <select className={inputCls} value={tableName} onChange={e => updateFilter(() => { setTableName(e.target.value as '' | TableName); setRecordId(''); })}>
          <option value="">Contratos y ofertas</option>
          <option value="contracts">Contratos</option>
          <option value="transfer_offers">Ofertas de traspaso</option>
        </select>
        <select className={inputCls} value={operation} onChange={e => updateFilter(() => setOperation(e.target.value as '' | Operation))}>
          <option value="">Todas las acciones</option>
          <option value="INSERT">Altas</option>
          <option value="UPDATE">Modificaciones y bajas lógicas</option>
          <option value="DELETE">Eliminaciones definitivas</option>
          <option value="SNAPSHOT">Estado inicial</option>
        </select>
        <form onSubmit={e => { e.preventDefault(); updateFilter(() => setAppliedSearch(search)); }} className="relative">
          <Search className="w-4 h-4 text-gray-500 absolute left-3 top-1/2 -translate-y-1/2" />
          <input className={`${inputCls} pl-9 w-44`} placeholder="Usuario (Enter)" value={search} onChange={e => setSearch(e.target.value)} />
        </form>
        <label className="text-xs text-gray-400 font-bold">Desde
          <input type="date" className={`${inputCls} block mt-1`} value={dateFrom} max={dateTo || undefined} onChange={e => updateFilter(() => setDateFrom(e.target.value))} />
        </label>
        <label className="text-xs text-gray-400 font-bold">Hasta
          <input type="date" className={`${inputCls} block mt-1`} value={dateTo} min={dateFrom || undefined} onChange={e => updateFilter(() => setDateTo(e.target.value))} />
        </label>
        {recordId && (
          <span className="text-xs font-bold text-hltv-accent bg-hltv-accent/10 rounded px-2 py-2">
            Historial {tableName === 'transfer_offers' ? 'de la oferta' : 'del contrato'} #{recordId}
          </span>
        )}
        {hasFilters && (
          <button
            onClick={() => updateFilter(() => { setTableName(''); setOperation(''); setRecordId(''); setSearch(''); setAppliedSearch(''); setDateFrom(''); setDateTo(''); })}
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
                <th className="w-8" />
                <th className="text-left px-4 py-3">Fecha y hora</th>
                <th className="text-left px-4 py-3">Acción</th>
                <th className="text-left px-4 py-3">Elemento</th>
                <th className="text-left px-4 py-3">Usuario</th>
                <th className="text-left px-4 py-3">Cambios</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {items.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-6 text-center text-gray-500">{loading ? 'Cargando...' : hasFilters ? 'No hay cambios registrados para estos filtros.' : 'Todavía no hay cambios registrados.'}</td></tr>
              ) : items.map(c => {
                const open = expanded.has(c.id);
                const summary = c.operation === 'UPDATE'
                  ? c.changes.map(ch => FIELD_LABELS[ch.field] || ch.field).join(', ')
                  : `${c.changes.length} campos ${c.operation === 'DELETE' ? 'eliminados' : 'registrados'}`;
                return (
                  <Fragment key={c.id}>
                    <tr className="hover:bg-[#232830] cursor-pointer" onClick={() => toggle(c.id)}>
                      <td className="pl-3 text-gray-500"><ChevronDown className={`w-4 h-4 transition-transform ${open ? '' : '-rotate-90'}`} /></td>
                      <td className="px-4 py-2.5 text-gray-300 whitespace-nowrap">{formatDateTime(c.changed_at)}</td>
                      <td className="px-4 py-2.5">
                        <span className={`text-xs font-bold px-2 py-1 rounded whitespace-nowrap ${ACTION_CLS[c.action] || 'text-gray-300 bg-gray-500/10'}`}>{c.action}</span>
                      </td>
                      <td className="px-4 py-2.5">
                        <button onClick={e => { e.stopPropagation(); showHistory(c); }} className="text-white hover:text-hltv-accent text-left" title="Ver el historial completo de este elemento">
                          {c.record_label}
                        </button>
                      </td>
                      <td className="px-4 py-2.5 text-gray-300">
                        {c.user_email}
                        {c.user_id === null && c.user_email.startsWith('db:') && <span className="ml-2 text-[10px] text-gray-500 uppercase">fuera de la app</span>}
                      </td>
                      <td className="px-4 py-2.5 text-gray-400 text-xs">{summary}</td>
                    </tr>
                    {open && (
                      <tr className="bg-[#13161b]">
                        <td />
                        <td colSpan={5} className="px-4 py-3">
                          <table className="text-xs w-full max-w-2xl table-fixed">
                            <thead className="text-gray-500 uppercase">
                              <tr>
                                <th className="text-left py-1 pr-4 w-48">Campo</th>
                                <th className="text-left py-1 pr-4 w-52">Valor original</th>
                                <th className="w-8" />
                                <th className="text-left py-1">Valor nuevo</th>
                              </tr>
                            </thead>
                            <tbody>
                              {c.changes.map(ch => (
                                <tr key={ch.field}>
                                  <td className="py-1 pr-4 text-gray-400 font-bold">{FIELD_LABELS[ch.field] || ch.field}</td>
                                  <td className={`py-1 pr-4 ${c.operation === 'INSERT' || c.operation === 'SNAPSHOT' ? 'text-gray-600' : 'text-red-300'}`}>{formatValue(ch.field, ch.old)}</td>
                                  <td className="text-gray-600"><ArrowRight className="w-3.5 h-3.5" /></td>
                                  <td className={`py-1 ${c.operation === 'DELETE' ? 'text-gray-600' : 'text-green-300'}`}>{formatValue(ch.field, ch.new)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {!error && total > 0 && (
        <div className="flex items-center justify-between text-sm text-gray-400">
          <span>{total} cambio{total === 1 ? '' : 's'}</span>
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
