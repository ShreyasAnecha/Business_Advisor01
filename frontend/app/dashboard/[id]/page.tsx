'use client';
import { ChangeEvent, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { ArrowUpRight, BriefcaseBusiness, FileChartColumnIncreasing, FileDown, Mail, Landmark, MessageSquareShare, Upload } from 'lucide-react';
import { Analysis, AnalysisOptions, api, ApiError, Business, Mapping, Preview, RunSummary } from '@/lib/api';
import { LineChart } from '@/components/line-chart';
import { MarginGauge, MonthlyBars, RevenueDonut } from '@/components/analysis-charts';
import { AiChatBot, AiRecommendations } from '@/components/ai-advisor';
import { ThemeToggle } from '@/components/theme-toggle';
import { HealthScore, LoanReadiness } from '@/components/advice-panels';
import { CustomersPanel } from '@/components/customers-panel';
import { InvoicePanel } from '@/components/invoice-panel';
import { LanguageSelect } from '@/components/language-select';
import { RemindersPanel } from '@/components/reminders-panel';
import { SchemesPanel } from '@/components/schemes-panel';
import { SamplePicker } from '@/components/sample-picker';
import { Notes, button } from '@/components/tool-ui';
import { TransactionsPanel } from '@/components/transactions-panel';
import { download, toBase64 } from '@/lib/files';
import { useT } from '@/lib/i18n';
import { SampleFiles, tools } from '@/lib/tools';

const FIELDS: { key: keyof Mapping; label: string; required: boolean }[] = [
  { key: 'date', label: 'Date (month)', required: true },
  { key: 'revenue', label: 'Revenue', required: true },
  { key: 'expenses', label: 'Expenses', required: true },
  { key: 'cash_received', label: 'Cash received', required: false },
  { key: 'cash_paid', label: 'Cash paid', required: false },
];
const num = (v: string) => (v.trim() === '' || Number.isNaN(Number(v)) ? undefined : Number(v));
const money = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(v);
const label = (s: string) => s.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());

const TABS = [['analysis', 'Financial analysis'], ['customers', 'Customers & payments'], ['transactions', 'Transactions'], ['invoices', 'Invoices'], ['schemes', 'Government schemes'], ['reminders', 'Reminders']] as const;
type Tab = (typeof TABS)[number][0];

const input = 'mt-1 h-10 w-full rounded-xl border border-zinc-200 bg-zinc-50 px-3 text-sm text-zinc-900 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-500/15 dark:border-white/10 dark:bg-[#0d131e] dark:text-zinc-100 dark:focus:border-blue-400';
const card = 'theme-hover-card rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-sm dark:border-white/[0.08] dark:bg-[#111722] sm:p-6';

