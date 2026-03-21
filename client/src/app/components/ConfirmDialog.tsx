'use client';

import { usePipecatClient } from '@pipecat-ai/client-react';
import { SendPayload, DeletePayload } from '../../types';

interface ConfirmDialogProps {
  type: 'send' | 'delete';
  payload: SendPayload | DeletePayload;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({ type, payload, onConfirm, onCancel }: ConfirmDialogProps) {
  const client = usePipecatClient();

  const handleConfirm = () => {
    client?.sendClientMessage('confirm_result', {
      confirmed: true,
      confirm_id: (payload as any).confirm_id,
    });
    onConfirm();
  };

  const handleCancel = () => {
    client?.sendClientMessage('confirm_result', {
      confirmed: false,
      confirm_id: (payload as any).confirm_id,
    });
    onCancel();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="bg-white rounded-xl shadow-xl p-6 max-w-sm w-full mx-4">
        {type === 'delete' ? (
          <>
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Delete Message</h2>
            <p className="text-sm text-gray-600 mb-6">
              Delete message: &ldquo;{(payload as DeletePayload).subject}&rdquo;?
            </p>
          </>
        ) : (
          <>
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Send Message</h2>
            <p className="text-sm text-gray-600 mb-6">
              Send to: {(payload as SendPayload).to}
            </p>
          </>
        )}
        <div className="flex gap-3 justify-end">
          <button
            onClick={handleCancel}
            className="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-lg hover:bg-gray-200 transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleConfirm}
            className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 transition-colors"
          >
            Confirm
          </button>
        </div>
      </div>
    </div>
  );
}

export default ConfirmDialog;
