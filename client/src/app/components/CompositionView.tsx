'use client';

import { Draft } from '../../types';

interface CompositionViewProps {
  draft: Draft;
}

function DraftField({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div className="flex gap-2 text-sm">
      <span className="font-medium text-gray-500 w-12 shrink-0">{label}</span>
      <span className="text-gray-800">{value}</span>
    </div>
  );
}

export function CompositionView({ draft }: CompositionViewProps) {
  return (
    <div className="flex flex-col h-full">
      <div className="px-4 py-3 border-b border-gray-200 bg-white sticky top-0">
        <h1 className="text-xl font-semibold text-gray-900">New Message</h1>
      </div>
      <div className="flex-1 overflow-y-auto">
        <div className="px-4 py-3 border-b border-gray-100 space-y-2">
          <DraftField label="To" value={draft.to} />
          <DraftField label="CC" value={draft.cc} />
          <DraftField label="BCC" value={draft.bcc} />
          <DraftField label="Subject" value={draft.subject} />
        </div>
        <div className="px-4 py-4">
          <p className="text-sm text-gray-800 whitespace-pre-wrap">{draft.body}</p>
        </div>
      </div>
    </div>
  );
}

export default CompositionView;
