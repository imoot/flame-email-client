'use client';

import { Message } from '../../types';

interface MessageViewProps {
  message: Message;
}

function AddressList({ label, addresses }: { label: string; addresses: { name: string; email: string }[] }) {
  if (!addresses || addresses.length === 0) return null;
  return (
    <div className="flex gap-2 text-sm">
      <span className="font-medium text-gray-500 w-8 shrink-0">{label}</span>
      <span className="text-gray-800">
        {addresses.map((a) => (a.name ? `${a.name} <${a.email}>` : a.email)).join(', ')}
      </span>
    </div>
  );
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function MessageView({ message }: MessageViewProps) {
  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-3 border-b border-gray-200 bg-white sticky top-0">
        <h1 className="text-xl font-semibold text-gray-900">{message.subject || '(no subject)'}</h1>
      </div>
      <div className="flex-1 overflow-y-auto">
        <div className="px-4 py-3 border-b border-gray-100 space-y-1">
          <AddressList label="From" addresses={message.from} />
          <AddressList label="To" addresses={message.to} />
          <AddressList label="CC" addresses={message.cc} />
          <AddressList label="BCC" addresses={message.bcc} />
          {message.date && (
            <p className="text-sm text-gray-400">{new Date(message.date).toLocaleString()}</p>
          )}
        </div>
        <div
          className="px-4 py-4 prose prose-sm max-w-none text-gray-800"
          dangerouslySetInnerHTML={{ __html: message.body || '' }}
        />
        {message.attachments?.length > 0 && (
          <div className="px-4 py-3 border-t border-gray-100">
            <p className="text-sm font-medium text-gray-500 mb-2">Attachments</p>
            <div className="flex flex-wrap gap-2">
              {message.attachments.map((att) => (
                <div
                  key={att.id}
                  data-attachment-id={att.id}
                  className="flex items-center gap-1 px-3 py-1.5 bg-gray-100 rounded-full text-sm text-gray-700"
                >
                  <span>{att.filename}</span>
                  <span className="text-gray-400 text-xs">{formatBytes(att.size)}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default MessageView;
