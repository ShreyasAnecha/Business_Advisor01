'use client';
import { useState } from 'react';
import { download } from '@/lib/files';
import { UploadFile, tools } from '@/lib/tools';
import { Alert, FilePicker, Heading, Notes, button, card, input, muted } from '@/components/tool-ui';
import { useT } from '@/lib/i18n';

const cell = (v: string) => `"${(/^[=+\-@]/.test(v) ? `'${v}` : v).replace(/"/g, '""')}"`;

export function InvoicePanel({ onError }: { onError: (exc: unknown) => string }) {
  const t = useT();
  const [file, setFile] = useState<string>();
  const [text, setText] = useState<string>();
  const [notes, setNotes] = useState<string[]>([]);
  const [fields, setFields] = useState({ invoice_id: '', due_date: '', amount: '', description: '' });
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  const load = async (picked: UploadFile) => {
    setFile(picked.filename); setError(undefined); setText(undefined); setBusy(true);
    try {
      const out = await tools.invoice(picked);
      setText(out.text); setNotes(out.notes);
      setFields({ ...out.fields, amount: out.fields.amount == null ? '' : String(out.fields.amount) });
    } catch (exc) { setError(onError(exc)); } finally { setBusy(false); }
  };
  const save = () => download(`invoice_no,due_date,amount,description\n${[fields.invoice_id, fields.due_date, fields.amount, fields.description].map(cell).join(',')}\n`, 'invoice_details.csv', 'text/csv');

  return (
    <div className='space-y-4'>
      <section className={card}>
        <Heading eyebrow={t('Paper to data')} title={t('Read an invoice')} text='Pulls the invoice number, due date and total out of a PDF or photo. Anything it cannot find stays blank for you to fill in.' />
        <FilePicker name={file} busy={busy} accept='.pdf,.png,.jpg,.jpeg,.webp' onFile={(f) => void load(f)} onError={(exc) => setError(onError(exc))} hint='PDF, PNG, JPG or WEBP' />
        {error && <div className='mt-3'><Alert>{error}</Alert></div>}
      </section>
      {text !== undefined && <section className={card}>
        <Heading eyebrow={t('Check before use')} title={t('Invoice details')} />
        <div className='grid gap-3 sm:grid-cols-2'>{([['invoice_id', 'Invoice number', 'text'], ['due_date', 'Due date', 'date'], ['amount', 'Total amount', 'text'], ['description', 'Description', 'text']] as const).map(([key, label, type]) => (
          <label key={key} className='text-sm'>{label}<input type={type} className={input} value={fields[key]} onChange={(e) => setFields({ ...fields, [key]: e.target.value })} /></label>))}</div>
        <button type='button' className={`mt-4 ${button}`} onClick={save}>{t('Download as CSV')}</button>
        <Notes items={notes} />
        <details className='mt-4'><summary className='cursor-pointer text-sm font-medium'>Text found in the file</summary><pre className={`mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-xl bg-zinc-50 p-3 dark:bg-white/[0.04] ${muted}`}>{text || 'No text was found.'}</pre></details>
      </section>}
    </div>
  );
}
