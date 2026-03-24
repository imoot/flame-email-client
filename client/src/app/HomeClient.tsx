'use client';

import { PipecatAppBase } from '@pipecat-ai/voice-ui-kit';
import App from './components/App';

export default function HomeClient() {
  return (
    <PipecatAppBase
      transportType="daily"
      startBotParams={{ endpoint: '/api/connect' }}
      initDevicesOnMount={true}
      connectOnMount={false}
    >
      {({ handleConnect, handleDisconnect }) => (
        <App onConnect={handleConnect} onDisconnect={handleDisconnect} />
      )}
    </PipecatAppBase>
  );
}
