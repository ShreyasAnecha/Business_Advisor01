'use client';
import { LANGUAGES, Language, setLanguage, useLanguage } from '@/lib/i18n';

export function LanguageSelect() {
  return (
    <select aria-label='Language' value={useLanguage()} onChange={(e) => setLanguage(e.target.value as Language)}
      className='theme-hover-button h-10 rounded-full border border-zinc-200 bg-transparent px-3 text-sm text-zinc-600 outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-white/10 dark:bg-[#090d16] dark:text-zinc-300'>
      {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
    </select>
  );
}
