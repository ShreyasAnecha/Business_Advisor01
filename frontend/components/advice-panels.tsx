'use client';
import type { Analysis } from '@/lib/api';
import { money } from '@/lib/files';
import { Heading, card, muted } from '@/components/tool-ui';
import { useT } from '@/lib/i18n';

const bar = (score: number) => (score >= 75 ? 'bg-blue-500' : score >= 50 ? 'bg-sky-400' : 'bg-red-400');

export function HealthScore({ health }: { health: NonNullable<Analysis['health']> }) {
  const t = useT();
  return (
    <section className={`${card} lg:col-span-2`}>
      <Heading eyebrow={t('Business health')} title={t('Health score')} />
      <div className='flex items-end gap-3'><p className='text-4xl font-semibold tracking-tight tabular-nums'>{health.score}<span className='text-base font-normal text-zinc-500 dark:text-zinc-400'> / 100</span></p><span className='mb-1 rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700 dark:bg-blue-500/10 dark:text-blue-200'>{t(health.band)}</span></div>
      <ul className='mt-5 space-y-4'>{health.checks.map((c) => (
        <li key={c.name}>
          <div className='flex items-baseline justify-between gap-3 text-sm'><span className='font-medium'>{t(c.name)}</span><span className='text-xs tabular-nums text-zinc-500 dark:text-zinc-400'>{c.score} / 100</span></div>
          <div className='mt-1.5 h-1.5 overflow-hidden rounded-full bg-zinc-100 dark:bg-white/[0.07]'><div className={`h-full rounded-full ${bar(c.score)}`} style={{ width: `${c.score}%` }} /></div>
          <p className={`mt-1 ${muted}`}>{c.evidence}. {c.score < 75 ? `${c.action}.` : `${c.target}.`}</p>
        </li>))}</ul>
      <p className={`mt-4 ${muted}`}>{health.note}</p>
    </section>
  );
}

const STATUS = {
  pass: ['Good', 'bg-blue-50 text-blue-700 dark:bg-blue-500/10 dark:text-blue-200'],
  watch: ['Watch', 'bg-amber-500/10 text-amber-700 dark:text-amber-300'],
  fail: ['Problem', 'bg-red-500/10 text-red-600 dark:text-red-300'],
} as const;

export function LoanReadiness({ readiness }: { readiness: NonNullable<Analysis['loan_readiness']> }) {
  const t = useT();
  return (
    <section className={`${card} lg:col-span-2`}>
      <Heading eyebrow={t('Borrowing')} title={t('Loan readiness')} />
      <p className='text-2xl font-semibold tracking-tight'>{t(readiness.verdict)}</p>
      <p className={`mt-2 ${muted}`}>{readiness.affordable_emi > 0
        ? `Your average surplus of ${money(readiness.average_surplus)} a month could support an EMI of about ${money(readiness.affordable_emi)}, or a loan of about ${money(readiness.affordable_principal)} at ${readiness.rate}% for ${readiness.months} months.`
        : 'Your records show no monthly surplus to repay a new loan from.'}</p>
      <ul className='mt-4 space-y-2.5'>{readiness.checks.map((c) => (
        <li key={c.name} className='rounded-2xl border border-zinc-100 bg-zinc-50/70 p-3.5 dark:border-white/[0.06] dark:bg-white/[0.025]'>
          <div className='flex items-center justify-between gap-3'><span className='text-sm font-medium'>{t(c.name)}</span><span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${STATUS[c.status][1]}`}>{t(STATUS[c.status][0])}</span></div>
          <p className={`mt-1 ${muted}`}>{c.evidence}.{c.status !== 'pass' && ` ${c.action}.`}</p>
        </li>))}</ul>
      <p className={`mt-4 ${muted}`}>{readiness.note}</p>
    </section>
  );
}
