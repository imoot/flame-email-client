import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import { ListView } from '../app/components/ListView';

const messages: any[] = [
  {
    id: 'm1',
    subject: 'Hello',
    from: [{ name: 'Alice', email: 'alice@ex.com' }],
    to: [],
    cc: [],
    bcc: [],
    date: '2024-01-01T00:00:00Z',
    body: '',
    attachments: [{ id: 'a1', filename: 'report.pdf', size: 1024, content_type: 'application/pdf' }],
  },
];

test('renders query label in header', () => {
  render(<ListView query="Inbox" messages={messages} total={1} page={0} />);
  expect(screen.getByText('Inbox')).toBeInTheDocument();
});

test('renders sender and subject', () => {
  render(<ListView query="Inbox" messages={messages} total={1} page={0} />);
  expect(screen.getByText(/Alice/)).toBeInTheDocument();
  expect(screen.getByText('Hello')).toBeInTheDocument();
});

test('renders attachment filenames', () => {
  render(<ListView query="Inbox" messages={messages} total={1} page={0} />);
  expect(screen.getByText(/report\.pdf/)).toBeInTheDocument();
});

test('shows pagination controls', () => {
  render(<ListView query="Inbox" messages={messages} total={15} page={0} />);
  expect(screen.getByRole('button', { name: /next/i })).toBeInTheDocument();
});
