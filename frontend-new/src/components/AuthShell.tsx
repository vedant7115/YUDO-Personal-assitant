import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import logo from '../assets/yudo-icon-main.webp';
import heroBg from '../assets/final-bg.png';

/** Shared frame for login/signup/password pages: form on the left, brand art on the right (desktop). */
export function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="dark min-h-[100dvh] bg-bg text-ink">
      <div className="grid min-h-[100dvh] lg:grid-cols-2">
        <div className="flex flex-col px-6 py-8 sm:px-10">
          <Link to="/" className="flex items-center gap-2.5">
            <img src={logo} alt="" className="h-8 w-8 rounded-lg object-cover" />
            <span className="font-headline text-lg font-bold tracking-tight">YUDO</span>
          </Link>
          <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-10">
            <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
            <p className="mt-2 text-sm text-muted">{subtitle}</p>
            <div className="mt-8">{children}</div>
            {footer && <div className="mt-6 text-sm text-muted">{footer}</div>}
          </div>
        </div>
        <div className="relative hidden overflow-hidden lg:block">
          <img src={heroBg} alt="" className="absolute inset-0 h-full w-full object-cover" />
          <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent" />
          <div className="absolute inset-x-0 bottom-0 p-12">
            <p className="max-w-md font-headline text-3xl font-bold leading-tight text-white">Store your life. Recall anything.</p>
            <p className="mt-3 max-w-md text-sm text-white/70">
              Documents, notes, deadlines and goals in one place. Ask in plain language and YUDO answers from what you've saved.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
