'use client';
import { ChangeEvent, ReactNode } from 'react';
import { Upload } from 'lucide-react';
import { toBase64 } from '@/lib/files';
import type { UploadFile } from '@/lib/tools';

export const card = 'theme-hover-card rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-sm dark:border-white/[0.08] dark:bg-[#111722] sm:p-6';
export const input = 'mt-1 h-10 w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-900 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/15 dark:border-white/10 dark:bg-[#0d131e] dark:text-zinc-100 dark:focus:border-blue-400';
export const muted = 'text-xs leading-5 text-zinc-500 dark:text-zinc-400';
export const button = 'theme-hover-button inline-flex min-h-10 items-center justify-center gap-2 rounded-xl border border-zinc-200 px-4 py-2 text-sm font-medium transition hover:bg-zinc-100 disabled:opacity-50 dark:border-white/10 dark:hover:bg-white/5';
export const primary = 'theme-hover-button inline-flex min-h-11 items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white transition hover:bg-blue-500 disabled:opacity-60';

export function Heading({ eyebrow, title, text }: { eyebrow: string; title: string; text?: string }) {
  return <div className='mb-4'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>{eyebrow}</p><h2 className='mt-1 text-lg font-semibold'>{title}</h2>{text && <p className={`mt-1 max-w-3xl ${muted}`}>{text}</p>}</div>;
}

export function Tile({ label, value, note, tone }: { label: string; value: ReactNode; note?: string; tone?: 'bad' }) {
  return <div className='theme-hover-card rounded-2xl border border-zinc-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-[#111722]'><p className='text-xs text-zinc-500 dark:text-zinc-400'>{label}</p><p className={`mt-2 text-xl font-semibold tabular-nums ${tone === 'bad' ? 'text-red-600 dark:text-red-300' : ''}`}>{value}</p>{note && <p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>{note}</p>}</div>;
}

export function DataTable({ head, rows, numeric = [], minWidth = 560 }: { head: string[]; rows: ReactNode[][]; numeric?: number[]; minWidth?: number }) {
  const side = (i: number) => (numeric.includes(i) ? 'text-right tabular-nums' : 'text-left');
  return (
    <div className='max-h-96 overflow-auto rounded-xl border border-zinc-200 dark:border-white/10'>
      <table className='w-full text-xs' style={{ minWidth }}>
        <thead className='sticky top-0 z-10 bg-zinc-50 text-zinc-500 dark:bg-[#0d131e] dark:text-zinc-400'><tr>{head.map((h, i) => <th key={h} className={`px-3 py-2.5 font-medium ${side(i)}`}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((row, r) => <tr key={r} className='border-t border-zinc-100 dark:border-white/[0.06]'>{row.map((cell, i) => <td key={i} className={`px-3 py-2.5 align-top ${side(i)}`}>{cell}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function FilePicker({ name, hint, accept, busy, onFile, onError }: { name?: string; hint: string; accept: string; busy: boolean; onFile: (file: UploadFile) => void; onError: (exc: unknown) => void }) {
  const pick = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    if (file.size > 20 * 1024 * 1024) return onError(new Error('Choose a file smaller than 20 MB.'));
    try { onFile({ filename: file.name, content_b64: toBase64(await file.arrayBuffer()) }); } catch (exc) { onError(exc); }
  };
  return (
    <label className='group flex min-h-24 cursor-pointer flex-col items-center justify-center gap-1.5 rounded-2xl border border-dashed border-zinc-300 bg-zinc-50/70 px-4 py-4 text-center transition focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-500/20 hover:border-blue-400 hover:bg-blue-50/50 dark:border-white/15 dark:bg-white/[0.02] dark:hover:border-blue-400/50 dark:hover:bg-blue-500/[0.04]'>
      <span className='inline-flex max-w-full items-center gap-2 break-all text-sm font-medium'><Upload size={15} className='shrink-0 text-blue-600 dark:text-blue-300' />{busy ? 'Reading your file…' : name ?? 'Choose a file'}</span>
      <span className='text-xs text-zinc-500 dark:text-zinc-400'>{hint}</span>
      <input type='file' accept={accept} onChange={pick} disabled={busy} aria-label={hint} className='sr-only' />
    </label>
  );
}

export const Alert = ({ children }: { children: ReactNode }) => <p role='alert' className='rounded-2xl border border-red-500/20 bg-red-500/5 px-4 py-3 text-sm text-red-600 dark:text-red-300'>{children}</p>;
export const Notes = ({ items }: { items: string[] }) => items.length ? <ul className={`mt-3 space-y-1 ${muted}`}>{items.map((n) => <li key={n}>{n}</li>)}</ul> : null;
export const TABLES = '.csv,.xlsx,.xls,text/csv';
