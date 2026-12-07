import './globals.css';
export const metadata = { title: 'CloudRCA · Investigation desk', description: 'Evidence-led incident investigations' };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="vi"><body>{children}</body></html>;
}