export default function Workspace() {
  const router = useRouter();
  const { id } = useParams<{ id: string }>();
  const [business, setBusiness] = useState<Business>();
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [selectedHistory, setSelectedHistory] = useState<{ id: number; label: string; createdAt: string; result: Analysis }>();
  const [historyLoadingId, setHistoryLoadingId] = useState<number | null>(null);
  const [file, setFile] = useState<{ name: string; b64: string }>();
  const [preview, setPreview] = useState<Preview>();
  const [mapping, setMapping] = useState<Mapping>({});
  const [policies, setPolicies] = useState({ duplicate_policy: 'Reject', missing_policy: 'Reject', invalid_policy: 'Reject' });
  const [cashBasis, setCashBasis] = useState(false);
  const [opening, setOpening] = useState('');
  const [buffer, setBuffer] = useState('0');
  const [scenario, setScenario] = useState({ receipts_pct: '0', payments_pct: '0', extra_monthly_cost: '0', delay_months: '0' });
  const [loan, setLoan] = useState({ principal: '', annual_rate: '12', months: '12' });
  const [result, setResult] = useState<Analysis>();
  const [target, setTarget] = useState('revenue');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [saved, setSaved] = useState<string>();
  const [tab, setTab] = useState<Tab>('analysis');
  const [sample, setSample] = useState<SampleFiles>();
  const [importNotes, setImportNotes] = useState<string[]>([]);
  const [reporting, setReporting] = useState(false);
  const t = useT();

  const fail = (exc: unknown) => {
    if (exc instanceof ApiError && exc.status === 401) return router.replace('/login');
    setError(exc instanceof Error ? exc.message : 'Something went wrong.');
  };
  // Other tabs show their own errors; only an expired sign-in is handled here.
  const explain = (exc: unknown) => {
    if (exc instanceof ApiError && exc.status === 401) router.replace('/login');
    return exc instanceof Error ? exc.message : 'Something went wrong.';
  };

  useEffect(() => {
    Promise.all([api.businesses.list(), api.businesses.runs(Number(id)), api.auth.me()])
      .then(async ([{ businesses }, { runs: savedRuns }, { user }]) => {
        const current = businesses.find((b) => String(b.id) === id);
        setBusiness(current);
        setRuns(savedRuns);
        // Guests open workspaces named after the samples, so show that sample straight away.
        if (user.username.startsWith('guest-')) {
          const match = (await tools.samples()).samples.find((s) => s.name === current?.name);
          if (match) await loadSample(match.id);
        }
      })
      .catch(fail);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(event.target.files ?? []);
    if (!picked.length) return;
    event.target.value = '';
    setError(undefined); setResult(undefined); setPreview(undefined); setSaved(undefined); setSample(undefined); setImportNotes([]);
    if (sample) { // the sample's cash and loan figures must not carry over to the owner's own file
      setOpening(''); setBuffer('0'); setLoan({ principal: '', annual_rate: '12', months: '12' });
      setScenario({ receipts_pct: '0', payments_pct: '0', extra_monthly_cost: '0', delay_months: '0' });
    }
    if (picked.reduce((sum, f) => sum + f.size, 0) > 20 * 1024 * 1024) return setError('Choose files smaller than 20 MB in total.');
    setBusy(true);
    try {
      const files = await Promise.all(picked.map(async (f) => ({ filename: f.name, content_b64: toBase64(await f.arrayBuffer()) })));
      // Registers and bank statements are added up into one monthly table first.
      const converted = await tools.convert(files);
      const useTable = converted.csv && (converted.kind === 'converted' || (converted.header_row ?? 0) > 0);
      const next = useTable
        ? { name: converted.kind === 'converted' ? `Monthly table from ${picked.map((f) => f.name).join(' + ')}`.slice(0, 200) + '.csv' : `${picked[0].name}.csv`, b64: toBase64(new TextEncoder().encode(converted.csv).buffer as ArrayBuffer) }
        : { name: files[0].filename, b64: files[0].content_b64 };
      setImportNotes(converted.notes ?? []);
      if (converted.opening_cash != null) setOpening(String(converted.opening_cash));
      setFile(next);
      const p = await api.analysis.preview(next.name, next.b64);
      setPreview(p);
      setMapping(p.suggested_mapping);
    } catch (exc) { setFile(undefined); fail(exc); } finally { setBusy(false); }
  };

  const loadSample = async (sampleId: string) => {
    setError(undefined); setResult(undefined); setSaved(undefined); setImportNotes([]); setBusy(true);
    try {
      const next = await tools.sample(sampleId);
      const { filename: name, content_b64: b64 } = next.files.financials;
      const p = await api.analysis.preview(name, b64);
      const chosen = next.options;
      setSample(next); setFile({ name, b64 }); setPreview(p); setMapping(p.suggested_mapping);
      setPolicies({ duplicate_policy: 'Reject', missing_policy: 'Reject', invalid_policy: 'Reject' }); setCashBasis(false);
      setOpening(String(chosen.opening_cash ?? '')); setBuffer(String(chosen.buffer ?? 0));
      setScenario({ receipts_pct: '0', payments_pct: '0', extra_monthly_cost: '0', delay_months: '0' });
      setLoan({ principal: chosen.loan ? String(chosen.loan.principal) : '', annual_rate: String(chosen.loan?.annual_rate ?? 12), months: String(chosen.loan?.months ?? 12) });
      const out = await api.analysis.run(name, b64, p.suggested_mapping, chosen);
      setResult(out); setTarget('revenue');
    } catch (exc) { fail(exc); } finally { setBusy(false); }
  };

  const options = useMemo<AnalysisOptions>(() => {
    const principal = num(loan.principal);
    return {
      ...policies,
      cash_basis: cashBasis,
      opening_cash: num(opening) ?? null,
      buffer: num(buffer) ?? 0,
      scenario: {
        receipts_pct: num(scenario.receipts_pct) ?? 0, payments_pct: num(scenario.payments_pct) ?? 0,
        extra_monthly_cost: num(scenario.extra_monthly_cost) ?? 0, delay_months: Math.max(0, Math.round(num(scenario.delay_months) ?? 0)),
      },
      loan: principal ? { principal, annual_rate: num(loan.annual_rate) ?? 0, months: Math.max(1, Math.round(num(loan.months) ?? 1)), upfront_spend: principal } : undefined,
    } as AnalysisOptions;
  }, [policies, cashBasis, opening, buffer, scenario, loan]);

  const run = async () => {
    if (!file) return;
    setError(undefined); setSaved(undefined); setBusy(true);
    try {
      const out = await api.analysis.run(file.name, file.b64, mapping, options);
      setResult(out);
      if (out.ok && out.forecasts) setTarget(Object.keys(out.forecasts)[0]);
    } catch (exc) { fail(exc); } finally { setBusy(false); }
  };

  const save = async () => {
    if (!result?.ok || !business) return;
    try {
      const digest = Array.from(new TextEncoder().encode(JSON.stringify(result)).slice(0, 16)).join('') + Date.now();
      await api.businesses.saveRun(business.id, {
        label: `${file?.name ?? 'analysis'} — ${new Date().toLocaleString()}`,
        digest, payload: { mapping, options, result },
        summary: { period: result.period, kpis: result.kpis },
      });
      setRuns((await api.businesses.runs(business.id)).runs);
      setSaved('Saved to this workspace.');
    } catch (exc) { fail(exc); }
  };

  const report = async () => {
    if (!file || !business) return;
    setError(undefined); setReporting(true);
    try {
      const pdf = await tools.report({ business: business.name, filename: file.name, content_b64: file.b64, mapping, options });
      download(pdf, `${business.name.replace(/[^\w]+/g, '_')}_report.pdf`, 'application/pdf');
    } catch (exc) { fail(exc); } finally { setReporting(false); }
  };
  const summaryText = result?.ok && result.kpis && result.period ? [
    `${business?.name ?? 'Business'}: ${result.period.from} to ${result.period.to}`,
    `Revenue Rs ${money(result.kpis['Total revenue'])}, expenses Rs ${money(result.kpis['Total expenses'])}, profit Rs ${money(result.kpis['Estimated profit'])}`,
    result.health ? `Health score ${result.health.score}/100 (${result.health.band})` : '',
    ...(result.alerts ?? []).filter((a) => a.Priority !== 'Information').slice(0, 3).map((a) => `${a.Finding}: ${a.Action}`),
    'Prepared with Udyog Mitra',
  ].filter(Boolean).join('\n') : '';

  const series = result?.forecasts?.[target];
  const cash = result?.cash;
  const openHistory = async (run: RunSummary) => {
    setError(undefined);
    setHistoryLoadingId(run.id);
    try {
      const response = await api.businesses.loadRun(Number(id), run.id);
      const saved = response.payload as { result?: Analysis };
      if (!saved?.result?.ok) throw new Error('This saved analysis does not contain a viewable result.');
      setSelectedHistory({ id: run.id, label: run.label, createdAt: run.created_at, result: saved.result });
    } catch (exc) { fail(exc); } finally { setHistoryLoadingId(null); }
  };
  const comparison = (metric: 'revenue' | 'expenses') => {
    const oldPoints = selectedHistory?.result.forecasts?.[metric]?.actual ?? [];
    const newPoints = result?.forecasts?.[metric]?.actual ?? [];
    return [
      { label: 'Saved analysis', color: '#8b5cf6', points: oldPoints.map((point) => ({ x: point.date, y: point.value })) },
      { label: 'Current upload', color: '#3b82f6', points: newPoints.map((point) => ({ x: point.date, y: point.value })) },
    ];
  };

  return (
    <main className='min-h-screen bg-zinc-50 text-zinc-950 dark:bg-[#090d16] dark:text-zinc-100'>
      <div className='mx-auto max-w-6xl space-y-5 px-4 pb-24 pt-5 sm:px-8 sm:pt-8'>
      <header className='flex items-center justify-between gap-4'>
        <Link href='/dashboard' className='inline-flex items-center gap-2 text-sm text-zinc-500 transition hover:text-blue-600 dark:text-zinc-400 dark:hover:text-blue-300'><span aria-hidden>←</span> {t('All workspaces')}</Link>
        <div className='flex items-center gap-2'><LanguageSelect /><ThemeToggle /></div>
      </header>

      <section className='dashboard-hero theme-hover-card relative overflow-hidden rounded-[28px] border border-blue-200/80 px-6 py-7 text-zinc-950 shadow-sm shadow-blue-950/5 dark:border-blue-900/30 dark:text-white sm:px-9 sm:py-9'>
        <div className='pointer-events-none absolute -right-12 -top-28 size-72 rounded-full bg-blue-400/25 blur-3xl dark:bg-blue-500/20' />
        <div className='relative flex flex-col justify-between gap-6 sm:flex-row sm:items-end'>
          <div className='min-w-0'>
            <span className='mb-3 inline-flex items-center gap-2 rounded-full border border-blue-200 bg-white/75 px-3 py-1.5 text-xs text-blue-700 shadow-sm dark:border-white/10 dark:bg-white/[0.06] dark:text-blue-100'><BriefcaseBusiness size={13} /> Financial workspace</span>
            <h1 className='truncate text-3xl font-semibold tracking-tight sm:text-4xl'>{business?.name ?? 'Workspace'}</h1>
            <p className='mt-2 max-w-xl text-sm leading-6 text-zinc-600 dark:text-slate-300'>Upload monthly records to review business performance, forecast revenue, and explore cash scenarios.</p>
          </div>
        </div>
      </section>

      <section className='grid gap-3 sm:grid-cols-3' aria-label='Workspace overview'>
        <article className='theme-hover-card min-w-0 rounded-2xl border border-zinc-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-[#111722]'><p className='text-xs text-zinc-500 dark:text-zinc-400'>Saved analyses</p><p className='mt-2 text-2xl font-semibold'>{runs.length}</p><p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>Reports saved for this business</p></article>
        <article className='theme-hover-card min-w-0 rounded-2xl border border-zinc-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-[#111722]'><p className='text-xs text-zinc-500 dark:text-zinc-400'>Current upload</p><p className='mt-2 truncate text-base font-semibold'>{file?.name ?? 'No file selected'}</p><p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>{preview ? `${preview.rows} rows ready to map` : 'CSV or Excel monthly records'}</p></article>
        <article className='theme-hover-card min-w-0 rounded-2xl border border-zinc-200/80 bg-white p-4 dark:border-white/[0.08] dark:bg-[#111722]'><p className='text-xs text-zinc-500 dark:text-zinc-400'>Analysis status</p><p className='mt-2 text-base font-semibold'>{result?.ok ? 'Analysis ready' : result ? 'Needs attention' : 'Ready to begin'}</p><p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>{result?.period ? `${result.period.from} – ${result.period.to}` : 'Your data stays on your server'}</p></article>
      </section>

      <nav aria-label='Workspace sections' className='-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0'>
        <div className='flex w-max gap-1 rounded-2xl border border-zinc-200/80 bg-white p-1 dark:border-white/[0.08] dark:bg-[#111722]'>
          {TABS.map(([key, text]) => <button key={key} type='button' aria-current={tab === key ? 'page' : undefined} onClick={() => setTab(key)} className={`min-h-10 whitespace-nowrap rounded-xl px-4 text-sm font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${tab === key ? 'bg-blue-600 text-white' : 'text-zinc-600 hover:bg-zinc-100 dark:text-zinc-300 dark:hover:bg-white/5'}`}>{t(text)}</button>)}
        </div>
      </nav>

      {/* Panels stay mounted, so switching sections keeps uploads and results. */}
      <div hidden={tab !== 'customers'}><CustomersPanel sample={sample?.files.invoices} onError={explain} /></div>
      <div hidden={tab !== 'transactions'}><TransactionsPanel businessId={Number(id)} sample={sample?.files.transactions} onError={explain} /></div>
      <div hidden={tab !== 'invoices'}><InvoicePanel onError={explain} /></div>
      <div hidden={tab !== 'schemes'}><SchemesPanel key={sample?.id ?? 'own'} businessId={Number(id)} analysis={result?.ok ? result : undefined} sample={sample}
        loan={loan} onStart={() => setTab('analysis')} onError={explain} /></div>
      <div hidden={tab !== 'reminders'}><RemindersPanel onError={explain} /></div>

      <div hidden={tab !== 'analysis'} className='space-y-5'>
      {runs.length > 0 && <section className='theme-hover-card rounded-2xl border border-zinc-200/80 bg-white p-5 dark:border-white/[0.08] dark:bg-[#111722]'>
        <div className='mb-3 flex items-center justify-between'><div><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Workspace history</p><h2 className='mt-1 text-lg font-semibold'>Recent analyses</h2></div><FileChartColumnIncreasing size={18} className='text-zinc-400' /></div>
        <ul className='grid gap-2 sm:grid-cols-2 lg:grid-cols-3'>{runs.slice(0, 3).map((run) => <li key={run.id} className='min-w-0'>
          <button type='button' onClick={() => void openHistory(run)} disabled={historyLoadingId !== null} aria-expanded={selectedHistory?.id === run.id} className={`theme-hover-card flex w-full min-w-0 items-center gap-3 rounded-xl border border-transparent p-3 text-left transition hover:bg-blue-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:opacity-60 dark:hover:bg-blue-500/10 ${selectedHistory?.id === run.id ? 'bg-blue-50 ring-1 ring-blue-200 dark:bg-blue-500/10 dark:ring-blue-400/30' : 'bg-zinc-50 dark:bg-white/[0.03]'}`}>
            <span className='min-w-0 flex-1'><span className='block truncate text-sm font-medium'>{historyLoadingId === run.id ? 'Loading saved analysis…' : run.label}</span><span className='mt-1 block text-xs text-zinc-500 dark:text-zinc-400'>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(run.created_at))} · Click to view and compare</span></span><ArrowUpRight size={15} className='shrink-0 text-zinc-400' />
          </button>
        </li>)}</ul>
        {selectedHistory && <div className='mt-4 rounded-2xl border border-blue-200/70 bg-blue-50/40 p-4 dark:border-blue-300/10 dark:bg-blue-500/[0.04]'>
          <div className='mb-4 flex flex-wrap items-start justify-between gap-3'><div><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Selected saved run</p><h3 className='mt-1 font-semibold'>{selectedHistory.label}</h3><p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(selectedHistory.createdAt))}</p></div><button type='button' onClick={() => setSelectedHistory(undefined)} className='theme-hover-button rounded-lg px-2 py-1 text-xs text-zinc-500 hover:bg-white dark:hover:bg-white/10'>Close</button></div>
          {result?.ok && result.forecasts ? <>
            <p className='mb-3 text-sm text-zinc-600 dark:text-zinc-300'>Compare this saved analysis with the current upload. Hover or focus graph points to inspect exact values.</p>
            <div className='grid gap-4 lg:grid-cols-2'>
              {(['revenue', 'expenses'] as const).map((metric) => <section key={metric} className='theme-hover-card rounded-xl border border-zinc-200/70 bg-white p-3 dark:border-white/10 dark:bg-[#111722]'><h4 className='mb-2 text-sm font-semibold'>{label(metric)} · saved vs current</h4><LineChart series={comparison(metric)} height={220} /></section>)}
            </div>
          </> : <>
            <div className='mb-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4'>{(['Total revenue', 'Total expenses', 'Estimated profit', 'Period margin (%)'] as const).map((metric) => <div key={metric} className='theme-hover-card rounded-xl border border-zinc-200/70 bg-white p-3 dark:border-white/10 dark:bg-[#111722]'><p className='text-xs text-zinc-500 dark:text-zinc-400'>{metric}</p><p className='mt-1 font-semibold tabular-nums'>{metric === 'Period margin (%)' ? (selectedHistory.result.kpis?.[metric] == null ? 'Undefined' : `${selectedHistory.result.kpis[metric]!.toFixed(1)}%`) : money(selectedHistory.result.kpis?.[metric])}</p></div>)}</div>
            <p className='mb-3 text-sm text-zinc-600 dark:text-zinc-300'>Saved trends are shown below. Upload and run current data to compare both runs on the same graphs.</p>
            <div className='grid gap-4 lg:grid-cols-2'>{(['revenue', 'expenses'] as const).map((metric) => <section key={metric} className='theme-hover-card rounded-xl border border-zinc-200/70 bg-white p-3 dark:border-white/10 dark:bg-[#111722]'><h4 className='mb-2 text-sm font-semibold'>{label(metric)} · saved analysis</h4><LineChart series={[{ label: 'Saved analysis', color: '#8b5cf6', points: (selectedHistory.result.forecasts?.[metric]?.actual ?? []).map((point) => ({ x: point.date, y: point.value })) }]} height={220} /></section>)}</div>
          </>}
        </div>}
      </section>}

      <section id='upload' className='scroll-mt-5 rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-sm dark:border-white/[0.08] dark:bg-[#111722] sm:p-6'>
        <div className='mb-4 flex items-start gap-3'><span className='grid size-10 shrink-0 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300'><Upload size={18} /></span><div><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Start an analysis</p><h2 className='mt-1 font-semibold'>{t('Upload your business records')}</h2></div></div>
        <label className='group flex min-h-28 cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-zinc-300 bg-zinc-50/70 px-4 py-5 text-center transition hover:border-blue-400 hover:bg-blue-50/50 focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-500/20 dark:border-white/15 dark:bg-white/[0.02] dark:hover:border-blue-400/50 dark:hover:bg-blue-500/[0.04]'>
          <span className='text-sm font-medium text-zinc-800 group-hover:text-blue-700 dark:text-zinc-100 dark:group-hover:text-blue-200'>{file ? file.name : 'Choose one or more CSV or Excel files'}</span>
          <span className='text-xs text-zinc-500 dark:text-zinc-400'>{busy ? 'Reading and checking your file…' : 'CSV, XLSX or XLS · Click to browse'}</span>
          <input type='file' multiple accept='.csv,text/csv,.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,.xls,application/vnd.ms-excel' onChange={onFile} disabled={busy} aria-label='Choose a CSV or Excel financial file' className='sr-only' />
        </label>
        <p className='mt-3 max-w-3xl text-xs leading-5 text-zinc-500 dark:text-zinc-400'>Upload a monthly table, a bank statement, or a sales register together with a purchase register; Tally exports work. Needs at least two months; 12+ for validated forecasts, 30+ for seasonal models. The file is processed on your server and not stored unless you save the analysis.</p>
        <Notes items={importNotes} />
        <SamplePicker active={sample} busy={busy} onPick={(sampleId) => void loadSample(sampleId)} />
      </section>

      {preview && (
        <>
          <section className={card}>
            <div className='mb-5 flex flex-wrap items-center justify-between gap-3'><div><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Step 2 · Data setup</p><h2 className='mt-1 text-lg font-semibold'>Map your columns</h2></div><span className='rounded-full bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700 dark:bg-blue-500/10 dark:text-blue-200'>{preview.rows.toLocaleString()} rows read</span></div>
            <div className='grid gap-3 sm:grid-cols-2'>
              {FIELDS.map((f) => (
                <label key={f.key} className='text-sm text-zinc-700 dark:text-zinc-200'>
                  {f.label}{f.required && <span className='text-red-500'> *</span>}
                  <select className={input} value={mapping[f.key] ?? ''}
                    onChange={(e) => setMapping({ ...mapping, [f.key]: e.target.value || undefined })}>
                    <option value=''>{f.required ? 'Choose a column…' : '(not provided)'}</option>
                    {preview.columns.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
              ))}
            </div>
            <div className='mb-2 mt-5 flex items-center justify-between gap-3'><p className='text-xs font-medium text-zinc-600 dark:text-zinc-300'>File preview</p><span className='text-[11px] text-zinc-500 dark:text-zinc-400'>First {preview.sample.length} rows</span></div>
            <div className='overflow-x-auto rounded-2xl border border-zinc-200 dark:border-white/10'>
              <table className='w-full min-w-[640px] border-collapse text-xs'>
                <thead className='bg-zinc-50 dark:bg-white/[0.04]'><tr>{preview.columns.map((c) => <th key={c} className='whitespace-nowrap px-4 py-3 text-left font-semibold text-zinc-600 dark:text-zinc-300'>{c}</th>)}</tr></thead>
                <tbody>{preview.sample.map((r, i) => <tr key={i} className='border-t border-zinc-100 transition-colors odd:bg-white even:bg-zinc-50/70 hover:bg-blue-50/60 dark:border-white/[0.06] dark:odd:bg-transparent dark:even:bg-white/[0.025] dark:hover:bg-blue-500/[0.06]'>{preview.columns.map((c) => <td key={c} className='whitespace-nowrap px-4 py-2.5 font-mono tabular-nums text-zinc-700 dark:text-zinc-300'>{r[c]}</td>)}</tr>)}</tbody>
              </table>
            </div>
            <div className='mt-4 grid gap-3 sm:grid-cols-3'>
              {([['duplicate_policy', 'Duplicate months', ['Reject', 'Sum']], ['missing_policy', 'Missing months', ['Reject', 'Zero']], ['invalid_policy', 'Invalid rows', ['Reject', 'Exclude']]] as const).map(([key, text, choices]) => (
                <label key={key} className='text-sm'>{text}
                  <select className={input} value={policies[key]} onChange={(e) => setPolicies({ ...policies, [key]: e.target.value })}>
                    {choices.map((c) => <option key={c} value={c}>{c === 'Reject' ? 'Block analysis' : c === 'Sum' ? 'Sum additive rows' : c === 'Zero' ? 'Treat as zero activity' : 'Exclude them'}</option>)}
                  </select>
                </label>
              ))}
            </div>
            <label className='mt-3 flex items-start gap-2 text-sm'>
              <input type='checkbox' checked={cashBasis} onChange={(e) => setCashBasis(e.target.checked)} className='mt-1' />
              <span>My books are cash-basis (revenue and expenses equal money received and paid). Only needed if you have no cash columns.</span>
            </label>
          </section>

          <section className={card}>
            <h2 className='mb-3 font-semibold'>3. Cash, scenario and loan <span className='text-xs font-normal text-neutral-500'>(optional)</span></h2>
            <div className='grid gap-3 sm:grid-cols-2'>
              <label className='text-sm'>Cash balance before the first uploaded month
                <input className={input} inputMode='decimal' value={opening} onChange={(e) => setOpening(e.target.value)} placeholder='Required for the cash projection' /></label>
              <label className='text-sm'>Minimum cash buffer
                <input className={input} inputMode='decimal' value={buffer} onChange={(e) => setBuffer(e.target.value)} /></label>
              {([['receipts_pct', 'Change in receipts (%)'], ['payments_pct', 'Change in payments (%)'], ['extra_monthly_cost', 'Extra monthly cost'], ['delay_months', 'Receipts delayed (months)']] as const).map(([key, text]) => (
                <label key={key} className='text-sm'>{text}
                  <input className={input} inputMode='decimal' value={scenario[key]} onChange={(e) => setScenario({ ...scenario, [key]: e.target.value })} /></label>
              ))}
              <label className='text-sm'>Loan amount
                <input className={input} inputMode='decimal' value={loan.principal} onChange={(e) => setLoan({ ...loan, principal: e.target.value })} placeholder='Leave empty for no loan' /></label>
              <div className='grid grid-cols-2 gap-3'>
                <label className='text-sm'>Rate (% p.a.)
                  <input className={input} inputMode='decimal' value={loan.annual_rate} onChange={(e) => setLoan({ ...loan, annual_rate: e.target.value })} /></label>
                <label className='text-sm'>Tenure (months)
                  <input className={input} inputMode='numeric' value={loan.months} onChange={(e) => setLoan({ ...loan, months: e.target.value })} /></label>
              </div>
            </div>
            <p className='mt-2 text-xs text-neutral-500'>Scenario and loan figures are your assumptions, not predictions. The loan check shows repayment arithmetic and cash headroom, not bank approval. First instalment is assumed in the first forecast month.</p>
            <button onClick={run} disabled={busy} className='theme-hover-button g-button mt-4 h-10 px-5 text-sm font-medium hover:cursor-pointer disabled:opacity-50'>
              {busy ? 'Analysing…' : t('Validate and run analysis')}
            </button>
          </section>
        </>
      )}

      {error && <p role='alert' className='text-sm text-red-500'>{error}</p>}

      {result && !result.ok && (
        <section className={`${card} border-red-500/50`}>
          <h2 className='mb-2 font-semibold text-red-400'>The data needs attention</h2>
          <ul className='list-disc space-y-1 pl-5 text-sm'>{result.errors.map((e) => <li key={e}>{e}</li>)}</ul>
        </section>
      )}

      {result?.ok && result.kpis && result.period && (
        <>
          <div className='grid grid-cols-1 gap-4 lg:grid-cols-4'>
          {result.warnings.map((w) => <p key={w} className='rounded-2xl border border-amber-500/20 bg-amber-500/5 px-4 py-3 text-sm text-amber-700 dark:text-amber-300 lg:col-span-4'>⚠ {w}</p>)}
          <section className='theme-hover-card relative overflow-hidden rounded-[26px] border border-blue-900/30 bg-[#101a2c] p-5 text-white shadow-sm sm:p-6 lg:col-span-2'>
            <div className='pointer-events-none absolute -right-16 -top-24 size-56 rounded-full bg-blue-500/15 blur-3xl' />
            <div className='relative'>
              <div className='mb-6 flex flex-wrap items-start justify-between gap-3'><div><p className='text-xs font-medium uppercase tracking-[0.16em] text-blue-200'>Financial overview</p><h2 className='mt-1 text-lg font-semibold'>{t('Business performance')}</h2></div><span className='rounded-full border border-white/10 bg-white/[0.06] px-3 py-1.5 text-xs text-slate-300'>{result.period.from} – {result.period.to}</span></div>
              <div className='grid grid-cols-2 gap-3'>
                {(['Total revenue', 'Total expenses', 'Estimated profit'] as const).map((k) => (
                  <div key={k} className='theme-hover-card rounded-2xl border border-white/[0.08] bg-white/[0.04] p-4'><p className='text-xs text-slate-300'>{t(k)}</p><p className='mt-2 text-xl font-semibold tracking-tight tabular-nums sm:text-2xl'>{money(result.kpis![k])}</p></div>
                ))}
                <div className='theme-hover-card rounded-2xl border border-blue-300/20 bg-blue-500/10 p-4'><p className='text-xs text-blue-100'>{t('Period margin')}</p><p className='mt-2 text-xl font-semibold tracking-tight tabular-nums text-blue-100 sm:text-2xl'>{result.kpis['Period margin (%)'] == null ? 'Undefined' : `${result.kpis['Period margin (%)']!.toFixed(1)}%`}</p></div>
              </div>
              <p className='mt-4 text-xs text-slate-400'>{result.period.months} months included · figures reflect the uploaded records</p>
            </div>
          </section>

          <section className={`${card} lg:col-span-2`}>
            <div className='mb-2'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Monthly comparison</p><h2 className='mt-1 text-lg font-semibold'>{t('Revenue and expenses')}</h2><p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>Actual values from your uploaded records</p></div>
            <MonthlyBars revenue={result.forecasts?.revenue?.actual} expenses={result.forecasts?.expenses?.actual} />
          </section>

          {result.forecasts?.revenue?.actual && result.forecasts?.expenses?.actual && <section className={`${card} lg:col-span-2`}>
            <div className='mb-2'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Trend comparison</p><h2 className='mt-1 text-lg font-semibold'>Revenue vs expenses</h2><p className='mt-1 text-xs text-zinc-500 dark:text-zinc-400'>Monthly actuals on the same scale</p></div>
            <LineChart series={[
              { label: 'Revenue', color: '#3b82f6', points: result.forecasts.revenue.actual.map((point) => ({ x: point.date, y: point.value })) },
              { label: 'Expenses', color: '#8b5cf6', points: result.forecasts.expenses.actual.map((point) => ({ x: point.date, y: point.value })) },
            ]} height={240} />
          </section>}

          <section className={`${card} lg:col-span-1`}>
            <div className='mb-1'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Profitability</p><h2 className='mt-1 text-lg font-semibold'>Margin gauge</h2></div>
            <MarginGauge value={result.kpis['Period margin (%)']} />
          </section>

          <section className={`${card} lg:col-span-1`}>
            <div className='mb-1'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Period breakdown</p><h2 className='mt-1 text-lg font-semibold'>Revenue split</h2></div>
            <RevenueDonut revenue={result.kpis['Total revenue']} expenses={result.kpis['Total expenses']} profit={result.kpis['Estimated profit']} />
          </section>

          {result.health && <HealthScore health={result.health} />}
          {result.loan_readiness && <LoanReadiness readiness={result.loan_readiness} />}

          {result.alerts && (
            <section className={`${card} lg:col-span-2`}>
              <div className='mb-4'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Signals from your data</p><h2 className='mt-1 text-lg font-semibold'>{t('Evidence and suggested actions')}</h2></div>
              <ul className='space-y-2.5 text-sm'>
                {result.alerts.map((a) => (
                  <li key={a.Finding} className='theme-hover-card rounded-2xl border border-zinc-100 bg-zinc-50/70 p-3.5 dark:border-white/[0.06] dark:bg-white/[0.025]'><span className='mb-1.5 inline-flex rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-700 dark:bg-blue-500/10 dark:text-blue-200'>{a.Priority}</span><p className='font-semibold'>{a.Finding}</p>
                    <p className='mt-1 text-xs leading-5 text-zinc-600 dark:text-zinc-400'>{a.Evidence}</p><p className='mt-1 text-xs leading-5 text-zinc-500 dark:text-zinc-400'>{a.Action}</p></li>
                ))}
              </ul>
            </section>
          )}

          <AiRecommendations analysis={result} card={card} onError={fail} />

          {series && result.forecasts && (
            <section className={`${card} ${cash ? 'lg:col-span-2' : 'lg:col-span-4'}`}>
              <div className='mb-2 flex flex-wrap items-center justify-between gap-2'>
                <div><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Historical + projected</p><h2 className='mt-1 text-lg font-semibold'>{t('Forecast')}</h2></div>
                <select aria-label='Forecast metric' className='h-10 min-w-36 rounded-xl border border-zinc-200 bg-zinc-50 px-3 text-sm dark:border-white/10 dark:bg-[#0d131e]' value={target} onChange={(e) => setTarget(e.target.value)}>
                  {Object.keys(result.forecasts).map((k) => <option key={k} value={k}>{label(k)}</option>)}
                </select>
              </div>
              <p className='mb-1 text-xs text-zinc-500 dark:text-zinc-400'>Model <strong className='text-zinc-800 dark:text-zinc-200'>{series.model}</strong>
                {series.holdout && <> · holdout MAE {money(series.holdout.mae)}, RMSE {money(series.holdout.rmse)}</>}</p>
              <LineChart
                series={[
                  { label: 'Actual', color: '#3b82f6', points: series.actual.map((p) => ({ x: p.date, y: p.value })) },
                  { label: 'Forecast', color: '#8b5cf6', dashed: true, points: [
                    ...series.actual.slice(-1).map((p) => ({ x: p.date, y: p.value })),
                    ...series.forecast.map((p) => ({ x: p.date, y: p.prediction }))] },
                ]}
                band={series.forecast.map((p) => ({ x: p.date, lower: p.lower, upper: p.upper }))}
              />
              <div className='mt-4 overflow-x-auto rounded-xl border border-zinc-200 dark:border-white/10'>
                <table className='w-full min-w-[440px] text-xs'>
                  <thead className='bg-zinc-50 text-left text-zinc-500 dark:bg-white/[0.04] dark:text-zinc-400'><tr><th className='px-3 py-2.5 font-medium'>Model</th><th className='px-3 py-2.5 font-medium'>Status</th><th className='px-3 py-2.5 font-medium'>CV MAE</th><th className='px-3 py-2.5 font-medium'>CV RMSE</th></tr></thead>
                  <tbody>{series.comparison.map((c) => (
                    <tr key={c.Model} className='border-t border-zinc-100 dark:border-white/[0.06]'><td className='px-3 py-2.5'>{c.Model}</td><td className='px-3 py-2.5'>{c.Status}</td><td className='px-3 py-2.5 font-mono tabular-nums'>{money(c['CV MAE'])}</td><td className='px-3 py-2.5 font-mono tabular-nums'>{money(c['CV RMSE'])}</td></tr>))}</tbody>
                </table>
              </div>
              {series.notes.map((n) => <p key={n} className='mt-2 text-xs text-neutral-500'>{n}</p>)}
            </section>
          )}

          {cash && (
            <section className={`${card} lg:col-span-2`}>
              <div className='mb-2'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>Planning view</p><h2 className='mt-1 text-lg font-semibold'>{t('Cash projection')}</h2></div>
              <LineChart
                threshold={cash.buffer > 0 ? { y: cash.buffer, label: 'Buffer' } : undefined}
                series={Object.entries(cash.projections).map(([name, p], i) => ({
                  label: name, color: ['#3b82f6', '#8b5cf6', '#38bdf8'][i % 3], dashed: i > 0,
                  points: p.rows.map((r) => ({ x: r.date, y: r.closing_cash })) }))}
                band={cash.projections.Baseline?.rows.map((r) => ({ x: r.date, lower: r.lower, upper: r.upper }))}
              />
              <div className='mt-4 grid gap-3 sm:grid-cols-3'>
              {Object.entries(cash.projections).map(([name, p]) => (
                  <div key={name} className='theme-hover-card rounded-2xl border border-zinc-100 bg-zinc-50/70 p-3 text-sm dark:border-white/[0.06] dark:bg-white/[0.025]'>
                    <p className='mb-1 font-semibold'>{name}</p>
                    <p className='text-xs text-zinc-500 dark:text-zinc-400'>Lowest: {money(p.summary['Lowest projected cash'] as number)}</p>
                    <p className='text-xs text-zinc-500 dark:text-zinc-400'>At horizon: {money(p.summary['Closing cash at horizon'] as number)}</p>
                    <p className={p.summary['First month below buffer'] ? 'mt-1 text-xs text-red-500 dark:text-red-300' : 'mt-1 text-xs text-zinc-500 dark:text-zinc-400'}>
                      Below buffer: {(p.summary['First month below buffer'] as string) ?? 'not in horizon'}</p>
                    {p.receipts_shifted_beyond_horizon > 0 && <p className='text-amber-400'>{money(p.receipts_shifted_beyond_horizon)} of receipts delayed beyond the horizon</p>}
                  </div>))}
              </div>
            </section>
          )}
          {!cash && <p className='rounded-2xl border border-dashed border-zinc-300 px-4 py-3 text-sm text-zinc-500 dark:border-white/15 dark:text-zinc-400 lg:col-span-4'>Enter your opening cash balance (and map both cash columns) to see the cash projection.</p>}

          {result.loan && (
            <section className={`${card} lg:col-span-4`}>
              <h2 className='mb-2 font-semibold'>Loan repayment</h2>
              <p className='text-sm'>EMI <strong>{money(result.loan.emi)}</strong> · total interest <strong>{money(result.loan.total_interest)}</strong></p>
              <div className='mt-3 max-h-64 overflow-auto rounded-xl border border-zinc-200 dark:border-white/10'>
                <table className='w-full min-w-[600px] text-xs'>
                  <thead className='sticky top-0 bg-zinc-50 text-left text-zinc-500 dark:bg-[#0d131e] dark:text-zinc-400'><tr><th className='px-3 py-2'>#</th><th className='px-3 py-2'>Month</th><th className='px-3 py-2'>Payment</th><th className='px-3 py-2'>Interest</th><th className='px-3 py-2'>Principal</th><th className='px-3 py-2'>Remaining</th></tr></thead>
                  <tbody>{result.loan.schedule.map((r) => (
                    <tr key={r.month} className='border-t border-zinc-100 dark:border-white/[0.06]'><td className='px-3 py-2 font-mono'>{r.month}</td><td className='px-3 py-2'>{r.date}</td><td className='px-3 py-2 font-mono tabular-nums'>{money(r.payment)}</td><td className='px-3 py-2 font-mono tabular-nums'>{money(r.interest)}</td><td className='px-3 py-2 font-mono tabular-nums'>{money(r.principal)}</td><td className='px-3 py-2 font-mono tabular-nums'>{money(r.remaining)}</td></tr>))}</tbody>
                </table>
              </div>
            </section>
          )}

          <div className='flex flex-wrap items-center gap-3 lg:col-span-4'>
            <button onClick={save} className='theme-hover-button inline-flex h-11 items-center gap-2 rounded-xl bg-blue-600 px-5 text-sm font-semibold text-white transition hover:bg-blue-500'>{t('Save this analysis')}</button>
            <button type='button' onClick={() => void report()} disabled={reporting} className={button}><FileDown size={16} />{reporting ? 'Preparing…' : t('Download PDF report')}</button>
            <button type='button' onClick={() => { setTab('schemes'); window.scrollTo({ top: 0 }); }} className={button}><Landmark size={16} />{t('See government schemes')}</button>
            <a className={button} target='_blank' rel='noreferrer' href={`https://wa.me/?text=${encodeURIComponent(summaryText)}`}><MessageSquareShare size={16} />{t('Share on WhatsApp')}</a>
            <a className={button} href={`mailto:?subject=${encodeURIComponent(`${business?.name ?? 'Business'} summary`)}&body=${encodeURIComponent(summaryText)}`}><Mail size={16} />{t('Send by email')}</a>
            {saved && <span className='text-sm text-green-500'>{saved}</span>}
          </div>
          </div>
        </>
      )}
      </div>
      </div>
      <AiChatBot analysis={result?.ok ? result : undefined} onError={fail} />
    </main>
  );
}
