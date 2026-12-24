import type { Metadata } from 'next';
import { Suspense } from 'react';

export const metadata: Metadata = {
  title: 'Options Volatility & Skew | US Cross-Asset Market Monitor',
  description: 'THETADATA FREE EOD · 1-DAY DELAYED · Locally estimated BSM IV and Delta, skew, IV Rank and matrix.',
};

export default function OptionsLayout({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<div className="p-6 font-mono">Options · THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV / Δ</div>}>{children}</Suspense>;
}
