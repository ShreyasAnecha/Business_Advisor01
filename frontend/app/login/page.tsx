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

type Mode = 'login' | 'register';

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
  const [values, setValues] = useState({ username: '', password: '', confirm: '' });
  const [error, setError] = useState<string>();
  const [submitting, setSubmitting] = useState(false);

  const set = (name: keyof typeof values) => (event: ChangeEvent<HTMLInputElement>) =>
    setValues((previous) => ({ ...previous, [name]: event.target.value }));

  const switchMode = () => {
    setMode((m) => (m === 'login' ? 'register' : 'login'));
    setValues({ username: '', password: '', confirm: '' });
    setError(undefined);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(undefined);
    if (mode === 'register' && values.password !== values.confirm) {
      setError('Passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      if (mode === 'register') await api.auth.register(values.username, values.password);
      else await api.auth.login(values.username, values.password);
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

  const username = {
    label: 'Username',
    required: true,
    type: 'text' as const,
    placeholder: 'Enter your username',
    autoComplete: 'username',
    onChange: set('username'),
  };

  const formFields =
    mode === 'login'
      ? {
          header: 'Welcome back',
          subHeader: 'Sign in to Udyog Mitra',
          fields: [
            username,
            {
              label: 'Password',
              required: true,
              type: 'password' as const,
              placeholder: 'Enter your password',
              minLength: 1,
              autoComplete: 'current-password',
              onChange: set('password'),
            },
          ],
          submitButton: 'Sign in',
          textVariantButton: "New here? Create an account",
        }
      : {
          header: 'Create your account',
          subHeader: 'Accounts and saved analyses stay on the server you run.',
          fields: [
            { ...username, placeholder: '3–64 letters, numbers, . - _' },
            {
              label: 'Password',
              required: true,
              type: 'password' as const,
              placeholder: 'At least 12 characters',
              minLength: 12,
              autoComplete: 'new-password',
              onChange: set('password'),
            },
            {
              label: 'Confirm password',
              required: true,
              type: 'password' as const,
              placeholder: 'Repeat your password',
              minLength: 12,
              autoComplete: 'new-password',
              onChange: set('confirm'),
            },
          ],
          submitButton: 'Create account',
          textVariantButton: 'Already have an account? Sign in',
        };

  return (
    <section className='relative flex max-lg:justify-center'>
      <div className='absolute right-5 top-5 z-30'><ThemeToggle /></div>
      {/* Left Side */}
      <span className='relative flex h-[100dvh] flex-col justify-center w-1/2 max-lg:hidden'>
        <Ripple mainCircleSize={100} />
        <TechOrbitDisplay iconsArray={iconsArray} text='Udyog Mitra' />
      </span>

      {/* Right Side */}
      <span className='w-1/2 h-[100dvh] flex flex-col justify-center items-center max-lg:w-full max-lg:px-[10%]'>
        <AuthTabs
          key={mode} /* remount so the reveal animation replays */
          formFields={formFields}
          goTo={switchMode}
          handleSubmit={handleSubmit}
          errorField={error}
          isSubmitting={submitting}
          footer={<div className='mt-4 w-full max-w-md md:w-96'>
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
