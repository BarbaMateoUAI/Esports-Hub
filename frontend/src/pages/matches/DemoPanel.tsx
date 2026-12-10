import { useEffect, useRef, useState } from 'react';
import api from '../../services/api';
import { Clock, FileUp, Hourglass, Loader2, Play, RotateCcw, Trash2 } from 'lucide-react';
import DemoValidation from './DemoValidation';
import { DEMO_STATUS_LABEL, errorMessage } from './matchTypes';
import type { DemoImport, MatchDetail, MatchStatus } from './matchTypes';

interface Props {
  matchId: number;
  matchStatus: MatchStatus;
  lineupVersion: number;
  onChanged: () => void;
  onMatchUpdated: (match: MatchDetail) => void;
}

const POLL_MS = 3000;
const MAX_SIZE_MB = 500;

const STATUS_STYLE: Record<string, string> = {
  NO_DEMO: 'text-gray-400 bg-gray-500/10',
  PROCESSING: 'text-blue-300 bg-blue-500/10',
  PENDING_VALIDATION: 'text-yellow-300 bg-yellow-500/10',
  CONFIRMED: 'text-green-300 bg-green-500/10',
  ERROR: 'text-red-300 bg-red-500/10',
};

export default function DemoPanel({ matchId, matchStatus, lineupVersion, onChanged, onMatchUpdated }: Props) {
  const [demo, setDemo] = useState<DemoImport | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const fetchStatus = async () => {
    try {
      const res = await api.get(`/matches/${matchId}/demo`);
      setDemo(res.data);
    } catch (err: any) {
      alert(errorMessage(err, 'Error consultando el estado de la demo'));
    }
  };

  useEffect(() => { fetchStatus(); }, [matchId]);

  // Polling simple mientras se procesa
  useEffect(() => {
    if (demo?.status !== 'PROCESSING') return;
    const id = window.setInterval(fetchStatus, POLL_MS);
    return () => window.clearInterval(id);
  }, [demo?.status]);

  const handleUpload = async (file: File) => {
    if (!file.name.toLowerCase().endsWith('.dem')) return alert('El archivo debe ser .dem');
    if (file.size > MAX_SIZE_MB * 1024 * 1024) return alert(`La demo supera los ${MAX_SIZE_MB} MB`);
    const formData = new FormData();
    formData.append('file', file);
    try {
      setUploadProgress(0);
      const res = await api.post(`/matches/${matchId}/demo`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: e => setUploadProgress(e.total ? Math.round((e.loaded / e.total) * 100) : null),
      });
      setDemo(res.data);
    } catch (err: any) {
      alert(errorMessage(err, 'Error subiendo la demo'));
    } finally {
      setUploadProgress(null);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleDelete = async () => {
    const msg = demo?.status === 'CONFIRMED'
      ? '¿Eliminar la demo? También se borrarán las estadísticas confirmadas del partido.'
      : '¿Eliminar la demo?';
    if (!window.confirm(msg)) return;
    try {
      await api.delete(`/matches/${matchId}/demo`);
      await fetchStatus();
      onChanged();
    } catch (err: any) {
      alert(errorMessage(err, 'Error eliminando la demo'));
    }
  };

  const handleReopen = async () => {
    if (!window.confirm('Se quitarán las estadísticas definitivas hasta que vuelvas a confirmar. ¿Reabrir la validación?')) return;
    try {
      const res = await api.post(`/matches/${matchId}/demo/reopen`);
      setDemo(res.data);
      onChanged();
    } catch (err: any) {
      alert(errorMessage(err, 'Error reabriendo la validación'));
    }
  };

  const handleConfirmed = async () => {
    await fetchStatus();
    onChanged();
  };

  const changeMatchStatus = async (target: 'awaiting-demo' | 'live') => {
    try {
      const res = await api.post(`/matches/${matchId}/status/${target}`);
      onMatchUpdated(res.data);
    } catch (err: any) {
      alert(errorMessage(err, 'Error cambiando el estado del partido'));
    }
  };

  if (!demo) return null;
  const matchStarted = matchStatus === 'LIVE' || matchStatus === 'AWAITING_DEMO';
  const canUpload = (demo.status === 'NO_DEMO' || demo.status === 'ERROR') && matchStarted;

  return (
    <section className="bg-[#1c2026] border border-gray-800 rounded-md p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h2 className="text-white font-bold">Demo y estadísticas</h2>
          <span className={`text-xs font-bold px-2 py-0.5 rounded flex items-center gap-1 ${STATUS_STYLE[demo.status]}`}>
            {demo.status === 'PROCESSING' && <Loader2 className="w-3 h-3 animate-spin" />}
            {DEMO_STATUS_LABEL[demo.status]}
          </span>
          {demo.original_filename && <span className="text-xs text-gray-500">{demo.original_filename}</span>}
        </div>
        <div className="flex flex-wrap gap-2">
          {matchStatus === 'LIVE' && demo.status !== 'CONFIRMED' && (
            <button onClick={() => changeMatchStatus('awaiting-demo')} className="flex items-center gap-1 text-sm font-bold text-yellow-300 hover:text-yellow-200 px-3 py-1.5 rounded bg-yellow-500/10"
              title="El partido terminó pero todavía falta cargar la demo">
              <Hourglass className="w-4 h-4" /> Marcar "esperando demo"
            </button>
          )}
          {matchStatus === 'AWAITING_DEMO' && (
            <button onClick={() => changeMatchStatus('live')} className="flex items-center gap-1 text-sm font-bold text-gray-300 hover:text-white px-3 py-1.5 rounded bg-gray-700/50">
              <Play className="w-4 h-4" /> Volver a "en juego"
            </button>
          )}
          {demo.status === 'CONFIRMED' && (
            <button onClick={handleReopen} className="flex items-center gap-1 text-sm font-bold text-yellow-300 hover:text-yellow-200 px-3 py-1.5 rounded bg-yellow-500/10">
              <RotateCcw className="w-4 h-4" /> Reabrir validación
            </button>
          )}
          {demo.id && demo.status !== 'PROCESSING' && (
            <button onClick={handleDelete} className="flex items-center gap-1 text-sm font-bold text-red-300 hover:text-red-200 px-3 py-1.5 rounded bg-red-500/10">
              <Trash2 className="w-4 h-4" /> Eliminar demo
            </button>
          )}
        </div>
      </div>

      {demo.status === 'ERROR' && demo.error_message && (
        <div className="bg-red-500/10 border border-red-500/30 rounded p-3 text-sm text-red-300">{demo.error_message}</div>
      )}

      {demo.status === 'PROCESSING' && (
        <p className="text-sm text-gray-400">Parseando la demo en segundo plano. Esta pantalla se actualiza sola.</p>
      )}

      {matchStatus === 'UPCOMING' && (demo.status === 'NO_DEMO' || demo.status === 'ERROR') && (
        <p className="flex items-center gap-2 text-sm text-gray-400">
          <Clock className="w-4 h-4" /> La demo se puede subir cuando el partido empiece (a la hora programada).
        </p>
      )}

      {canUpload && (
        <label className="flex flex-col items-center justify-center gap-2 border-2 border-dashed border-gray-700 hover:border-hltv-accent rounded p-6 cursor-pointer text-gray-400 hover:text-white transition-colors">
          <FileUp className="w-6 h-6" />
          <span className="text-sm font-bold">
            {uploadProgress !== null ? `Subiendo... ${uploadProgress}%` : 'Subir demo (.dem)'}
          </span>
          <span className="text-xs text-gray-500">Máximo {MAX_SIZE_MB} MB</span>
          <input
            ref={fileRef}
            type="file"
            accept=".dem"
            className="hidden"
            disabled={uploadProgress !== null}
            onChange={e => e.target.files?.[0] && handleUpload(e.target.files[0])}
          />
        </label>
      )}

      {demo.status === 'PENDING_VALIDATION' && <DemoValidation matchId={matchId} lineupVersion={lineupVersion} onConfirmed={handleConfirmed} />}

      {demo.status === 'CONFIRMED' && (
        <p className="text-sm text-green-300">Estadísticas confirmadas y publicadas en el partido.</p>
      )}
    </section>
  );
}
