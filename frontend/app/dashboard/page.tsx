'use client';

import { FormEvent, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { BriefcaseBusiness, Clock3, FileChartColumnIncreasing, MoreVertical, Pencil, Plus, Sparkles, Trash2, WalletCards, X } from 'lucide-react';
import { api, ApiError, Business, RunSummary, User } from '@/lib/api';
import { ThemeToggle } from '@/components/theme-toggle';

type RecentRun = RunSummary & { business: Business };

const dateLabel = (value: string) => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(date);
};

export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState<User>();
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [recentRuns, setRecentRuns] = useState<RecentRun[]>([]);
  const [savedRunCount, setSavedRunCount] = useState(0);
  const [name, setName] = useState('');
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [openMenu, setOpenMenu] = useState<number | null>(null);
  const [manageTarget, setManageTarget] = useState<Business | null>(null);
  const [manageName, setManageName] = useState('');
  const [manageMode, setManageMode] = useState<'rename' | 'delete' | null>(null);
  const [manageBusy, setManageBusy] = useState(false);

  const toLogin = useCallback(() => {
    router.replace('/login');
    router.refresh();
  }, [router]);

  const loadDashboard = useCallback(async () => {
    try {
      const [me, businessResponse] = await Promise.all([api.auth.me(), api.businesses.list()]);
      setUser(me.user);
      setBusinesses(businessResponse.businesses);
      const runGroups = await Promise.all(
        businessResponse.businesses.map(async (business) => {
          const { runs } = await api.businesses.runs(business.id);
          return runs.map((run) => ({ ...run, business }));
        })
      );
      const allRuns = runGroups.flat().sort((a, b) => b.created_at.localeCompare(a.created_at));
      setSavedRunCount(allRuns.length);
      setRecentRuns(allRuns.slice(0, 5));
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 401) return toLogin();
      setError(exc instanceof Error ? exc.message : 'Could not load your dashboard.');
    } finally {
      setLoading(false);
    }
  }, [toLogin]);

  useEffect(() => { void loadDashboard(); }, [loadDashboard]);

  const create = async (event: FormEvent) => {
    event.preventDefault();
    setError(undefined);
    setCreating(true);
    try {
      const created = await api.businesses.create(name.trim());
      setBusinesses((list) => [...list, created].sort((a, b) => a.name.localeCompare(b.name)));
      setName('');
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 401) return toLogin();
      setError(exc instanceof Error ? exc.message : 'Could not create the workspace.');
    } finally {
      setCreating(false);
    }
  };

  const signOut = async () => {
    await api.auth.logout().catch(() => undefined);
    toLogin();
  };

  const manageWorkspace = async (event: FormEvent) => {
    event.preventDefault();
    if (!manageTarget || !manageMode) return;
    setError(undefined);
    setManageBusy(true);
    try {
      if (manageMode === 'rename') {
        const updated = await api.businesses.rename(manageTarget.id, manageName.trim());
        setBusinesses((list) => list.map((business) => business.id === updated.id ? updated : business).sort((a, b) => a.name.localeCompare(b.name)));
        setRecentRuns((runs) => runs.map((run) => run.business.id === updated.id ? { ...run, business: updated } : run));
      } else {
        await api.businesses.remove(manageTarget.id);
        setBusinesses((list) => list.filter((business) => business.id !== manageTarget.id));
        setRecentRuns((runs) => runs.filter((run) => run.business.id !== manageTarget.id));
        await loadDashboard();
      }
      setManageTarget(null);
      setManageMode(null);
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 401) return toLogin();
      if (exc instanceof ApiError && (exc.status === 404 || exc.status === 405)) {
        setError('The running Python API does not have the workspace edit route loaded yet. Restart it from the project folder with: python -m uvicorn udyog.api:app --port 8000');
      } else {
        setError(exc instanceof Error ? exc.message : 'Could not update the workspace.');
      }
    } finally {
      setManageBusy(false);
    }
  };

  if (loading) return <main className="min-h-screen bg-zinc-50 p-8 text-sm text-zinc-500 dark:bg-[#090d16] dark:text-zinc-400">Loading your dashboard…</main>;

  const card = 'theme-hover-card rounded-3xl border border-zinc-200/80 bg-white p-5 shadow-sm shadow-zinc-950/[0.02] dark:border-white/[0.08] dark:bg-[#111722] dark:shadow-black/10';

  return (
    <main className="min-h-screen bg-zinc-50 text-zinc-950 dark:bg-[#090d16] dark:text-zinc-100">
      <div className="mx-auto max-w-[1440px] px-4 py-5 sm:px-8 sm:py-8">
        <header className="mb-8 flex items-center justify-between gap-4">
          <Link href="/dashboard" className="flex items-center gap-3" aria-label="Udyog Mitra dashboard">
            <span className="grid size-10 place-items-center rounded-2xl bg-blue-600 text-white shadow-lg shadow-blue-600/20"><BriefcaseBusiness size={19} /></span>
            <span><span className="block text-sm font-semibold tracking-tight">Udyog Mitra</span><span className="block text-xs text-zinc-500 dark:text-zinc-400">Business workspace</span></span>
          </Link>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-zinc-500 sm:inline dark:text-zinc-400">{user?.username}</span>
            <ThemeToggle />
            <button onClick={signOut} className="theme-hover-button rounded-full border border-zinc-200 px-4 py-2 text-sm font-medium transition hover:bg-zinc-100 dark:border-white/10 dark:hover:bg-white/5">Sign out</button>
          </div>
        </header>

        <section className="dashboard-hero relative mb-5 overflow-hidden rounded-[28px] px-6 py-8 text-zinc-950 shadow-sm shadow-blue-950/5 ring-1 ring-blue-200/80 transition-colors dark:text-white dark:ring-white/10 sm:px-9 sm:py-10">
          <div className="pointer-events-none absolute -right-16 -top-32 size-80 rounded-full bg-blue-400/30 blur-3xl transition-colors dark:bg-blue-500/20" />
          <div className="pointer-events-none absolute -bottom-36 right-1/3 size-64 rounded-full bg-indigo-400/25 blur-3xl transition-colors dark:bg-indigo-500/10" />
          <div className="relative flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
            <div className="max-w-xl">
              <span className="mb-4 inline-flex items-center gap-2 rounded-full border border-blue-200 bg-white/75 px-3 py-1.5 text-xs text-blue-700 shadow-sm dark:border-white/10 dark:bg-white/[0.06] dark:text-blue-100"><Sparkles size={13} /> Your business overview</span>
              <h1 className="break-words text-3xl font-semibold tracking-tight sm:text-4xl">Good to see you, {user?.username.split('@')[0] ?? 'there'}.</h1>
              <p className="mt-3 max-w-lg text-sm leading-6 text-zinc-600 dark:text-slate-300">Keep your financial work organized, review saved analyses, and start a new forecast when you’re ready.</p>
            </div>
          </div>
        </section>

        <section className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Workspace summary">
          <article className={card}><div className="flex items-center justify-between"><span className="text-sm text-zinc-500 dark:text-zinc-400">Workspaces</span><span className="grid size-9 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300"><BriefcaseBusiness size={17} /></span></div><p className="mt-4 text-3xl font-semibold tracking-tight">{businesses.length}</p><p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">Business profiles you manage</p></article>
          <article className={card}><div className="flex items-center justify-between"><span className="text-sm text-zinc-500 dark:text-zinc-400">Saved analyses</span><span className="grid size-9 place-items-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/10 dark:text-indigo-300"><FileChartColumnIncreasing size={17} /></span></div><p className="mt-4 text-3xl font-semibold tracking-tight">{savedRunCount}</p><p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">Saved reports across your workspaces</p></article>
          <article className={`${card} sm:col-span-2`}><div className="flex items-center justify-between"><span className="text-sm text-zinc-500 dark:text-zinc-400">Get started</span><span className="grid size-9 place-items-center rounded-xl bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-300"><WalletCards size={17} /></span></div><p className="mt-3 text-base font-semibold">Turn monthly records into a clearer plan.</p><p className="mt-1 text-xs leading-5 text-zinc-500 dark:text-zinc-400">Open a workspace to upload financials, compare forecasts, and explore cash scenarios.</p></article>
        </section>

        {error && <p role="alert" className="mb-4 rounded-2xl border border-red-500/20 bg-red-500/5 px-4 py-3 text-sm text-red-600 dark:text-red-300">{error}</p>}

        <section className="grid gap-5 xl:grid-cols-[1.35fr_0.85fr]">
          <div id="workspaces" className={card}>
            <div className="mb-5 flex flex-wrap items-end justify-between gap-3"><div><p className="text-xs font-medium uppercase tracking-[0.16em] text-blue-600 dark:text-blue-300">Your businesses</p><h2 className="mt-1 text-xl font-semibold tracking-tight">Workspaces</h2></div><span className="text-xs text-zinc-500 dark:text-zinc-400">{businesses.length} total</span></div>
            {businesses.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-zinc-300 px-5 py-8 text-center dark:border-white/15"><span className="mx-auto grid size-11 place-items-center rounded-2xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300"><BriefcaseBusiness size={19} /></span><h3 className="mt-3 text-sm font-semibold">Create your first workspace</h3><p className="mx-auto mt-1 max-w-sm text-xs leading-5 text-zinc-500 dark:text-zinc-400">Set up a profile for a business to start analyzing its financial records.</p></div>
            ) : (
              <ul className="grid gap-3 md:grid-cols-2">{businesses.map((business) => (
                <li key={business.id} className="relative">
                  <Link href={`/dashboard/${business.id}`} className="theme-hover-card group flex h-full min-h-[80px] items-center gap-3 rounded-2xl border border-zinc-200/80 p-4 pr-14 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/[0.08]">
                    <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-zinc-100 text-zinc-600 transition group-hover:bg-blue-100 group-hover:text-blue-700 dark:bg-white/[0.06] dark:text-zinc-300 dark:group-hover:bg-blue-500/15 dark:group-hover:text-blue-200"><BriefcaseBusiness size={18} /></span>
                    <span className="min-w-0 flex-1"><span className="block truncate text-sm font-semibold">{business.name}</span><span className="mt-1 block text-xs text-zinc-500 dark:text-zinc-400">Open financial workspace</span></span>
                    <span className="text-lg text-zinc-400 transition group-hover:translate-x-0.5 group-hover:text-blue-600">→</span>
                  </Link>
                  <button type="button" aria-label={`Manage ${business.name}`} aria-expanded={openMenu === business.id} onClick={() => setOpenMenu(openMenu === business.id ? null : business.id)} className="theme-hover-button absolute right-2 top-2 grid size-9 place-items-center rounded-xl text-zinc-500 transition hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-white/10 dark:hover:text-white"><MoreVertical size={18} /></button>
                  {openMenu === business.id && <div className="absolute right-2 top-12 z-20 w-40 rounded-xl border border-zinc-200 bg-white p-1.5 shadow-xl dark:border-white/10 dark:bg-[#171e2a]">
                    <button type="button" onClick={() => { setError(undefined); setManageTarget(business); setManageName(business.name); setManageMode('rename'); setOpenMenu(null); }} className="theme-hover-button flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-zinc-100 dark:hover:bg-white/5"><Pencil size={15} /> Edit workspace</button>
                    <button type="button" onClick={() => { setManageTarget(business); setManageMode('delete'); setOpenMenu(null); }} className="theme-hover-button flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-500/10"><Trash2 size={15} /> Delete</button>
                  </div>}
                </li>
              ))}</ul>
            )}
            <form onSubmit={create} className="mt-5 flex flex-col gap-2 border-t border-zinc-100 pt-5 sm:flex-row dark:border-white/[0.07]">
              <input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} required placeholder="Business name" aria-label="Business name" className="h-11 min-w-0 flex-1 rounded-xl border border-zinc-200 bg-transparent px-3 text-sm outline-none transition placeholder:text-zinc-400 focus:border-blue-500 focus:ring-2 focus:ring-blue-500/15 dark:border-white/10 dark:placeholder:text-zinc-500" />
              <button disabled={creating} className="theme-hover-button inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white transition hover:bg-blue-500 disabled:cursor-wait disabled:opacity-60"><Plus size={16} />{creating ? 'Creating…' : 'Create workspace'}</button>
            </form>
          </div>

          <aside className={card}>
            <div className="mb-5 flex items-center justify-between"><div><p className="text-xs font-medium uppercase tracking-[0.16em] text-blue-600 dark:text-blue-300">Latest activity</p><h2 className="mt-1 text-xl font-semibold tracking-tight">Recent analyses</h2></div><Clock3 size={18} className="text-zinc-400" /></div>
            {recentRuns.length === 0 ? (
              <div className="rounded-2xl bg-zinc-50 px-4 py-6 text-center dark:bg-white/[0.03]"><p className="text-sm font-medium">No saved analyses yet</p><p className="mt-1 text-xs leading-5 text-zinc-500 dark:text-zinc-400">Your saved reports will appear here after you run an analysis in a workspace.</p></div>
            ) : (
              <ul className="divide-y divide-zinc-100 dark:divide-white/[0.07]">{recentRuns.map((run) => (
                <li key={`${run.business.id}-${run.id}`}><Link href={`/dashboard/${run.business.id}`} className="group flex items-center gap-3 rounded-xl px-2 py-3.5 transition duration-200 hover:bg-blue-50/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 first:pt-0 last:pb-0 dark:hover:bg-blue-500/[0.06]">
                  <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-blue-50 text-blue-600 dark:bg-blue-500/10 dark:text-blue-300"><FileChartColumnIncreasing size={16} /></span>
                  <span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium">{run.label}</span><span className="mt-1 block truncate text-xs text-zinc-500 dark:text-zinc-400">{run.business.name} · {dateLabel(run.created_at)}</span></span>
                  <span className="text-zinc-400 transition group-hover:text-blue-600 dark:group-hover:text-blue-300">→</span>
                </Link></li>
              ))}</ul>
            )}
          </aside>
        </section>
        <footer className="px-1 pb-3 pt-5 text-center text-xs text-zinc-400 dark:text-zinc-500">Your financial data stays within the server you run.</footer>
      </div>
      {manageTarget && manageMode && <div className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !manageBusy) { setManageTarget(null); setManageMode(null); } }}>
        <form onSubmit={manageWorkspace} className="w-full max-w-md rounded-3xl border border-zinc-200 bg-white p-6 shadow-2xl dark:border-white/10 dark:bg-[#111722]">
          <div className="mb-5 flex items-start justify-between gap-4"><div><p className="text-xs font-medium uppercase tracking-[0.15em] text-blue-600 dark:text-blue-300">Workspace settings</p><h2 className="mt-1 text-xl font-semibold">{manageMode === 'rename' ? 'Edit workspace' : 'Delete workspace?'}</h2></div><button type="button" aria-label="Close" disabled={manageBusy} onClick={() => { setManageTarget(null); setManageMode(null); }} className="theme-hover-button rounded-lg p-1.5 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/10"><X size={18} /></button></div>
          {error && <p role="alert" className="mb-4 rounded-xl border border-red-500/20 bg-red-500/5 px-3 py-2 text-sm text-red-600 dark:text-red-300">{error}</p>}
          {manageMode === 'rename' ? <><label htmlFor="workspace-name" className="text-sm font-medium">Workspace name</label><input id="workspace-name" value={manageName} onChange={(event) => setManageName(event.target.value)} maxLength={120} required autoFocus className="mt-2 h-11 w-full rounded-xl border border-zinc-200 bg-transparent px-3 text-sm outline-none focus:border-blue-500 dark:border-white/10" /><div className="mt-5 flex justify-end gap-2"><button type="button" onClick={() => { setManageTarget(null); setManageMode(null); }} className="theme-hover-button rounded-xl px-4 py-2 text-sm hover:bg-zinc-100 dark:hover:bg-white/5">Cancel</button><button disabled={manageBusy} className="theme-hover-button rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-60">{manageBusy ? 'Saving…' : 'Save changes'}</button></div></> : <><p className="text-sm leading-6 text-zinc-600 dark:text-zinc-300">Delete <strong>{manageTarget.name}</strong> and its saved analyses and review records? This cannot be undone.</p><div className="mt-5 flex justify-end gap-2"><button type="button" onClick={() => { setManageTarget(null); setManageMode(null); }} className="theme-hover-button rounded-xl px-4 py-2 text-sm hover:bg-zinc-100 dark:hover:bg-white/5">Cancel</button><button disabled={manageBusy} className="theme-hover-button rounded-xl bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500 disabled:opacity-60">{manageBusy ? 'Deleting…' : 'Delete workspace'}</button></div></>}
        </form>
      </div>}
    </main>
  );
}
