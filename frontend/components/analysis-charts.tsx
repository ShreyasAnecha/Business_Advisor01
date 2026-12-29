'use client';

import { useEffect, useState } from 'react';
import type { Point } from '@/lib/api';

const money = (value: number) => new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(value);
const fullMoney = (value: number) => new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(value);

export function MonthlyBars({ revenue, expenses }: { revenue?: Point[]; expenses?: Point[] }) {
  const [active, setActive] = useState<number | null>(null);
  const [animate, setAnimate] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setAnimate(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  const revenueByDate = new Map((revenue ?? []).map((point) => [point.date, point.value]));
  const expensesByDate = new Map((expenses ?? []).map((point) => [point.date, point.value]));
  const data = [...new Set([...revenueByDate.keys(), ...expensesByDate.keys()])].sort().slice(-12)
    .map((date) => ({ date, revenue: revenueByDate.get(date) ?? 0, expenses: expensesByDate.get(date) ?? 0 }));
  if (!data.length) return <p className="text-sm text-zinc-500 dark:text-zinc-400">No monthly values are available to chart.</p>;

  const width = 760, height = 250, pad = { left: 54, right: 14, top: 16, bottom: 38 };
  const max = Math.max(...data.flatMap((d) => [d.revenue, d.expenses]), 1) * 1.12;
  const chartWidth = width - pad.left - pad.right, chartHeight = height - pad.top - pad.bottom;
  const groupWidth = chartWidth / data.length, barWidth = Math.min(20, groupWidth * 0.28);
  const y = (value: number) => pad.top + chartHeight * (1 - value / max);
  const ticks = Array.from({ length: 4 }, (_, i) => (max * i) / 3);

  return (
    <div>
      <div className="flex flex-wrap gap-4 text-xs text-zinc-500 dark:text-zinc-400">
        <span className="inline-flex items-center gap-2"><i className="size-2.5 rounded-sm bg-blue-500" />Revenue</span>
        <span className="inline-flex items-center gap-2"><i className="size-2.5 rounded-sm bg-violet-500" />Expenses</span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="mt-3 w-full overflow-visible" role="group" aria-label="Monthly revenue and expenses bar chart">
        <title>Monthly revenue and expenses for the last {data.length} months</title>
        {ticks.map((tick) => <g key={tick}><line x1={pad.left} x2={width - pad.right} y1={y(tick)} y2={y(tick)} stroke="currentColor" opacity="0.1" /><text x={pad.left - 8} y={y(tick) + 4} textAnchor="end" fontSize="11" fill="currentColor" opacity="0.6">{money(tick)}</text></g>)}
        {data.map((d, i) => {
          const center = pad.left + groupWidth * (i + 0.5);
          const revenueHeight = Math.max(0, pad.top + chartHeight - y(d.revenue));
          const expenseHeight = Math.max(0, pad.top + chartHeight - y(d.expenses));
          const focused = active === i;
          return <g key={d.date} onMouseEnter={() => setActive(i)} onMouseLeave={() => setActive(null)} onFocus={() => setActive(i)} onBlur={() => setActive(null)} tabIndex={0} role="group" aria-label={`${d.date}: revenue ${fullMoney(d.revenue)}, expenses ${fullMoney(d.expenses)}`} className="cursor-pointer outline-none">
            {focused && <rect x={center - groupWidth / 2} y={pad.top} width={groupWidth} height={chartHeight} fill="currentColor" opacity="0.035" rx="5" />}
            <rect x={center - barWidth - 2} y={animate ? y(d.revenue) : pad.top + chartHeight} width={barWidth} height={animate ? revenueHeight : 0} rx="4" fill="#3b82f6" opacity={focused ? 1 : 0.82} style={{ transition: 'y 700ms cubic-bezier(.22,1,.36,1), height 700ms cubic-bezier(.22,1,.36,1), opacity 160ms' }}><title>{d.date} revenue: {fullMoney(d.revenue)}</title></rect>
            <rect x={center + 2} y={animate ? y(d.expenses) : pad.top + chartHeight} width={barWidth} height={animate ? expenseHeight : 0} rx="4" fill="#8b5cf6" opacity={focused ? 1 : 0.82} style={{ transition: 'y 700ms cubic-bezier(.22,1,.36,1), height 700ms cubic-bezier(.22,1,.36,1), opacity 160ms' }}><title>{d.date} expenses: {fullMoney(d.expenses)}</title></rect>
            {(data.length <= 8 || i % 2 === 0 || i === data.length - 1) && <text x={center} y={height - 12} textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.65">{d.date.slice(2)}</text>}
          </g>;
        })}
      </svg>
      <div className="mt-2 min-h-5 text-xs text-zinc-600 dark:text-zinc-300" aria-live="polite">{active == null ? 'Hover or focus a month to inspect values.' : <><strong>{data[active].date}</strong><span className="ml-3 text-blue-600 dark:text-blue-400">Revenue {fullMoney(data[active].revenue)}</span><span className="ml-3 text-violet-600 dark:text-violet-400">Expenses {fullMoney(data[active].expenses)}</span></>}</div>
    </div>
  );
}

export function MarginGauge({ value }: { value: number | null | undefined }) {
  const [animate, setAnimate] = useState(false);
  const [inspecting, setInspecting] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setAnimate(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  if (value == null || !Number.isFinite(value)) return <p className="text-sm text-zinc-500 dark:text-zinc-400">Margin is undefined for these records.</p>;
  const min = -50, max = 50;
  const progress = Math.max(0, Math.min(1, (value - min) / (max - min)));
  const color = value < 0 ? '#ef4444' : value < 15 ? '#3b82f6' : '#2563eb';
  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 220 142" className="w-full max-w-[260px]" role="img" tabIndex={0} aria-label={`Period profit margin ${value.toFixed(1)} percent. Focus or hover for gauge details.`} onMouseEnter={() => setInspecting(true)} onMouseLeave={() => setInspecting(false)} onFocus={() => setInspecting(true)} onBlur={() => setInspecting(false)}>
        <title>Period profit margin: {value.toFixed(1)} percent</title>
        <path d="M 24 116 A 86 86 0 0 1 196 116" fill="none" stroke="currentColor" strokeWidth="16" strokeLinecap="round" opacity="0.1" />
        <path d="M 24 116 A 86 86 0 0 1 196 116" fill="none" stroke={color} strokeWidth="16" strokeLinecap="round" pathLength="100" strokeDasharray={`${animate ? progress * 100 : 0} 100`} style={{ transition: 'stroke-dasharray 900ms cubic-bezier(.22,1,.36,1)' }} />
        <text x="24" y="137" textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.55">−50%</text>
        <text x="196" y="137" textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.55">+50%</text>
      </svg>
      <p className="-mt-4 text-3xl font-semibold tracking-tight tabular-nums">{value.toFixed(1)}%</p>
      <p className="mt-1 min-h-4 text-xs text-zinc-500 dark:text-zinc-400" aria-live="polite">{inspecting ? `Current margin ${value.toFixed(1)}% on a −50% to +50% scale.` : 'Profit margin · focus or hover the gauge for details'}</p>
    </div>
  );
}

export function RevenueDonut({ revenue, expenses, profit }: { revenue: number | null | undefined; expenses: number | null | undefined; profit: number | null | undefined }) {
  const [active, setActive] = useState<string | null>(null);
  const [animate, setAnimate] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setAnimate(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  if (revenue == null || expenses == null || profit == null || ![revenue, expenses, profit].every(Number.isFinite)) {
    return <p className="text-sm text-zinc-500 dark:text-zinc-400">Income split is unavailable for these records.</p>;
  }
  const positiveProfit = profit >= 0;
  const parts = positiveProfit
    ? [{ label: 'Expenses', value: Math.max(0, expenses), color: '#3b82f6' }, { label: 'Profit', value: Math.max(0, profit), color: '#8b5cf6' }]
    : [{ label: 'Revenue', value: Math.max(0, revenue), color: '#3b82f6' }, { label: 'Operating loss', value: Math.abs(profit), color: '#ef4444' }];
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  if (total <= 0) return <p className="text-sm text-zinc-500 dark:text-zinc-400">No positive values are available for an income split.</p>;

  const radius = 54, circumference = 2 * Math.PI * radius;
  let offset = 0;
  const slices = parts.map((part) => {
    const length = (part.value / total) * circumference;
    const slice = { ...part, length, offset };
    offset += length;
    return slice;
  });
  return (
    <div className="flex flex-col items-center">
      <div className="relative size-40">
        <svg viewBox="0 0 144 144" className="size-full -rotate-90" role="img" aria-label={positiveProfit ? 'Revenue split between expenses and profit' : 'Expenses split between revenue and operating loss'}>
          <title>{positiveProfit ? 'Revenue split: expenses and profit' : 'Expenses: revenue coverage and operating loss'}</title>
          {slices.map((slice, i) => <circle key={slice.label} cx="72" cy="72" r={radius} fill="none" stroke={slice.color} strokeWidth={active === slice.label ? 28 : 22} strokeDasharray={`${animate ? slice.length : 0} ${circumference - (animate ? slice.length : 0)}`} strokeDashoffset={-slice.offset} tabIndex={0} role="button" aria-label={`${slice.label}: ${fullMoney(slice.value)}`} onMouseEnter={() => setActive(slice.label)} onMouseLeave={() => setActive(null)} onFocus={() => setActive(slice.label)} onBlur={() => setActive(null)} style={{ cursor: 'pointer', transition: 'stroke-dasharray 850ms cubic-bezier(.22,1,.36,1), stroke-width 180ms' }}><title>{slice.label}: {fullMoney(slice.value)}</title></circle>)}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center"><span className="text-[10px] uppercase tracking-wide text-zinc-500 dark:text-zinc-400">{active ?? (positiveProfit ? 'Revenue' : 'Expenses')}</span><span className="mt-1 text-sm font-semibold tabular-nums">{active ? fullMoney(slices.find((slice) => slice.label === active)?.value ?? 0) : money(positiveProfit ? revenue : expenses)}</span></div>
      </div>
      <div className="mt-3 flex flex-wrap justify-center gap-x-4 gap-y-2">
        {slices.map((slice) => <button type="button" key={slice.label} onMouseEnter={() => setActive(slice.label)} onMouseLeave={() => setActive(null)} onFocus={() => setActive(slice.label)} onBlur={() => setActive(null)} className="theme-hover-button inline-flex items-center gap-1.5 rounded text-xs text-zinc-600 outline-none focus:ring-2 focus:ring-blue-500 dark:text-zinc-300"><i className="size-2.5 rounded-full" style={{ background: slice.color }} />{slice.label} <strong className="font-mono">{fullMoney(slice.value)}</strong></button>)}
      </div>
      <p className="mt-2 text-center text-[11px] leading-4 text-zinc-500 dark:text-zinc-400">{positiveProfit ? 'Revenue divided into expenses and profit.' : 'Expenses covered by revenue and operating loss.'}</p>
    </div>
  );
}
