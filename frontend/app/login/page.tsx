'use client';
import { useState, ChangeEvent, FormEvent, ReactNode } from 'react';
import { useRouter } from 'next/navigation';
import {
  IndianRupee,
  TrendingUp,
  Wallet,
  FileText,
  BarChart3,
  Landmark,
  Receipt,
  PieChart,
  Calculator,
} from 'lucide-react';

import { Ripple, AuthTabs, TechOrbitDisplay } from '@/components/ui/modern-animated-sign-in';
import { api, ApiError } from '@/lib/api';
import { tools } from '@/lib/tools';
import { ThemeToggle } from '@/components/theme-toggle';

type Mode = 'login' | 'register' | 'forgot' | 'reset';

interface OrbitIcon {
  component: () => ReactNode;
  className: string;
  duration?: number;
  delay?: number;
  radius?: number;
  path?: boolean;
  reverse?: boolean;
}

const icon = (Icon: typeof Wallet, size: number): (() => ReactNode) => {
  const Component = () => <Icon size={size} className='text-blue-500' strokeWidth={1.75} />;
  Component.displayName = `OrbitIcon(${Icon.displayName ?? 'icon'})`;
  return Component;
};

const iconsArray: OrbitIcon[] = [
  { component: icon(IndianRupee, 24), className: 'size-[30px] border-none bg-transparent', duration: 20, delay: 20, radius: 100, path: false },
  { component: icon(Wallet, 24), className: 'size-[30px] border-none bg-transparent', duration: 20, delay: 10, radius: 100, path: false },
  { component: icon(TrendingUp, 38), className: 'size-[50px] border-none bg-transparent', radius: 210, duration: 20, path: false },
  { component: icon(BarChart3, 38), className: 'size-[50px] border-none bg-transparent', radius: 210, duration: 20, delay: 20, path: false },
  { component: icon(Receipt, 24), className: 'size-[30px] border-none bg-transparent', duration: 20, delay: 20, radius: 150, path: false, reverse: true },
  { component: icon(Calculator, 24), className: 'size-[30px] border-none bg-transparent', duration: 20, delay: 10, radius: 150, path: false, reverse: true },
  { component: icon(Landmark, 38), className: 'size-[50px] border-none bg-transparent', radius: 270, duration: 20, path: false, reverse: true },
  { component: icon(PieChart, 38), className: 'size-[50px] border-none bg-transparent', radius: 270, duration: 20, delay: 60, path: false, reverse: true },
  { component: icon(FileText, 38), className: 'size-[50px] border-none bg-transparent', radius: 320, duration: 20, delay: 20, path: false },
];

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>('login');
  const [values, setValues] = useState({ email: '', password: '', confirm: '', code: '' });
  const [error, setError] = useState<string>();
  const [submitting, setSubmitting] = useState(false);

  const set = (name: keyof typeof values) => (event: ChangeEvent<HTMLInputElement>) =>
    setValues((previous) => ({ ...previous, [name]: event.target.value }));

  const show = (next: Mode) => {
    setMode(next);
    // The reset step still needs the email address; every other step starts empty.
    setValues((previous) => ({ email: next === 'reset' ? previous.email.trim() : '', password: '', confirm: '', code: '' }));
    setError(undefined);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(undefined);
    if ((mode === 'register' || mode === 'reset') && values.password !== values.confirm) {
      setError('Passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      if (mode === 'forgot') {
        await api.auth.forgot(values.email.trim());
        show('reset');
        setSubmitting(false);
        return;
      }
      if (mode === 'register') await api.auth.register(values.email.trim(), values.password);
      else if (mode === 'reset') await api.auth.reset(values.email, values.code.trim(), values.password);
      else await api.auth.login(values.email.trim(), values.password);
      router.replace('/dashboard');
      router.refresh();
    } catch (exc) {
      setError(exc instanceof ApiError ? exc.message : 'Something went wrong. Please try again.');
      setSubmitting(false);
    }
  };

  const explore = async () => {
    setError(undefined);
    setSubmitting(true);
    try {
      await tools.demo();
      router.replace('/dashboard');
      router.refresh();
    } catch (exc) {
      setError(exc instanceof ApiError ? exc.message : 'Something went wrong. Please try again.');
      setSubmitting(false);
    }
  };

  const email = {
    label: 'Email',
    required: true,
    type: 'email' as const,
    placeholder: 'Enter your email address',
    autoComplete: 'email',
    onChange: set('email'),
  };
  const newPassword = [
    { label: 'Password', required: true, type: 'password' as const, placeholder: 'At least 6 characters', minLength: 6, autoComplete: 'new-password', onChange: set('password') },
    { label: 'Confirm password', required: true, type: 'password' as const, placeholder: 'Repeat your password', minLength: 1, autoComplete: 'new-password', onChange: set('confirm') },
  ];

  const formFields = {
    login: {
      header: 'Welcome back',
      subHeader: 'Sign in to Udyog Mitra',
      fields: [
        // Plain text, so accounts made earlier with a username can still sign in.
        { ...email, type: 'text' as const, autoComplete: 'username' },
        { label: 'Password', required: true, type: 'password' as const, placeholder: 'Enter your password', minLength: 1, autoComplete: 'current-password', onChange: set('password') },
      ],
      submitButton: 'Sign in',
      textVariantButton: 'New here? Create an account',
    },
    register: {
      header: 'Create your account',
      subHeader: 'Use an email address you can open. Password reset codes are sent there.',
      fields: [email, ...newPassword],
      submitButton: 'Create account',
      textVariantButton: 'Already have an account? Sign in',
    },
    forgot: {
      header: 'Forgot your password?',
      subHeader: 'Enter the email address of your account and we will send you a reset code.',
      fields: [email],
      submitButton: 'Send code',
      textVariantButton: 'Back to sign in',
    },
    reset: {
      header: 'Choose a new password',
      subHeader: `If ${values.email} has an account here, a 6-digit code is on its way. It works for 15 minutes. Check your spam folder too.`,
      fields: [
        { label: 'Code', required: true, type: 'text' as const, placeholder: '6-digit code', autoComplete: 'one-time-code', onChange: set('code') },
        ...newPassword,
      ],
      submitButton: 'Change password',
      textVariantButton: 'Back to sign in',
    },
  }[mode];

  return (
    <section className='relative flex max-lg:justify-center'>
      <div className='absolute right-5 top-5 z-30'><ThemeToggle /></div>
      {/* Left Side */}
      <span className='relative flex h-[100dvh] flex-col justify-center w-1/2 max-lg:hidden'>
        <Ripple mainCircleSize={100} />
        <TechOrbitDisplay iconsArray={iconsArray} text='Udyog Mitra' tagline='Hisaab Aapka, Salaah Hamari' />
      </span>

      {/* Right Side */}
      <span className='w-1/2 h-[100dvh] flex flex-col justify-center items-center max-lg:w-full max-lg:px-[10%]'>
        <AuthTabs
          key={mode} /* remount so the reveal animation replays */
          formFields={formFields}
          goTo={() => show(mode === 'login' ? 'register' : 'login')}
          handleSubmit={handleSubmit}
          errorField={error}
          isSubmitting={submitting}
          footer={<div className='mt-4 w-full max-w-md md:w-96'>
        {mode === 'login' && <button type='button' onClick={() => show('forgot')} className='theme-hover-button mb-4 block text-sm text-blue-500 outline-hidden hover:cursor-pointer'>Forgot password?</button>}
        <button type='button' onClick={explore} disabled={submitting} className='g-button theme-hover-button h-10 w-full text-sm font-medium outline-hidden hover:cursor-pointer disabled:opacity-50'>
          Explore the demo without an account
        </button>
        <p className='mt-2 text-center text-xs text-neutral-500'>Opens five sample businesses with invented data.</p>
          </div>}
        />
      </span>
    </section>
  );
}
