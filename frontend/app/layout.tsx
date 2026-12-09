import './globals.css';
import { IBM_Plex_Mono, Lora, Yeseva_One } from 'next/font/google';

// Self-hosted at build time by next/font, so the page needs no runtime call to Google Fonts.
const display = Yeseva_One({ weight: '400', subsets: ['latin', 'vietnamese'], variable: '--font-display', display: 'swap' });
const body = Lora({ weight: ['400', '500', '600', '700'], style: ['normal', 'italic'], subsets: ['latin', 'vietnamese'], variable: '--font-body', display: 'swap' });
const mono = IBM_Plex_Mono({ weight: ['400', '500'], subsets: ['latin', 'vietnamese'], variable: '--font-mono', display: 'swap' });

export const metadata = { title: 'CloudRCA · Investigation desk', description: 'Evidence-led incident investigations' };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="vi" className={`${display.variable} ${body.variable} ${mono.variable}`}><body>{children}</body></html>;
}
