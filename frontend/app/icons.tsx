// Inline stroke icons (Lucide-style paths) so the UI uses no emoji or glyph icons.
const PATHS: Record<string, string> = {
  logo: 'M12 2 3 7v10l9 5 9-5V7l-9-5Zm0 0v20M3 7l9 5 9-5',
  incidents: 'M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z',
  results: 'M3 3v18h18M7 16v-5m5 5V7m5 9v-3',
  plus: 'M12 5v14M5 12h14',
  play: 'M6 4l14 8-14 8V4Z',
  close: 'M18 6 6 18M6 6l12 12',
  logout: 'M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4m7 14 5-5-5-5m5 5H9',
  link: 'M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4m14-7-5-5-5 5m5-5v12',
  replay: 'M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5',
  info: 'M12 16v-4m0-4h.01M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Z',
  search: 'M21 21l-4.3-4.3M19 11a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z',
  back: 'M19 12H5m7 7-7-7 7-7',
  target: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Zm-4 0a6 6 0 1 1-12 0 6 6 0 0 1 12 0Zm-4 0a2 2 0 1 1-4 0 2 2 0 0 1 4 0Z',
};

export default function Icon({ name, size = 16 }: { name: keyof typeof PATHS; size?: number }) {
  return <svg aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" className="icon"><path d={PATHS[name]} /></svg>;
}

// Brand mark: a soft blob tile holding a small call graph whose root node is ringed, i.e. "the cause, found".
export function Logo({ size = 34 }: { size?: number }) {
  return <svg aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 40 40" className="logo">
    <path d="M20 2.5c8.6 0 15.6 4.2 16.9 11.8 1.4 8.1-2.4 17.5-10.6 21.3C18.4 39.3 8 37 4.2 29.4.4 21.8 2.6 11.3 9 6.2 12.1 3.7 15.9 2.5 20 2.5Z" fill="#949ab1" />
    <path d="M12 13.5 20 21m0 0 8.5-7.5M20 21v8" stroke="#fffdf6" strokeWidth={2} strokeLinecap="round" />
    <circle cx="12" cy="13.5" r="3" fill="#fffdf6" />
    <circle cx="28.5" cy="13.5" r="3" fill="#fffdf6" />
    <circle cx="20" cy="29" r="5.2" fill="#e2d4e0" stroke="#4c5372" strokeWidth={2} />
    <circle cx="20" cy="29" r="1.9" fill="#4c5372" />
    <circle cx="20" cy="21" r="2.4" fill="#fffdf6" />
  </svg>;
}
