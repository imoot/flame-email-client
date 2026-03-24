'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { usePipecatClient } from '@pipecat-ai/client-react';
import {
  Button,
  ConnectButton,
  TranscriptOverlay,
} from '@pipecat-ai/voice-ui-kit';
import { Message, Draft, DialogState } from '../../types';
import { ListView } from './ListView';
import { MessageView } from './MessageView';
import { CompositionView } from './CompositionView';
import { ConfirmDialog } from './ConfirmDialog';

type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated';

type CurrentView = 'list' | 'message' | 'composition';

interface ViewData {
  list?: { query_label: string; messages: Message[]; page: number; has_more: boolean };
  message?: Message;
  composition?: Draft;
}

interface AppProps {
  onConnect?: () => void;
  onDisconnect?: () => void;
}

const PushToTalkButton = () => {
  const client = usePipecatClient();
  const [talking, setTalking] = useState(false);
  const buttonPressedRef = useRef(false);
  const turnStoppedRef = useRef(false);
  const isReady = client?.state === 'ready';
  const isConnecting = !!client && client.state !== 'ready' && client.state !== 'error' && client.state !== 'disconnected';

  const maybeDeactivate = useCallback(() => {
    if (!buttonPressedRef.current && turnStoppedRef.current) {
      setTalking(false);
      turnStoppedRef.current = false;
    }
  }, []);

  const startTalk = useCallback(() => {
    if (!isReady) return;
    buttonPressedRef.current = true;
    turnStoppedRef.current = false;
    setTalking(true);
    client?.sendClientMessage('push_to_talk', { state: 'start' });
  }, [client, isReady]);

  const stopTalk = useCallback(() => {
    if (!isReady) return;
    buttonPressedRef.current = false;
    client?.sendClientMessage('push_to_talk', { state: 'stop' });
    maybeDeactivate();
  }, [client, isReady, maybeDeactivate]);

  useEffect(() => {
    if (!client) return;
    const handleMsg = (msg: any) => {
      if (msg.type === 'user_turn_stopped') {
        turnStoppedRef.current = true;
        maybeDeactivate();
      }
    };
    client.on('serverMessage', handleMsg);
    return () => { client.off('serverMessage', handleMsg); };
  }, [client, maybeDeactivate]);

  const label = talking ? 'Listening...' : isConnecting ? 'Connecting…' : 'Press to Talk';

  return (
    <Button
      variant={talking ? 'destructive' : isReady ? 'primary' : 'secondary'}
      size="lg"
      disabled={!isReady}
      onMouseDown={startTalk}
      onMouseUp={stopTalk}
      onTouchStart={startTalk}
      onTouchEnd={stopTalk}
      className="rounded-full px-8 select-none"
    >
      {label}
    </Button>
  );
};

export default function App({ onConnect, onDisconnect }: AppProps) {
  const client = usePipecatClient();
  const [currentView, setCurrentView] = useState<CurrentView>('list');
  const [viewData, setViewData] = useState<ViewData>({
    list: { query_label: 'Inbox', messages: [], page: 1, has_more: false },
  });
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatus>('loading');
  const autoConnectAttemptedRef = useRef(false);

  const isReady = client?.state === 'ready';
  const isDisconnected = !client || client.state === 'disconnected' || client.state === 'error';

  // Register server message handler
  useEffect(() => {
    if (!client) return;

    const handleServerMessage = (msg: any) => {
      const { type, data } = msg;
      if (type === 'navigate') {
        const view = data.view as CurrentView;
        setCurrentView(view);
        if (view === 'list') {
          setViewData((prev) => ({
            ...prev,
            list: {
              query_label: data.query_label,
              messages: data.messages,
              page: data.page,
              has_more: data.has_more,
            },
          }));
        } else if (view === 'message') {
          setViewData((prev) => ({ ...prev, message: data.message }));
        } else if (view === 'composition') {
          setViewData((prev) => ({ ...prev, composition: data.draft }));
        }
      } else if (type === 'update_draft') {
        setViewData((prev) => ({
          ...prev,
          composition: {
            ...(prev.composition || { to: '', cc: '', bcc: '', subject: '', body: '' }),
            [data.field]: data.value,
          },
        }));
      } else if (type === 'confirm_send') {
        setDialog({ type: 'send', payload: data });
      } else if (type === 'confirm_delete') {
        setDialog({ type: 'delete', payload: data });
      }
    };

    client.on('serverMessage', handleServerMessage);
    return () => {
      client.off('serverMessage', handleServerMessage);
    };
  }, [client]);

  // Check auth status on mount; auto-connect if already authenticated
  useEffect(() => {
    fetch('/api/auth/status')
      .then((r) => r.json())
      .then((data) => {
        setAuthStatus(data.authenticated ? 'authenticated' : 'unauthenticated');
      })
      .catch(() => setAuthStatus('unauthenticated'));
  }, []);

  // Auto-connect when authenticated and client is ready to connect
  useEffect(() => {
    if (authStatus === 'authenticated' && isDisconnected && !autoConnectAttemptedRef.current && client) {
      autoConnectAttemptedRef.current = true;
      client.connect().catch((err: unknown) => console.error('Auto-connect failed:', err));
    }
  }, [authStatus, isDisconnected, client]);

  // Listen for postMessage from OAuth popup
  useEffect(() => {
    const handleMessage = (event: MessageEvent) => {
      if (event.data?.type === 'nylas_auth_complete') {
        setAuthStatus('authenticated');
        autoConnectAttemptedRef.current = false;
      }
    };
    window.addEventListener('message', handleMessage);
    return () => window.removeEventListener('message', handleMessage);
  }, []);

  const listData = viewData.list || { query_label: 'Inbox', messages: [], page: 1, has_more: false };

  return (
    <div className="flex flex-col h-screen bg-white">
      {/* Scrollable view area with transcript overlay */}
      <div className="relative flex-1 overflow-y-auto">
        {currentView === 'list' && (
          <ListView
            query={listData.query_label}
            messages={listData.messages}
            page={listData.page}
            has_more={listData.has_more}
          />
        )}
        {currentView === 'message' && viewData.message && (
          <MessageView message={viewData.message} />
        )}
        {currentView === 'composition' && viewData.composition && (
          <CompositionView draft={viewData.composition} />
        )}
        <div className="absolute bottom-0 left-0 right-0 px-4 pb-2 pointer-events-none">
          <TranscriptOverlay participant="remote" size="md" />
        </div>
      </div>

      {/* Footer */}
      <div className="border-t border-gray-200 bg-white px-4 py-3 flex flex-col items-center gap-2">
        {authStatus === 'unauthenticated' ? (
          <Button
            variant="primary"
            size="lg"
            onClick={() => {
              window.open('/api/auth/authorize', 'nylas-auth', 'width=600,height=700,popup=yes');
            }}
          >
            Connect Email Account
          </Button>
        ) : (
          <ConnectButton onConnect={onConnect} onDisconnect={onDisconnect} />
        )}
        <PushToTalkButton />
      </div>

      {/* Confirm dialog overlay */}
      {dialog && (
        <ConfirmDialog
          type={dialog.type}
          payload={dialog.payload}
          onConfirm={() => setDialog(null)}
          onCancel={() => setDialog(null)}
        />
      )}
    </div>
  );
}
