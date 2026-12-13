import type { Metadata } from 'next';
import { headers } from 'next/headers';
// Figtree, the website's typeface (SIL OFL 1.1), served from this build: the security policy allows
// fonts from this origin only, so nothing is fetched from a font service.
import '@fontsource-variable/figtree';
import './globals.css';
import { SiteFooter } from '@/components/SiteFooter';
import { TopBar } from '@/components/TopBar';

export const metadata: Metadata = { title: 'IRA CARE dashboard', description: 'Carer dashboard for IRA CARE' };

/**
 * Reading the request headers makes every page render per request, which the Content-Security-
 * Policy needs: Next.js can only put this response's nonce (set by src/middleware.ts) on its
 * scripts when the page is rendered for that response, not prerendered at build time.
 */
export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await headers();
  return (
    <html lang="en-GB">
      <body>
        <a href="#main" className="skip-link">Skip to content</a>
        <TopBar />
        <main id="main">{children}</main>
        <SiteFooter />
      </body>
    </html>
  );
}
