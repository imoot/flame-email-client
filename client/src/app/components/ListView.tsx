'use client';

import { Message } from '../../types';

interface ListViewProps {
  query: string;
  messages: Message[];
  total: number;
  page: number;
}

export function ListView({ query, messages, total, page }: ListViewProps) {
  const pageSize = 10;
  const totalPages = Math.ceil(total / pageSize);

  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-3 border-b border-gray-200 bg-white sticky top-0">
        <h1 className="text-xl font-semibold text-gray-900">{query}</h1>
        <p className="text-sm text-gray-500">{total} message{total !== 1 ? 's' : ''}</p>
      </div>
      <div className="flex-1 overflow-y-auto divide-y divide-gray-100">
        {messages.length === 0 ? (
          <div className="flex items-center justify-center h-32 text-gray-400">
            No messages
          </div>
        ) : (
          messages.map((msg) => (
            <div key={msg.id} className="px-4 py-3 hover:bg-gray-50 cursor-default">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-gray-900 truncate">
                    {msg.from?.[0]?.name || msg.from?.[0]?.email || 'Unknown'}
                    {msg.from?.[0]?.name && (
                      <span className="ml-1 font-normal text-gray-500">
                        &lt;{msg.from[0].email}&gt;
                      </span>
                    )}
                  </p>
                  <p className="text-sm text-gray-700 truncate">{msg.subject || '(no subject)'}</p>
                  {msg.attachments?.length > 0 && (
                    <p className="text-xs text-gray-400 truncate">
                      {msg.attachments.map((a) => a.filename).join(', ')}
                    </p>
                  )}
                </div>
                <span className="text-xs text-gray-400 whitespace-nowrap">
                  {msg.date ? new Date(msg.date).toLocaleDateString() : ''}
                </span>
              </div>
            </div>
          ))
        )}
      </div>
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 bg-white">
          <button
            className="text-sm text-blue-600 disabled:opacity-40"
            disabled={page === 0}
          >
            Previous
          </button>
          <span className="text-sm text-gray-500">
            Page {page + 1} of {totalPages}
          </span>
          <button
            className="text-sm text-blue-600 disabled:opacity-40"
            disabled={page >= totalPages - 1}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}

export default ListView;
