'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { usePipecatClient } from '@pipecat-ai/client-react';
import { Message, Draft, DialogState } from '../../types';
import { ListView } from './ListView';
import { MessageView } from './MessageView';
import { CompositionView } from './CompositionView';
import { ConfirmDialog } from './ConfirmDialog';

type CurrentView = 'list' | 'message' | 'composition';

interface ViewData {
  list?: { query_label: string; messages: Message[]; total: number; offset: number };
  message?: Message;
  composition?: Draft;
}

const PushToTalkButton = () => {
  const client = usePipecatClient();
  const [talking, setTalking] = useState(false);
  const isReady = client?.state === 'ready';
  const isConnecting = !!client && client.state !== 'ready' && client.state !== 'error';

  const startTalk = useCallback(() => {
    if (!isReady) return;
    setTalking(true);
    client?.sendClientMessage('push_to_talk', { state: 'start' });
  }, [client, isReady]);

  const stopTalk = useCallback(() => {
    if (!isReady) return;
    setTalking(false);
    client?.sendClientMessage('push_to_talk', { state: 'stop' });
  }, [client, isReady]);

  const label = talking ? 'Release to Send' : isConnecting ? 'Connecting…' : 'Hold to Talk';

  return (
    <button
      disabled={!isReady}
      onMouseDown={startTalk}
      onMouseUp={stopTalk}
      onTouchStart={startTalk}
      onTouchEnd={stopTalk}
      className={`px-8 py-4 rounded-full text-white font-semibold text-sm select-none transition-all
        ${talking ? 'bg-red-500 scale-105' : 'bg-blue-600 hover:bg-blue-700'}
        ${!isReady ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer'}`}
    >
      {label}
    </button>
  );
};

export default function App() {
  const client = usePipecatClient();
  const [currentView, setCurrentView] = useState<CurrentView>('list');
  const [viewData, setViewData] = useState<ViewData>({
    list: { query_label: 'Inbox', messages: [], total: 0, offset: 0 },
  });
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [connected, setConnected] = useState(false);
  const connectCalled = useRef(false);

  // Connect on mount
  useEffect(() => {
    if (connectCalled.current || !client) return;
    if (client.state !== 'disconnected') return;
    connectCalled.current = true;

    async function connect() {
      try {
        const resp = await fetch('/api/connect', { method: 'POST' });
        const data = await resp.json();
        if (data.error) throw new Error(data.error);
        await client!.connect(data);
        setConnected(true);
      } catch (err) {
        console.error('Failed to connect:', err);
        connectCalled.current = false;
      }
    }
    connect();
  }, [client]);

  // Register server message handler
  useEffect(() => {
    if (!client) return;

    const handleServerMessage = (msg: any) => {
      const { type, data } = msg;
      if (type === 'navigate') {
        const view = data.view as CurrentView;
        setCurrentView(view);
        if (view === 'list') {
          setViewData((prev) => ({ ...prev, list: data }));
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

  const handleDialogConfirm = () => setDialog(null);
  const handleDialogCancel = () => setDialog(null);

  const listData = viewData.list || { query_label: 'Inbox', messages: [], total: 0, offset: 0 };
  const page = Math.floor(listData.offset / 10);

  return (
    <div className="flex flex-col h-screen bg-white">
      {/* Scrollable view area */}
      <div className="flex-1 overflow-y-auto">
        {currentView === 'list' && (
          <ListView
            query={listData.query_label}
            messages={listData.messages}
            total={listData.total}
            page={page}
          />
        )}
        {currentView === 'message' && viewData.message && (
          <MessageView message={viewData.message} />
        )}
        {currentView === 'composition' && viewData.composition && (
          <CompositionView draft={viewData.composition} />
        )}
      </div>

      {/* Footer with PTT button */}
      <div className="border-t border-gray-200 bg-white px-4 py-4 flex items-center justify-center">
        <PushToTalkButton />
      </div>

      {/* Confirm dialog overlay */}
      {dialog && (
        <ConfirmDialog
          type={dialog.type}
          payload={dialog.payload}
          onConfirm={handleDialogConfirm}
          onCancel={handleDialogCancel}
        />
      )}
    </div>
  );
}
