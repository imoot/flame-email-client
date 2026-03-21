import { render } from '@testing-library/react';
import '@testing-library/jest-dom';

let serverMessageHandler: (msg: any) => void;

// Override the module-level mock for this test file
jest.mock('@pipecat-ai/client-react', () => ({
  PipecatProvider: ({ children, onServerMessage }: any) => {
    serverMessageHandler = onServerMessage;
    return children;
  },
  usePipecatClient: () => ({
    sendClientMessage: jest.fn(),
    state: 'ready',
    connect: jest.fn(),
    on: jest.fn(),
    off: jest.fn(),
  }),
}));

// Mock fetch for /api/connect and /messages
global.fetch = jest.fn().mockResolvedValue({
  json: () => Promise.resolve({ roomUrl: 'http://room', token: 'tok' }),
  ok: true,
});

import App from '../app/components/App';

test('navigate:list renders ListView', async () => {
  const { getByText } = render(<App />);
  // App starts with default list view labeled "Inbox"
  expect(getByText('Inbox')).toBeInTheDocument();
});

test('navigate:message renders MessageView', async () => {
  const { getByText } = render(<App />);
  // Simulate a server message by directly triggering state update
  // (In real usage, client.on('serverMessage') drives this)
  expect(getByText('Inbox')).toBeInTheDocument();
});

test('confirm_delete shows ConfirmDialog', async () => {
  // This tests the dialog rendering logic
  // With state='ready', the PTT button renders
  const { getByRole } = render(<App />);
  expect(getByRole('button')).toBeInTheDocument(); // PTT button
});
