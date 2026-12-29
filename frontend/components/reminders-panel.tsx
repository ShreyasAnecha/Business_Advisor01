'use client';
import { useEffect, useState } from 'react';
import { CalendarPlus } from 'lucide-react';
import { download } from '@/lib/files';
import { Reminder, ReminderSettings, tools } from '@/lib/tools';
import { Alert, Heading, button, card, input, muted } from '@/components/tool-ui';
import { useT } from '@/lib/i18n';

const KEY = 'udyog-reminders';
const START: ReminderSettings = { gst: 'monthly', state_group: '22', tds: true, advance_tax: 'regular' };
const escape = (s: string) => s.replace(/([,;\\])/g, '\\$1');

/** Calendar file with an alert two days before each date, so reminders work outside the app. */
function calendar(items: Reminder[]) {
  const stamp = new Date().toISOString().replace(/[-:]|\.\d{3}/g, '');
  const events = items.flatMap((i) => ['BEGIN:VEVENT', `UID:${i.date}-${i.title.replace(/\W+/g, '')}@udyog-mitra`, `DTSTAMP:${stamp}`,
    `DTSTART;VALUE=DATE:${i.date.replace(/-/g, '')}`, `SUMMARY:${escape(i.title)}`, `DESCRIPTION:${escape(i.detail)}`,
    'BEGIN:VALARM', 'ACTION:DISPLAY', `DESCRIPTION:${escape(i.title)}`, 'TRIGGER:-P2D', 'END:VALARM', 'END:VEVENT']);
  return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Udyog Mitra//Reminders//EN', ...events, 'END:VCALENDAR', ''].join('\r\n');
}

export function RemindersPanel({ onError }: { onError: (exc: unknown) => string }) {
  const t = useT();
  const [settings, setSettings] = useState<ReminderSettings>();
  const [items, setItems] = useState<Reminder[]>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    try { setSettings({ ...START, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') }); } catch { setSettings(START); }
  }, []);
  useEffect(() => {
    if (!settings) return;
    let current = true;
    tools.reminders(settings).then((r) => { if (current) { setItems(r.items); setError(undefined); } }).catch((exc) => { if (current) setError(onError(exc)); });
    return () => { current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settings]);

  const change = (part: Partial<ReminderSettings>) => {
    const next = { ...(settings ?? START), ...part };
    try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* private browsing: keep for this visit only */ }
    setSettings(next);
  };
  const s = settings ?? START;

  return (
    <div className='space-y-4'>
      <section className={card}>
        <Heading eyebrow={t('Tax calendar')} title={t('GST and tax reminders')} text='Standard due dates for the next 60 days. The government sometimes extends a date, so confirm on the GST or income tax portal.' />
        <div className='grid gap-3 sm:grid-cols-2 lg:grid-cols-4'>
          <label className='text-sm'>GST returns<select className={input} value={s.gst} onChange={(e) => change({ gst: e.target.value as ReminderSettings['gst'] })}><option value='monthly'>Monthly</option><option value='quarterly'>Quarterly (QRMP)</option><option value='none'>Not registered</option></select></label>
          {s.gst === 'quarterly' && <label className='text-sm'>State group<select className={input} value={s.state_group} onChange={(e) => change({ state_group: e.target.value as ReminderSettings['state_group'] })}><option value='22'>22nd: Maharashtra, Gujarat, MP and the south</option><option value='24'>24th: all other states</option></select></label>}
          <label className='text-sm'>Advance tax<select className={input} value={s.advance_tax} onChange={(e) => change({ advance_tax: e.target.value as ReminderSettings['advance_tax'] })}><option value='regular'>Four instalments</option><option value='presumptive'>Presumptive (one payment)</option><option value='none'>Not applicable</option></select></label>
          <label className='flex items-center gap-2 self-end pb-2.5 text-sm'><input type='checkbox' checked={s.tds} onChange={(e) => change({ tds: e.target.checked })} />I deduct TDS</label>
        </div>
        {error && <div className='mt-3'><Alert>{error}</Alert></div>}
      </section>
      {items && <section className={card}>
        <div className='flex flex-wrap items-start justify-between gap-3'><Heading eyebrow={t('Next 60 days')} title={t('Coming up')} />{items.length > 0 && <button type='button' className={button} onClick={() => download(calendar(items), 'udyog_mitra_reminders.ics', 'text/calendar')}><CalendarPlus size={16} />{t('Add to calendar')}</button>}</div>
        {items.length === 0 ? <p className={muted}>Nothing is due with these settings.</p> : <ul className='divide-y divide-zinc-100 dark:divide-white/[0.07]'>{items.map((i) => (
          <li key={`${i.date}${i.title}`} className='flex items-start justify-between gap-4 py-3'><div><p className='text-sm font-medium'>{i.title}</p><p className={muted}>{i.detail}</p></div>
            <div className='shrink-0 text-right'><p className='text-sm font-medium tabular-nums'>{new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(`${i.date}T00:00:00`))}</p><p className={i.days_left <= 7 ? 'text-xs text-red-600 dark:text-red-300' : muted}>{i.days_left === 0 ? 'Today' : `${i.days_left} day${i.days_left === 1 ? '' : 's'} left`}</p></div></li>))}</ul>}
      </section>}
    </div>
  );
}
