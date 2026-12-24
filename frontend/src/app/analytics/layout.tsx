import { Suspense } from 'react';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Cross-Asset Analysis & Data Hub | US Cross-Asset Market Monitor',
  description:
    'Compare liquidity, options and credit, sector breadth, peer volatility and dispersion. Review the calendar and data health. THETADATA FREE EOD · 1-DAY DELAYED · Local BSM IV and Delta estimates.',
};

export default function AnalyticsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <Suspense fallback={<div className="p-6 font-mono">Cross-Asset Analysis &amp; Data Hub…</div>}>{children}</Suspense>;
}
