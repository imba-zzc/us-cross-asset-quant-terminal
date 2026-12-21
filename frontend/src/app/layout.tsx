import type { Metadata } from 'next';
import './globals.css';
import { ThemeProvider } from '../components/ThemeProvider';
import { LanguageProvider } from '../components/LanguageProvider';
import { MarketRefreshProvider } from '../components/MarketRefreshProvider';
import { CommandPalette } from '../components/CommandPalette';
import { THEME_STORAGE_KEY } from '../lib/theme';

export const metadata: Metadata = {
  title: 'US Cross-Asset Quant Terminal | 美股跨资产量化终端',
  description:
    'Cross-asset quantitative terminal covering US Equity Options IV/Skew (ThetaData Free EOD, local BSM), Big Tech & Neocloud 5Y CDS (DTCC SEC/CFTC), US Macro Market Liquidity (FRED/NY Fed/OFR), and Quantitative Research Lab.',
};

const themeInitScript = `
(function() {
  try {
    var saved = localStorage.getItem('${THEME_STORAGE_KEY}');
    var root = document.documentElement;
    if (saved === 'light') {
      root.classList.remove('dark');
      root.classList.add('light');
      root.style.colorScheme = 'light';
    } else {
      root.classList.add('dark');
      root.classList.remove('light');
      root.style.colorScheme = 'dark';
    }
  } catch (e) {}
})();
`;

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN" className="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="bg-terminal-bg text-slate-900 dark:text-slate-100 min-h-screen antialiased selection:bg-sky-500/25 dark:selection:bg-sky-500/30 selection:text-sky-900 dark:selection:text-sky-200 transition-colors duration-200">
        <ThemeProvider>
          <LanguageProvider>
            <MarketRefreshProvider>
              {children}
              <CommandPalette />
            </MarketRefreshProvider>
          </LanguageProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
