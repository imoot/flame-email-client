import { render, screen, fireEvent } from '@testing-library/react';
import '@testing-library/jest-dom';
import { ConfirmDialog } from '../app/components/ConfirmDialog';
import { usePipecatClient } from '@pipecat-ai/client-react';

test('shows subject in delete dialog', () => {
  render(
    <ConfirmDialog
      type="delete"
      payload={{ message_id: 'm1', subject: 'Re: Lunch', confirm_id: 'uid-1' }}
      onConfirm={jest.fn()}
      onCancel={jest.fn()}
    />
  );
  expect(screen.getByText(/Re: Lunch/)).toBeInTheDocument();
});

test('confirm button calls onConfirm and sends RTVI message', () => {
  const mockSend = jest.fn();
  (usePipecatClient as jest.Mock).mockReturnValue({ sendClientMessage: mockSend, state: 'ready' });
  const onConfirm = jest.fn();

  render(
    <ConfirmDialog
      type="delete"
      payload={{ message_id: 'm1', subject: 'Re: Lunch', confirm_id: 'uuid-1' }}
      onConfirm={onConfirm}
      onCancel={jest.fn()}
    />
  );

  fireEvent.click(screen.getByRole('button', { name: /confirm/i }));
  expect(onConfirm).toHaveBeenCalled();
  expect(mockSend).toHaveBeenCalledWith('confirm_result', { confirmed: true, confirm_id: 'uuid-1' });
});

test('cancel button calls onCancel and sends RTVI message with confirmed=false', () => {
  const mockSend = jest.fn();
  (usePipecatClient as jest.Mock).mockReturnValue({ sendClientMessage: mockSend, state: 'ready' });
  const onCancel = jest.fn();

  render(
    <ConfirmDialog
      type="delete"
      payload={{ message_id: 'm1', subject: 'Re: Lunch', confirm_id: 'uuid-2' }}
      onConfirm={jest.fn()}
      onCancel={onCancel}
    />
  );

  fireEvent.click(screen.getByRole('button', { name: /cancel/i }));
  expect(onCancel).toHaveBeenCalled();
  expect(mockSend).toHaveBeenCalledWith('confirm_result', { confirmed: false, confirm_id: 'uuid-2' });
});
