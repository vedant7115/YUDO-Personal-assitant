import { createContext, useContext } from 'react';

export type ToastKind = 'success' | 'error';

/** Shared by ToastProvider (Toast.tsx) and every page that shows a toast. */
export const ToastContext = createContext<(text: string, kind?: ToastKind) => void>(() => {});

export const useToast = () => useContext(ToastContext);
