import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Quant Research Lab | US Cross-Asset Quant Terminal',
  description:
    'Cross-asset Equity Volatility vs 5Y CDS divergence, sector fear breadth, multi-ticker peer comparison, 3x3 regime forward-return backtesting, and data health diagnostics.',
};

export default function AnalyticsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
