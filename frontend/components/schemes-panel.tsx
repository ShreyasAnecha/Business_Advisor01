'use client';
import { useEffect, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { Analysis } from '@/lib/api';
import { money } from '@/lib/files';
import { SampleFiles, Scheme, SchemeMatches, SchemeProfile, tools } from '@/lib/tools';
import { Alert, Heading, Tile, card, input, muted, primary } from '@/components/tool-ui';
import { useT } from '@/lib/i18n';

const START: SchemeProfile = { activity: 'services', udyam: false, women_sc_st: false, new_venture: false };
const ACTIVITIES: [SchemeProfile['activity'], string][] = [['manufacturing', 'Manufacturing'], ['food_processing', 'Food processing'], ['services', 'Services'], ['trading', 'Shop or trading'], ['artisan', 'Traditional craft or trade, by hand']];
const QUESTIONS: ['udyam' | 'women_sc_st' | 'new_venture', string][] = [['udyam', 'Registered on Udyam'], ['women_sc_st', 'At least 51% owned by a woman, SC or ST person'], ['new_venture', 'Money is for starting a new venture']];
const STATUS = {
  may_fit: ['May fit', 'bg-blue-50 text-blue-700 dark:bg-blue-500/10 dark:text-blue-200'],
  check: ['Check first', 'bg-amber-500/10 text-amber-700 dark:text-amber-300'],
  closed: ['Not open now', 'bg-zinc-100 text-zinc-600 dark:bg-white/[0.07] dark:text-zinc-300'],
} as const;
const day = (iso: string) => new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(`${iso}T00:00:00`));

