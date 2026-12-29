'use client';

import { useState } from 'react';
import type { PointerEvent } from 'react';

export type ChartSeries = {
  label: string;
  color: string;
  dashed?: boolean;
  points: { x: string; y: number | null }[];
};
export type Band = { x: string; lower: number | null; upper: number | null }[];

/** Small dependency-free SVG line chart. X values are category labels (YYYY-MM). */
export function LineChart({
  series,
  band,
  threshold,
  height = 280,
}: {
  series: ChartSeries[];
  band?: Band;
  threshold?: { y: number; label: string };
  height?: number;
}) {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const width = 760;
  const pad = { l: 64, r: 16, t: 12, b: 28 };
  const xs = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.x)))).sort();
  const ys = [
    ...series.flatMap((s) => s.points.map((p) => p.y)),
    ...(band ?? []).flatMap((b) => [b.lower, b.upper]),
    ...(threshold ? [threshold.y] : []),
  ].filter((v): v is number => v !== null && Number.isFinite(v));
  if (!xs.length || !ys.length) return <p className='text-sm text-neutral-500'>Nothing to plot.</p>;
  let min = Math.min(...ys), max = Math.max(...ys);
  if (min === max) { min -= 1; max += 1; }
  const room = (max - min) * 0.06;
  min -= room; max += room;
  const sx = (x: string) => pad.l + (xs.indexOf(x) / Math.max(xs.length - 1, 1)) * (width - pad.l - pad.r);
  const sy = (y: number) => pad.t + (1 - (y - min) / (max - min)) * (height - pad.t - pad.b);
  const compact = (v: number) => new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(v);
  const path = (pts: { x: string; y: number | null }[]) =>
    pts.filter((p) => p.y !== null).map((p, i) => `${i ? 'L' : 'M'}${sx(p.x).toFixed(1)},${sy(p.y as number).toFixed(1)}`).join(' ');
  const ticks = Array.from({ length: 5 }, (_, i) => min + ((max - min) * i) / 4);
  const labelEvery = Math.ceil(xs.length / 8);
  const bandPts = (band ?? []).filter((b) => b.lower !== null && b.upper !== null);
  const chartXs = xs.map(sx);
  const handleMove = (event: PointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const chartX = ((event.clientX - rect.left) / rect.width) * width;
    const index = chartXs.reduce((best, current, i) => Math.abs(current - chartX) < Math.abs(chartXs[best] - chartX) ? i : best, 0);
    setHoverIndex(index);
  };
  const bandPath = bandPts.length
    ? `${bandPts.map((b, i) => `${i ? 'L' : 'M'}${sx(b.x)},${sy(b.upper as number)}`).join(' ')} ` +
      `${[...bandPts].reverse().map((b) => `L${sx(b.x)},${sy(b.lower as number)}`).join(' ')} Z`
    : '';
  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} className='w-full touch-pan-y' role='group' aria-label='Interactive comparative line chart' onPointerMove={handleMove} onPointerLeave={() => setHoverIndex(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={width - pad.r} y1={sy(t)} y2={sy(t)} stroke='currentColor' opacity={0.1} />
            <text x={pad.l - 8} y={sy(t) + 4} textAnchor='end' fontSize='11' fill='currentColor' opacity={0.6}>{compact(t)}</text>
          </g>
        ))}
        {xs.map((x, i) => i % labelEvery === 0 && (
          <text key={x} x={sx(x)} y={height - 8} textAnchor='middle' fontSize='11' fill='currentColor' opacity={0.6}>{x}</text>
        ))}
        {bandPath && <path d={bandPath} fill='#3b82f6' opacity={0.14} />}
        {threshold && (
          <g>
            <line x1={pad.l} x2={width - pad.r} y1={sy(threshold.y)} y2={sy(threshold.y)} stroke='#ef4444' strokeDasharray='4 4' />
            <text x={width - pad.r} y={sy(threshold.y) - 4} textAnchor='end' fontSize='11' fill='#ef4444'>{threshold.label}</text>
          </g>
        )}
        {series.map((s) => (
          <path key={s.label} d={path(s.points)} fill='none' stroke={s.color} strokeWidth={2} strokeDasharray={s.dashed ? '0.015 0.01' : '1'} pathLength={1} className='line-chart-draw' />
        ))}
        {hoverIndex !== null && xs[hoverIndex] && <g pointerEvents='none'>
          <line x1={sx(xs[hoverIndex])} x2={sx(xs[hoverIndex])} y1={pad.t} y2={height - pad.b} stroke='currentColor' strokeDasharray='3 4' opacity={0.4} />
          {series.map((s) => { const point = s.points.find((p) => p.x === xs[hoverIndex] && p.y !== null); return point?.y == null ? null : <circle key={s.label} cx={sx(point.x)} cy={sy(point.y)} r={5} fill={s.color} stroke='white' strokeWidth={2} />; })}
        </g>}
        {series.map((s) => s.points.map((point, i) => point.y == null ? null : <circle key={`${s.label}-${point.x}`} cx={sx(point.x)} cy={sy(point.y)} r={8} fill='transparent' tabIndex={0} role='button' aria-label={`${s.label}, ${point.x}: ${compact(point.y)}`} onFocus={() => setHoverIndex(xs.indexOf(point.x))} onBlur={() => setHoverIndex(null)} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') setHoverIndex(xs.indexOf(point.x)); }} className='cursor-crosshair outline-none focus:stroke-blue-500 focus:stroke-2' />))}
      </svg>
      <div className='mt-2 min-h-10 rounded-lg bg-zinc-50 px-3 py-2 text-xs text-zinc-600 dark:bg-zinc-800/70 dark:text-zinc-300' aria-live='polite'>
        {hoverIndex == null ? <span>Hover the chart or focus a point to compare values.</span> : <div className='flex flex-wrap items-center gap-x-4 gap-y-1'><strong className='text-zinc-900 dark:text-zinc-100'>{xs[hoverIndex]}</strong>{series.map((s) => { const point = s.points.find((p) => p.x === xs[hoverIndex]); return <span key={s.label} className='inline-flex items-center gap-1.5'><i className='size-2 rounded-full' style={{ background: s.color }} />{s.label}: <strong className='tabular-nums'>{point?.y == null ? '—' : compact(point.y)}</strong></span>; })}</div>}
      </div>
      <div className='mt-1 flex flex-wrap gap-4 text-xs text-neutral-400'>
        {series.map((s) => (
          <span key={s.label} className='flex items-center gap-1.5'>
            <span className='inline-block h-0.5 w-4' style={{ background: s.color }} />{s.label}
          </span>
        ))}
        {bandPath && <span>Shaded: empirical error band (not a guaranteed interval)</span>}
      </div>
    </div>
  );
}
