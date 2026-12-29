'use client';
import { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import { download, fromBase64 } from '@/lib/files';
import { Sample, SampleFiles, tools } from '@/lib/tools';
import { useT } from '@/lib/i18n';
import { muted } from '@/components/tool-ui';

export function SamplePicker({ active, busy, onPick }: { active?: SampleFiles; busy: boolean; onPick: (id: string) => void }) {
  const t = useT();
  const [samples, setSamples] = useState<Sample[]>([]);
  useEffect(() => { tools.samples().then((r) => setSamples(r.samples)).catch(() => undefined); }, []);
  if (!samples.length) return null;
  return (
    <div className='mt-5'>
      <p className='text-sm font-medium'>{t('Try a sample business')}</p>
      <p className={muted}>Invented data for exploring the app. Each one opens every section.</p>
      <div className='mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5'>{samples.map((s) => (
        <button key={s.id} type='button' disabled={busy} aria-pressed={active?.id === s.id} onClick={() => onPick(s.id)}
          className={`theme-hover-card rounded-2xl border p-3 text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-60 ${active?.id === s.id ? 'border-blue-400 bg-blue-50/60 dark:border-blue-400/40 dark:bg-blue-500/10' : 'border-zinc-200/80 dark:border-white/[0.08]'}`}>
          <span className='block text-sm font-medium'>{s.name}</span><span className={`block ${muted}`}>{s.kind}</span>
        </button>))}</div>
      {active && <div className='mt-3 rounded-2xl border border-zinc-100 bg-zinc-50/70 p-3.5 dark:border-white/[0.06] dark:bg-white/[0.025]'>
        <p className='text-sm'>{active.story}</p><p className={muted}>Look for: {active.shows}.</p>
        <div className='mt-2 flex flex-wrap gap-3'>{Object.values(active.files).map((f) => <button key={f.filename} type='button' onClick={() => download(fromBase64(f.content_b64), f.filename, 'text/csv')} className='inline-flex min-h-8 items-center gap-1.5 text-xs font-medium text-blue-600 hover:underline dark:text-blue-300'><Download size={13} />{f.filename}</button>)}</div>
      </div>}
    </div>
  );
}