function SchemeCard({ scheme }: { scheme: Scheme }) {
  const t = useT();
  const [text, tone] = STATUS[scheme.status as keyof typeof STATUS];
  return (
    <li className='flex flex-col rounded-2xl border border-zinc-100 bg-zinc-50/70 p-4 dark:border-white/[0.06] dark:bg-white/[0.025]'>
      <div className='flex items-start justify-between gap-3'><h3 className='text-sm font-semibold'>{scheme.name}</h3><span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${tone}`}>{t(text)}</span></div>
      <p className='mt-1.5 text-sm leading-6 text-zinc-700 dark:text-zinc-200'>{scheme.benefit}</p>
      <p className='mt-3 text-xs font-medium'>Why it is listed</p>
      <ul className={`mt-1 list-disc space-y-0.5 pl-4 ${muted}`}>{scheme.why.map((w) => <li key={w}>{w}.</li>)}</ul>
      {scheme.confirm.length > 0 && <><p className='mt-3 text-xs font-medium'>Make sure that</p>
        <ul className={`mt-1 list-disc space-y-0.5 pl-4 ${muted}`}>{scheme.confirm.map((c) => <li key={c}>{c}.</li>)}</ul></>}
      <a href={scheme.link} target='_blank' rel='noreferrer' aria-label={`Official page for ${scheme.name}`} className='mt-auto inline-flex items-center gap-1 self-start pt-3 text-sm font-medium text-blue-600 hover:underline dark:text-blue-300'>Official page <ArrowUpRight size={14} /></a>
    </li>
  );
}

export function SchemesPanel({ businessId, analysis, sample, loan, onStart, onError }: {
  businessId: number; analysis?: Analysis; sample?: SampleFiles; loan: { principal: string; annual_rate: string; months: string };
  onStart: () => void; onError: (exc: unknown) => string;
}) {
  const t = useT();
  const key = `udyog-schemes-${businessId}`;
  const [profile, setProfile] = useState<SchemeProfile>();
  const [need, setNeed] = useState<string>(); // undefined: follow the loan amount from the analysis form
  const [matches, setMatches] = useState<SchemeMatches>();
  const [error, setError] = useState<string>();

  // A sample brings its own answers; the owner's answers are remembered in this browser only.
  useEffect(() => {
    if (sample) return setProfile({ ...START, ...sample.profile });
    try { setProfile({ ...START, ...JSON.parse(localStorage.getItem(key) ?? '{}') }); } catch { setProfile(START); }
  }, [sample, key]);

  const amountText = need ?? loan.principal;
  const amount = Number(amountText.replace(/,/g, ''));
  const valid = Number.isFinite(amount) && amount >= 0 && amount <= 1e12;
  const rate = Number(loan.annual_rate), months = Math.round(Number(loan.months));
  // The loan form's rate and tenure only mean something once a loan amount was entered there.
  const terms = Number(loan.principal) > 0 && rate >= 0 && rate <= 100 && months >= 1 && months <= 600;

  useEffect(() => {
    if (!analysis || !profile || !valid) return;
    let current = true;
    const timer = setTimeout(() => {
      tools.schemes(analysis, { ...profile, need: amount, ...(terms ? { annual_rate: rate, months } : {}) })
        .then((r) => { if (current) { setMatches(r); setError(undefined); } })
        .catch((exc) => { if (current) { setMatches(undefined); setError(onError(exc)); } });
    }, 300);
    return () => { current = false; clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis, profile, amount, valid, terms, rate, months]);

  const change = (part: Partial<SchemeProfile>) => {
    const next = { ...(profile ?? START), ...part };
    if (!sample) try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* private browsing: keep for this visit only */ }
    setProfile(next);
  };
  const p = profile ?? START;
  const shown = matches?.items.filter((i) => i.status !== 'no') ?? [];
  const others = matches?.items.filter((i) => i.status === 'no') ?? [];
  const figures = matches?.figures;

  return (
    <div className='space-y-4'>
      <section className={card}>
        <Heading eyebrow={t('Support for your business')} title={t('Government schemes')} text='Your sales, surplus and collections come from your analysis. Answer these few questions to see which central government schemes may fit.' />
        <div className='grid gap-3 sm:grid-cols-2'>
          <label className='text-sm'>Type of business<select className={input} value={p.activity} onChange={(e) => change({ activity: e.target.value as SchemeProfile['activity'] })}>{ACTIVITIES.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select></label>
          <label className='text-sm'>Money you need (Rs)<input className={input} inputMode='decimal' value={amountText} aria-invalid={!valid} onChange={(e) => setNeed(e.target.value)} placeholder='Leave empty if you are not sure' /></label>
        </div>
        <div className='mt-4 flex flex-wrap gap-x-6 gap-y-3'>{QUESTIONS.map(([name, text]) => <label key={name} className='flex items-center gap-2 text-sm'><input type='checkbox' checked={p[name]} onChange={(e) => change({ [name]: e.target.checked })} />{text}</label>)}</div>
        {!valid && <div className='mt-3'><Alert>Enter the amount as a number, such as 500000.</Alert></div>}
        {error && <div className='mt-3'><Alert>{error}</Alert></div>}
      </section>

      {!analysis && <section className={card}><p className='text-sm'>Run a financial analysis first, so schemes can be matched to your own figures.</p><button type='button' className={`${primary} mt-4`} onClick={onStart}>Go to financial analysis</button></section>}

      {analysis && matches && figures && <>
        <section className='grid gap-3 sm:grid-cols-3' aria-label={t('Based on your figures')}>
          <Tile label='Yearly sales' value={money(figures.turnover)} note={`${figures.size} by sales${figures.estimated ? ', estimated from under 12 months' : ''}`} />
          <Tile label='Average monthly surplus' value={money(figures.average_surplus)} tone={figures.average_surplus < 0 ? 'bad' : undefined} note={figures.affordable_principal > 0 ? `Could support a loan of about ${money(figures.affordable_principal)}` : 'No room for a new loan right now'} />
          <Tile label='Sales collected' value={figures.collected === null ? '—' : `${figures.collected.toFixed(0)}%`} note={figures.collected === null ? 'Needs cash columns in your records' : 'Of the last 12 months of sales'} />
        </section>
        <section className={card}>
          <Heading eyebrow={t('Based on your figures')} title={t('Schemes to look at')} text={`${matches.note} Rules last checked on ${day(matches.checked_on)}.`} />
          <ul className='grid gap-3 lg:grid-cols-2'>{shown.map((s) => <SchemeCard key={s.id} scheme={s} />)}</ul>
          {others.length > 0 && <details className='mt-4'><summary className='cursor-pointer text-sm font-medium'>Schemes that do not match right now ({others.length})</summary>
            <ul className={`mt-2 space-y-1.5 ${muted}`}>{others.map((s) => <li key={s.id}><span className='font-medium text-zinc-700 dark:text-zinc-200'>{s.name}:</span> {s.why.join('. ')}.</li>)}</ul></details>}
        </section>
      </>}
    </div>
  );
}
