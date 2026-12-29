'use client';
import { useEffect, useState } from 'react';
import { api, ReviewDecision } from '@/lib/api';
import { money, percent } from '@/lib/files';
import { ScreenedRow, Screening, UploadFile, tools } from '@/lib/tools';
import { Alert, DataTable, FilePicker, Heading, Notes, TABLES, Tile, card, input, muted, primary } from '@/components/tool-ui';
import { useT } from '@/lib/i18n';

const DECISIONS: ReviewDecision[] = ['Unreviewed', 'Valid', 'Needs investigation', 'Confirmed anomaly'];

export function TransactionsPanel({ businessId, sample, onError }: { businessId: number; sample?: UploadFile; onError: (exc: unknown) => string }) {
  const t = useT();
  const [file, setFile] = useState<UploadFile>();
  const [data, setData] = useState<Screening>();
  const [edits, setEdits] = useState<Record<string, ReviewDecision>>({});
  const [error, setError] = useState<string>();
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = async (picked: UploadFile) => {
    setFile(picked); setError(undefined); setBusy(true); setEdits({});
    try { setData(await tools.transactions(businessId, picked)); } catch (exc) { setData(undefined); setError(onError(exc)); } finally { setBusy(false); }
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (sample) void load(sample); }, [sample]);

  const save = async () => {
    if (!data || !file) return;
    setError(undefined); setBusy(true);
    try {
      await api.businesses.saveReviews(businessId, data.rows.filter((r) => edits[r.row_id]).map((r) => ({ row_id: r.row_id, decision: edits[r.row_id], notes: r.notes })));
      await load(file);
      setSaved(true);
    } catch (exc) { setError(onError(exc)); } finally { setBusy(false); }
  };
  const decide = (row: ScreenedRow, decision: ReviewDecision) => { setSaved(false); setEdits((all) => ({ ...all, [row.row_id]: decision })); };

  return (
    <div className='space-y-4'>
      <section className={card}>
        <Heading eyebrow={t('Bank entries')} title={t('Transaction check')} text='Finds possible double payments and unusual entries in a bank statement or transaction list. A flag means "check this", not fraud.' />
        <FilePicker name={file?.filename} busy={busy} accept={TABLES} onFile={(f) => { setSaved(false); void load(f); }} onError={(exc) => setError(onError(exc))} hint='CSV or Excel bank statement, or a list with date, amount and description' />
        {error && <div className='mt-3'><Alert>{error}</Alert></div>}
        {data && <Notes items={data.notes} />}
      </section>
      {data && <>
        <div className='grid gap-3 sm:grid-cols-3'>
          <Tile label={t('Entries checked')} value={money(data.total)} />
          <Tile label={t('To review')} value={money(data.flagged)} />
          <Tile label={t('Possible duplicates')} value={money(data.duplicates)} tone={data.duplicates ? 'bad' : undefined} />
        </div>
        <section className={card}>
          <Heading eyebrow={t('Review list')} title={t('Entries worth a look')} text='Your decisions are saved to this workspace.' />
          {data.rows.length === 0 ? <p className={muted}>Nothing was flagged in this file.</p> : <DataTable minWidth={820} numeric={[2]} head={['Date', 'Entry', 'Amount', 'Why it was flagged', 'Your decision']}
            rows={data.rows.map((r) => [r.date ?? '—', <span key='d'><span className='block font-medium'>{r.description || r.vendor || '—'}</span><span className='text-zinc-500 dark:text-zinc-400'>{[r.vendor, r.category].filter(Boolean).join(' · ')}</span></span>,
              money(r.amount), <span key='w' className='block max-w-xs'>{r.review_reason}</span>,
              <select key='s' aria-label={`Decision for ${r.description || r.vendor}`} className={`${input} !mt-0 min-w-40`} value={edits[r.row_id] ?? r.decision} onChange={(e) => decide(r, e.target.value as ReviewDecision)}>{DECISIONS.map((d) => <option key={d}>{d}</option>)}</select>])} />}
          <div className='mt-4 flex flex-wrap items-center gap-3'><button type='button' className={primary} disabled={busy || !Object.keys(edits).length} onClick={() => void save()}>{t('Save decisions')}</button>{saved && <span role='status' className='text-sm text-green-600 dark:text-green-400'>Saved.</span>}</div>
          {data.metrics.Reviewed ? <p className={`mt-3 ${muted}`}>{data.metrics.Reviewed} entries judged. Of the flagged ones, {data.metrics.Precision == null ? '—' : percent(data.metrics.Precision * 100)} were real problems.</p> : null}
        </section>
      </>}
    </div>
  );
}
