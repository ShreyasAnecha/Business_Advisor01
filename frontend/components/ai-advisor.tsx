'use client';
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Bot, Sparkles, X } from 'lucide-react';
import { AiStatus, Analysis, api, ApiError, ChatReply, ChatTurn, RecommendationReply } from '@/lib/api';

type Props = { analysis: Analysis; card: string; onError: (exc: unknown) => void };
const SUGGESTIONS = ['Why did profit change last month?', 'What is the revenue forecast?', 'Will cash fall below my buffer?'];
const notice = 'mt-2 text-xs leading-5 text-amber-700 dark:text-amber-300';
const small = 'mt-2 text-[11px] text-zinc-500 dark:text-zinc-500';
const GEMINI_NOTE = 'Sends your monthly figures to Google Gemini. On its free tier, use sample data only. AI can make mistakes.';

function useAiStatus() {
  const [status, setStatus] = useState<AiStatus>();
  useEffect(() => { api.ai.status().then(setStatus).catch(() => setStatus({ enabled: false, model: null })); }, []);
  return status;
}
const mode = (status?: AiStatus) => (!status ? 'AI advisor' : status.enabled ? 'Powered by Gemini' : 'Offline mode');
const messageOf = (exc: unknown) => (exc instanceof Error ? exc.message : 'Something went wrong.');

/** Chat bot in the bottom left corner. It stays mounted when closed, so the conversation is kept. */
export function AiChatBot({ analysis, onError }: { analysis?: Analysis; onError: Props['onError'] }) {
  const status = useAiStatus();
  const [open, setOpen] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const [turns, setTurns] = useState<(ChatTurn & Pick<ChatReply, 'source' | 'notice'>)[]>([]);
  const [question, setQuestion] = useState('');
  const [pending, setPending] = useState<string>();
  const [error, setError] = useState<string>();
  const current = useRef(analysis);
  const log = useRef<HTMLDivElement>(null);

  // A new analysis has new figures, so earlier answers no longer apply.
  useEffect(() => { current.current = analysis; setTurns([]); setPending(undefined); setError(undefined); }, [analysis]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [turns, pending, open]);
  useEffect(() => { if (open) field.current?.focus(); }, [open]);

  const close = () => { setOpen(false); launcher.current?.focus(); };
  const onKeyDown = (event: KeyboardEvent) => { if (event.key === 'Escape' && open) close(); };

  const ask = async (text: string) => {
    const asked = text.trim();
    if (!asked || pending || !analysis) return;
    setError(undefined); setPending(asked); setQuestion('');
    try {
      const history = turns.slice(-4).map(({ question, answer }) => ({ question, answer }));
      const reply = await api.ai.chat(analysis, asked, history);
      if (current.current === analysis) setTurns((all) => [...all, { question: asked, ...reply }]);
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 401) return onError(exc);
      if (current.current === analysis) { setError(messageOf(exc)); setQuestion(asked); }
    } finally { if (current.current === analysis) setPending(undefined); }
  };
  const submit = (event: FormEvent) => { event.preventDefault(); void ask(question); };
  const bubble = 'ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-2xl bg-blue-600 px-3.5 py-2 text-white';

  return (
    <div className='fixed bottom-4 left-4 z-40 sm:bottom-6 sm:left-6' onKeyDown={onKeyDown}>
      <div id='ai-chat-panel' role='dialog' aria-labelledby='ai-chat-heading' hidden={!open} className='absolute bottom-full left-0 mb-3 w-[calc(100vw-2rem)] overflow-hidden rounded-3xl border border-zinc-200/80 bg-white shadow-2xl shadow-black/20 dark:border-white/[0.08] dark:bg-[#111722] sm:w-96'>
        <div className='pointer-events-none absolute -right-12 -top-16 size-48 rounded-full bg-blue-500/10 blur-3xl' />
        <div className='relative flex max-h-[min(34rem,calc(100dvh-7rem))] flex-col p-4 sm:p-5'>
          <div className='flex items-start gap-3'>
            <span className='grid size-10 shrink-0 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300'><Bot size={18} /></span>
            <div className='min-w-0 flex-1'><p className='text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300'>{mode(status)}</p><h2 id='ai-chat-heading' className='mt-1 font-semibold'>AI business advisor</h2></div>
            <button type='button' onClick={close} aria-label='Close chat' className='grid size-9 shrink-0 place-items-center rounded-lg text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-white/10 dark:hover:text-white'><X size={16} /></button>
          </div>
          <div ref={log} role='log' aria-label='Conversation' tabIndex={0} className='mt-4 min-h-0 flex-1 space-y-3 overflow-y-auto pr-1 text-sm leading-6'>
            {!analysis && <p className='text-zinc-600 dark:text-zinc-400'>Run an analysis first. Then ask me about your revenue, expenses, forecasts and cash.</p>}
            {analysis && turns.length === 0 && !pending && <>
              <p className='text-zinc-600 dark:text-zinc-400'>Ask about your uploaded financials, forecasts, and business performance.</p>
            <div className='mt-3 flex flex-wrap gap-2'>{SUGGESTIONS.map((s) => <button key={s} type='button' onClick={() => void ask(s)} className='rounded-full border border-zinc-200 px-3 py-1.5 text-left text-xs text-zinc-600 transition hover:border-blue-500 hover:text-blue-600 dark:border-white/10 dark:text-zinc-300 dark:hover:text-blue-300'>{s}</button>)}</div>
            </>}
            {turns.map((t, i) => (
              <div key={i} className='space-y-2'>
                <p className={bubble}>{t.question}</p>
                <div className='max-w-[92%] rounded-2xl border border-zinc-100 bg-zinc-50/70 px-3.5 py-2.5 dark:border-white/[0.06] dark:bg-white/[0.025]'>
                  <p className='whitespace-pre-wrap break-words'>{t.answer}</p>
                  {t.notice && <p className={notice}>{t.notice}</p>}
                </div>
              </div>
            ))}
            {pending && <div className='space-y-2'><p className={bubble}>{pending}</p><p className='text-zinc-500 dark:text-zinc-400'>Reading your figures…</p></div>}
          </div>
          <div className='pt-4'>
          {error && <p role='alert' className='mb-2 text-sm text-red-600 dark:text-red-400'>{error}</p>}
          <form onSubmit={submit} className='flex items-center gap-2 rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2.5 transition focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-500/15 dark:border-white/10 dark:bg-[#0d131e]'>
            <input ref={field} value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000} aria-label='Your question' disabled={!analysis} placeholder={analysis ? 'Ask a question…' : 'Run an analysis to start'} className='min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-zinc-400' />
            <button type='submit' disabled={!analysis || !question.trim() || !!pending} aria-label='Send question' className='grid size-8 shrink-0 place-items-center rounded-lg bg-blue-600 text-white transition hover:bg-blue-500 disabled:opacity-50'><ArrowUpRight size={16} /></button>
          </form>
          {status && <p className={small}>{status.enabled ? GEMINI_NOTE : 'Gemini is not set up, so answers come from the offline assistant.'}</p>}
          </div>
        </div>
      </div>
      <button ref={launcher} type='button' onClick={() => (open ? close() : setOpen(true))} aria-expanded={open} aria-controls='ai-chat-panel' className='theme-hover-button inline-flex h-12 items-center gap-2 rounded-full bg-blue-600 px-5 text-sm font-semibold text-white shadow-lg shadow-blue-950/30 transition hover:bg-blue-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-[#090d16]'><Bot size={20} />Ask AI</button>
    </div>
  );
}

