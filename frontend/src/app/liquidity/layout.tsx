import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'US Market Liquidity Monitor | US Cross-Asset Market Monitor',
  description:
    'Real-data US macro market liquidity dashboard tracking SOFR-IORB, EFFR-IORB, HY OAS, CP-T-Bill Spread, NY Fed RDE, SRF Usage, Bank Reserves, Treasury Market Depth, MOVE Index, OFR FSI, Fed Net Liquidity, and NFCI.',
};

export default function LiquidityLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <>{children}</>;
}
