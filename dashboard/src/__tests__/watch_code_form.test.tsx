import { fireEvent, render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import { WatchCodeForm } from '@/components/WatchCodeForm';

test('the code shown on the watch is sent as typed, and the carer is told it worked', async () => {
  const onClaim = vi.fn(async () => ({}));
  render(<WatchCodeForm onClaim={onClaim} />);
  const box = screen.getByLabelText('Code shown on the watch');
  const button = screen.getByRole('button', { name: 'Pair this watch' });
  expect(button).toBeDisabled();
  fireEvent.change(box, { target: { value: 'k7p-4qx' } });
  expect(box).toHaveValue('K7P-4QX');
  expect(button).toBeEnabled();
  fireEvent.click(button);
  expect(await screen.findByRole('status')).toHaveTextContent('The watch pairs itself');
  expect(onClaim).toHaveBeenCalledWith('K7P-4QX');
});

test("the server's reason is shown when the code is wrong", async () => {
  const onClaim = vi.fn(async () => { throw new Error('No watch is showing that code.'); });
  render(<WatchCodeForm onClaim={onClaim} />);
  fireEvent.change(screen.getByLabelText('Code shown on the watch'), { target: { value: 'ABC DEF' } });
  fireEvent.click(screen.getByRole('button', { name: 'Pair this watch' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('No watch is showing that code.');
});

test('a code that is not six characters cannot be sent', () => {
  render(<WatchCodeForm onClaim={vi.fn()} />);
  fireEvent.change(screen.getByLabelText('Code shown on the watch'), { target: { value: 'ABC-DE' } });
  expect(screen.getByRole('button', { name: 'Pair this watch' })).toBeDisabled();
});
