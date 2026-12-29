'use client';
import { useEffect, useState } from 'react';
import { money, percent } from '@/lib/files';
import { CustomerInsights, Ranked, UploadFile, tools } from '@/lib/tools';
import { Alert, DataTable, FilePicker, Heading, Notes, TABLES, Tile, card, muted } from '@/components/tool-ui';
import { useT } from '@/lib/i18n';

const risk = (p: number) => (p >= 0.6 ? 'text-red-600 dark:text-red-300' : p >= 0.35 ? 'text-amber-700 dark:text-amber-300' : '');

function RankedTable({ rows, first }: { rows: Ranked[]; first: string }) {
  return <DataTable numeric={[1, 2, 3, 4]} minWidth={420} head={[first, 'Sales', 'Share', 'Profit', 'Margin']}
    rows={rows.map((r) => [r.name, money(r.revenue), percent(r.share), money(r.profit), percent(r.margin)])} />;
}

export function CustomersPanel({ sample, onError }: { sample?: UploadFile; onError: (exc: unknown) => string }) {
  const t = useT();
  const [file, setFile] = useState<string>();
  const [data, setData] = useState<CustomerInsights>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const load = async (picked: UploadFile) => {
    setFile(picked.filename); setError(undefined); setData(undefined); setBusy(true);
    try { setData(await tools.customers(picked)); } catch (exc) { setError(onError(exc)); } finally { setBusy(false); }
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (sample) void load(sample); }, [sample]);
  const pay = data?.payments;

  return (
    <div className='space-y-4'>
      <section className={card}>
        <Heading eyebrow={t('Sales invoices')} title={t('Customers and payments')} text='See who and what earns you money, and which unpaid invoices are likely to be late. Upload an invoice list or a Tally bills list.' />
        <FilePicker name={file} busy={busy} accept={TABLES} onFile={(f) => void load(f)} onError={(exc) => setError(onError(exc))} hint='CSV or Excel with date, customer and amount; add product, cost, due date and paid date for more' />
        {error && <div className='mt-3'><Alert>{error}</Alert></div>}
        {data && <Notes items={data.notes} />}
      </section>
      {data && <>
        {pay && <div className='grid gap-3 sm:grid-cols-2 lg:grid-cols-4'>
          <Tile label={t('Unpaid invoices')} value={money(pay.open_total)} note={`${pay.open_count} invoices on ${pay.as_of}`} />
          <Tile label={t('Already overdue')} value={money(pay.overdue_total)} tone={pay.overdue_total ? 'bad' : undefined} note='Past the due date' />
          <Tile label={t('Likely to be late')} value={money(pay.at_risk_total)} note='Not yet due, weighted by late chance' />
          <Tile label={t('Late so far')} value={pay.late_rate === null ? '—' : percent(pay.late_rate * 100)} note={`Of ${pay.learned_from} invoices with a known outcome`} />
        </div>}
        {data.findings.length > 0 && <section className={card}><Heading eyebrow={t('Signals from your data')} title={t('What stands out')} /><ul className='space-y-2.5 text-sm'>{data.findings.map((f) => <li key={f} className='rounded-2xl border border-zinc-100 bg-zinc-50/70 p-3.5 dark:border-white/[0.06] dark:bg-white/[0.025]'>{f}</li>)}</ul></section>}
        {pay && pay.open.length > 0 && <section className={card}>
          <Heading eyebrow={t('Collections')} title={t('Who to follow up with')} text='Overdue invoices first, then the largest expected delays.' />
          <DataTable minWidth={760} numeric={[2]} head={['Customer', 'Invoice', 'Amount', 'Due', 'Late chance', 'Expected by', 'Next step']}
            rows={pay.open.map((r) => [r.customer, r.invoice_id || '—', money(r.amount), r.due_date,
              <span key='p' className={`font-medium ${risk(r.late_probability)}`}>{r.days_overdue ? `${r.days_overdue} days overdue` : percent(r.late_probability * 100)}</span>, r.expected_date ?? 'Later than usual', r.action])} />
        </section>}
        <div className='grid gap-4 lg:grid-cols-2'>
          <section className={`${card} min-w-0`}><Heading eyebrow={t('Profitability')} title={t('By customer')} /><RankedTable rows={data.customers} first='Customer' /></section>
          <section className={`${card} min-w-0`}><Heading eyebrow={t('Profitability')} title={t('By product')} />{data.products.length ? <RankedTable rows={data.products} first='Product' /> : <p className={muted}>Add a product column to see this.</p>}</section>
        </div>
        {pay && <section className={card}>
          <Heading eyebrow={t('How reliable is this')} title={t('Late-payment model')} text={`Estimates come from: ${pay.method.toLowerCase()}. The test hides the most recent invoices and checks the prediction against what really happened.`} />
          {pay.evaluation && <DataTable minWidth={420} numeric={[1]} head={['Measure', 'Result']} rows={[
            ['Invoices used to train', pay.evaluation.trained_on], ['Recent invoices used to test', pay.evaluation.tested_on],
            ['Correct predictions', percent(pay.evaluation.accuracy * 100, 1)], ['Correct if you always guess the usual outcome', percent(pay.evaluation.baseline_accuracy * 100, 1)],
            ['Late invoices found (recall)', percent(pay.evaluation.recall * 100, 1)], ['Late warnings that were right (precision)', pay.evaluation.precision === null ? '—' : percent(pay.evaluation.precision * 100, 1)],
            ['Ranking quality of the model (AUC, 0.5 is chance)', pay.evaluation.auc.toFixed(2)], ['Ranking quality of customer history alone', pay.evaluation.history_auc.toFixed(2)]]} />}
          <Notes items={pay.notes} />
        </section>}
      </>}
    </div>
  );
}
