import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'CTA Live Positioning & CFTC Leveraged Funds | US Cross-Asset Quant Terminal',
  description:
    'Systematic CTA real-time trend positioning, historical charts, trigger pivots & 1-week scenario flow simulator alongside official U.S. CFTC TFF Leveraged Funds and Disaggregated Managed Money net positioning.',
};

export default function PositioningLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <>{children}</>;
}
