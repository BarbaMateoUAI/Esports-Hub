import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import { ROLE_LABEL, formatShortDate, mapLabel } from './playerTypes';
import type { PlayerProfileData } from './playerTypes';

const RESULT_LABEL: Record<string, string> = { W: 'Victoria', L: 'Derrota', D: 'Empate' };
const ACCENT: [number, number, number] = [37, 99, 235];
const MARGIN = 14;
const MAX_PDF_MATCHES = 10;

type Color = string; // "#rrggbb"
const rgb = (hex: Color): [number, number, number] => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];

/** Convierte el SVG de un gráfico de recharts en PNG (fondo blanco) para insertarlo en el PDF. */
async function svgToPng(container: HTMLElement | null, scale = 2): Promise<{ data: string; w: number; h: number } | null> {
  // Los íconos de la leyenda también son svg.recharts-surface: el gráfico es el más grande
  const svgs = [...(container?.querySelectorAll<SVGSVGElement>('svg.recharts-surface') ?? [])];
  const area = (el: SVGSVGElement) => { const r = el.getBoundingClientRect(); return r.width * r.height; };
  const svg = svgs.sort((a, b) => area(b) - area(a))[0];
  if (!svg) return null;
  const { width, height } = svg.getBoundingClientRect();
  if (!width || !height) return null;

  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  clone.setAttribute('width', String(width));
  clone.setAttribute('height', String(height));
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(clone)], { type: 'image/svg+xml;charset=utf-8' }));
  try {
    const img = new Image();
    await new Promise<void>((resolve, reject) => { img.onload = () => resolve(); img.onerror = reject; img.src = url; });
    const canvas = document.createElement('canvas');
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext('2d')!;
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return { data: canvas.toDataURL('image/png'), w: width, h: height };
  } catch {
    return null;
  } finally {
    URL.revokeObjectURL(url);
  }
}

const fmt = (v: number | null | undefined, suffix = '') => (v === null || v === undefined ? '-' : `${v}${suffix}`);

export interface PdfOptions {
  player: PlayerProfileData;
  dateFrom: string;
  dateTo: string;
  pieContainer: HTMLElement | null;
  barContainer: HTMLElement | null;
  pieColors: Color[];
  weaponSlices: { name: string; value: number }[];
}