export function AiRecommendations({ analysis, card, onError }: Props) {
  const status = useAiStatus();
  const [reply, setReply] = useState<RecommendationReply>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const current = useRef(analysis);
  useEffect(() => { current.current = analysis; setReply(undefined); setBusy(false); setError(undefined); }, [analysis]);

  const load = async () => {
    setBusy(true); setError(undefined);
    try {
      const next = await api.ai.recommendations(analysis);
      if (current.current === analysis) setReply(next);
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 401) return onError(exc);
      if (current.current === analysis) setError(messageOf(exc));
    } finally { if (current.current === analysis) setBusy(false); }
  };

  return (
    <section className={`${card} relative overflow-hidden lg:col-span-2`} aria-labelledby='ai-recommendations-heading'>
      <div className='pointer-events-none absolute -right-12 -top-16 size-48 rounded-full bg-violet-500/10 blur-3xl' />
      <div className='relative flex h-full flex-col'>
        <div className='flex items-start gap-3'><span className='grid size-10 shrink-0 place-items-center rounded-xl bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-300'><Sparkles size={18} /></span><div><p className='text-xs font-medium uppercase tracking-[0.15em] text-violet-600 dark:text-violet-300'>{mode(status)}</p><h2 id='ai-recommendations-heading' className='mt-1 text-lg font-semibold'>AI recommendations</h2></div></div>
        {!reply && <p className='mt-4 max-w-lg text-sm leading-6 text-zinc-600 dark:text-zinc-400'>Personalized next steps grounded in your trends and cash outlook, each with the figures behind it.</p>}
        {reply && (
          <div aria-live='polite'>
            {reply.notice && <p className={notice}>{reply.notice}</p>}
            <ul className='mt-4 space-y-2.5 text-sm'>
              {reply.items.map((item, i) => (
                <li key={i} className='theme-hover-card rounded-2xl border border-zinc-100 bg-zinc-50/70 p-3.5 dark:border-white/[0.06] dark:bg-white/[0.025]'>
                  <span className='mb-1.5 inline-flex rounded-full bg-violet-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-violet-700 dark:bg-violet-500/10 dark:text-violet-200'>{item.priority}</span>
                  <p className='font-semibold'>{item.title}</p>
                  <p className='mt-1 text-sm leading-6 text-zinc-700 dark:text-zinc-300'>{item.action}</p>
                  {item.reason && <p className='mt-1 text-xs leading-5 text-zinc-600 dark:text-zinc-400'>{item.reason}</p>}
                  <ul aria-label='Figures behind this' className='mt-2 space-y-1 border-l-2 border-violet-200 pl-3 text-xs leading-5 text-zinc-500 dark:border-violet-500/30 dark:text-zinc-400'>{item.evidence.map((fact) => <li key={fact}>{fact}</li>)}</ul>
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className='mt-auto pt-5'>
          {error && <p role='alert' className='mb-2 text-sm text-red-600 dark:text-red-400'>{error}</p>}
          <button type='button' onClick={() => void load()} disabled={busy} className='theme-hover-button inline-flex h-10 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-semibold text-white transition hover:bg-violet-500 disabled:opacity-60'>{busy ? 'Reading your figures…' : reply ? 'Refresh recommendations' : 'Get recommendations'}</button>
          {status && <p className={small}>{status.enabled ? GEMINI_NOTE : 'Gemini is not set up, so suggestions come from the built-in checks.'}</p>}
        </div>
      </div>
    </section>
  );
}
