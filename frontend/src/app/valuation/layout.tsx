import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'US Major Index Valuation Trends (NDX · SPX · DJI) | US Cross-Asset Market Monitor',
  description:
    'Historical PE, PS, PB, PCF, P/FCF, FCF Yield, and Aggregate Free Cash Flow trends for Nasdaq 100 (NDX), S&P 500 (SPX), and Dow Jones 30 (DJI) computed strictly from official U.S. SEC EDGAR XBRL filings and official ETF holdings.',
};

export default function ValuationLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <>{children}</>;
}
