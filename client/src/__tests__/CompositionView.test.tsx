import { render, screen } from '@testing-library/react';
import '@testing-library/jest-dom';
import { CompositionView } from '../app/components/CompositionView';

const draft: any = {
  to: 'sarah@example.com',
  cc: '',
  bcc: '',
  subject: 'Meeting tomorrow',
  body: 'Let us meet at 10am.',
};

test('renders To field', () => {
  render(<CompositionView draft={draft} />);
  expect(screen.getByText('sarah@example.com')).toBeInTheDocument();
});

test('renders Subject field', () => {
  render(<CompositionView draft={draft} />);
  expect(screen.getByText('Meeting tomorrow')).toBeInTheDocument();
});

test('renders body text', () => {
  render(<CompositionView draft={draft} />);
  expect(screen.getByText('Let us meet at 10am.')).toBeInTheDocument();
});
