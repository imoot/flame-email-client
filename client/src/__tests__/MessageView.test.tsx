import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import { MessageView } from '../app/components/MessageView';

const message: any = {
  id: 'm1',
  subject: 'Hello World',
  from: [{ name: 'Alice', email: 'alice@example.com' }],
  to: [{ name: 'Bob', email: 'bob@example.com' }],
  cc: [],
  bcc: [],
  date: '2024-01-01T00:00:00Z',
  body: '<p>Hi there</p>',
  attachments: [{ id: 'a1', filename: 'doc.pdf', size: 2048, content_type: 'application/pdf' }],
};

test('renders subject', () => {
  render(<MessageView message={message} />);
  expect(screen.getByText('Hello World')).toBeInTheDocument();
});

test('renders from address', () => {
  render(<MessageView message={message} />);
  expect(screen.getByText(/alice@example\.com/)).toBeInTheDocument();
});

test('renders attachment chip', () => {
  render(<MessageView message={message} />);
  expect(screen.getByText('doc.pdf')).toBeInTheDocument();
});
