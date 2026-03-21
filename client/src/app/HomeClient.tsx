'use client';

import { useMemo } from 'react';
import { PipecatClient } from '@pipecat-ai/client-js';
import { DailyTransport } from '@pipecat-ai/daily-transport';
import { PipecatClientProvider } from '@pipecat-ai/client-react';
import App from './components/App';

export default function HomeClient() {
  const client = useMemo(
    () =>
      new PipecatClient({
        transport: new DailyTransport(),
        enableMic: true,
        enableCam: false,
      }),
    []
  );

  return (
    <PipecatClientProvider client={client}>
      <App />
    </PipecatClientProvider>
  );
}
