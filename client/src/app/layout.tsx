import type { Metadata } from 'next';
import './globals.css';
import '@pipecat-ai/voice-ui-kit/styles';

export const metadata: Metadata = {
  title: 'Flame — Voice Email',
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