export async function downloadPlayerPdf({ player, dateFrom, dateTo, pieContainer, barContainer, pieColors, weaponSlices }: PdfOptions) {
  const doc = new jsPDF({ unit: 'mm', format: 'a4' });
  const pageW = doc.internal.pageSize.getWidth();
  const pageH = doc.internal.pageSize.getHeight();
  const contentW = pageW - 2 * MARGIN;
  const t = player.totals;
  let y = MARGIN;

  const ensureSpace = (needed: number) => {
    if (y + needed > pageH - MARGIN) { doc.addPage(); y = MARGIN; }
  };
  const sectionTitle = (text: string) => {
    ensureSpace(14);
    doc.setFont('helvetica', 'bold').setFontSize(13).setTextColor(20);
    doc.text(text, MARGIN, y);
    doc.setDrawColor(...ACCENT).setLineWidth(0.6).line(MARGIN, y + 1.5, MARGIN + 20, y + 1.5);
    y += 7;
  };

  // --- Encabezado ---
  doc.setFillColor(...ACCENT).rect(0, 0, pageW, 26, 'F');
  doc.setTextColor(255).setFont('helvetica', 'bold').setFontSize(20).text(player.nickname, MARGIN, 13);
  doc.setFont('helvetica', 'normal').setFontSize(11).text(player.full_name, MARGIN, 20);
  doc.setFontSize(9).text('Reporte de estadísticas', pageW - MARGIN, 13, { align: 'right' });
  doc.text(`Generado: ${new Date().toLocaleString('es-AR')}`, pageW - MARGIN, 20, { align: 'right' });
  y = 34;

  const day = (iso: string) => formatShortDate(`${iso}T00:00:00`);
  const period = dateFrom && dateTo ? `Del ${day(dateFrom)} al ${day(dateTo)}`
    : dateFrom ? `Desde el ${day(dateFrom)}`
    : dateTo ? `Hasta el ${day(dateTo)}`
    : 'Todos los partidos';
  autoTable(doc, {
    startY: y,
    theme: 'plain',
    styles: { fontSize: 10, cellPadding: 1.2 },
    columnStyles: { 0: { fontStyle: 'bold', textColor: 90, cellWidth: 35 } },
    body: [
      ['Equipo actual', player.current_team?.name || 'Sin equipo'],
      ['País', player.country || '-'],
      ['Edad', player.age !== null ? String(player.age) : '-'],
      ['Rol', player.roles_in_game.length ? player.roles_in_game.map(r => ROLE_LABEL[r] || r).join(', ') : '-'],
      ['Período', period],
    ],
  });
  y = (doc as any).lastAutoTable.finalY + 8;

  // --- Estadísticas ---
  sectionTitle('Estadísticas');
  if (t.matches_with_stats === 0) {
    doc.setFont('helvetica', 'normal').setFontSize(10).setTextColor(100).text('No hay partidos con estadísticas en este período.', MARGIN, y);
    y += 8;
  } else {
    autoTable(doc, {
      startY: y,
      theme: 'grid',
      headStyles: { fillColor: ACCENT, halign: 'center' },
      bodyStyles: { halign: 'center', fontStyle: 'bold' },
      head: [['Rating', 'K/D', 'Kills', 'Muertes', 'Asist.', 'ADR', 'HS%', 'KAST', 'Partidos', 'Récord (V-E-D)']],
      body: [[
        fmt(t.rating), fmt(t.kd), t.kills, t.deaths, t.assists, fmt(t.adr), fmt(t.hs_pct, '%'), fmt(t.kast, '%'),
        t.matches_with_stats, `${t.wins}-${t.draws}-${t.losses}`,
      ]],
    });
    y = (doc as any).lastAutoTable.finalY + 8;

    // --- Kills por arma: gráfico + tabla ---
    if (weaponSlices.length) {
      const totalWeapon = weaponSlices.reduce((a, s) => a + s.value, 0);
      const pie = await svgToPng(pieContainer);
      const pieSize = 62;
      ensureSpace(pieSize + 14); // título + gráfico en la misma página
      sectionTitle('Kills por arma');
      const top = y;
      if (pie) {
        const h = pieSize * (pie.h / pie.w);
        doc.addImage(pie.data, 'PNG', MARGIN, top, pieSize, h);
      }
      autoTable(doc, {
        startY: top,
        margin: { left: MARGIN + pieSize + 8 },
        theme: 'striped',
        headStyles: { fillColor: ACCENT },
        styles: { fontSize: 9, cellPadding: 1.3 },
        columnStyles: { 0: { cellWidth: 6 }, 2: { halign: 'right' }, 3: { halign: 'right' } },
        head: [['', 'Arma', 'Kills', '%']],
        body: weaponSlices.map(s => ['', s.name, s.value, `${Math.round((100 * s.value) / totalWeapon)}%`]),
        didDrawCell: data => {
          if (data.section === 'body' && data.column.index === 0) {
            const color = rgb(pieColors[data.row.index % pieColors.length]);
            doc.setFillColor(...color).rect(data.cell.x + 1.5, data.cell.y + data.cell.height / 2 - 1.5, 3, 3, 'F');
          }
        },
      });
      y = Math.max(top + pieSize, (doc as any).lastAutoTable.finalY) + 4;
      const statsMatches = player.matches.filter(m => m.has_stats).length;
      if (player.matches_with_weapon_data < statsMatches) {
        doc.setFont('helvetica', 'italic').setFontSize(8).setTextColor(110)
          .text(`Basado en ${player.matches_with_weapon_data} de ${statsMatches} partidos (el resto no tiene el detalle por arma).`, MARGIN, y);
        y += 5;
      }
      y += 4;
    }

    // --- Kills y muertes por mapa ---
    const bar = await svgToPng(barContainer);
    if (bar) {
      const h = contentW * (bar.h / bar.w);
      ensureSpace(h + 22); // título + gráfico + leyenda en la misma página
      sectionTitle('Kills y muertes por mapa');
      doc.addImage(bar.data, 'PNG', MARGIN, y, contentW, h);
      y += h + 3;
      doc.setFont('helvetica', 'normal').setFontSize(9);
      doc.setFillColor(16, 185, 129).rect(pageW / 2 - 25, y - 2.5, 3, 3, 'F');
      doc.setTextColor(60).text('Kills', pageW / 2 - 20.5, y);
      doc.setFillColor(239, 68, 68).rect(pageW / 2 + 2, y - 2.5, 3, 3, 'F');
      doc.text('Muertes', pageW / 2 + 6.5, y);
      y += 8;
    }
  }

  // --- Últimos partidos (la lista completa puede ser muy larga) ---
  const lastMatches = player.matches.slice(0, MAX_PDF_MATCHES); // ya vienen del más reciente al más antiguo
  sectionTitle(player.matches.length > MAX_PDF_MATCHES ? `Últimos ${MAX_PDF_MATCHES} partidos jugados` : 'Partidos jugados');
  if (player.matches.length === 0) {
    doc.setFont('helvetica', 'normal').setFontSize(10).setTextColor(100).text('No jugó partidos en este período.', MARGIN, y);
  } else {
    autoTable(doc, {
      startY: y,
      theme: 'striped',
      headStyles: { fillColor: ACCENT },
      styles: { fontSize: 8.5, cellPadding: 1.5 },
      columnStyles: { 3: { halign: 'center' }, 4: { halign: 'center' }, 5: { halign: 'center' }, 6: { halign: 'center' }, 7: { halign: 'center' }, 8: { halign: 'center' } },
      head: [['Fecha', 'Partido', 'Mapa / Torneo', 'Resultado', 'K-D', 'A', 'ADR', 'HS%', 'Rating']],
      body: lastMatches.map(m => [
        formatShortDate(m.scheduled_time),
        `${m.team.name} vs ${m.opponent.name}`,
        [m.map_name ? mapLabel(m.map_name) : null, m.tournament_name].filter(Boolean).join(' · ') || '-',
        m.team_score !== null && m.opponent_score !== null
          ? `${m.result ? `${RESULT_LABEL[m.result]} ` : ''}${m.team_score}:${m.opponent_score}` : '-',
        ...(m.has_stats
          ? [`${m.kills}-${m.deaths}`, String(m.assists), fmt(m.adr), fmt(m.hs_pct, '%'), fmt(m.rating)]
          : ['-', '-', '-', '-', '-']),
      ]),
    });
  }

  // --- Pie de página con número de página ---
  const pages = doc.getNumberOfPages();
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i);
    doc.setFont('helvetica', 'normal').setFontSize(8).setTextColor(140);
    doc.text(`${player.nickname} · Estadísticas`, MARGIN, pageH - 7);
    doc.text(`Página ${i} de ${pages}`, pageW - MARGIN, pageH - 7, { align: 'right' });
  }

  const safeName = player.nickname.replace(/[^\w.-]+/g, '_');
  const range = dateFrom || dateTo ? `${dateFrom || 'inicio'}_a_${dateTo || 'hoy'}` : new Date().toISOString().slice(0, 10);
  doc.save(`estadisticas_${safeName}_${range}.pdf`);
}
