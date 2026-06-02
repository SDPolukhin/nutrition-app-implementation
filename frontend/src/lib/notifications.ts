import { notifications } from '@mantine/notifications';

import { normalizeError } from './errors';

// Single chokepoint so every feature renders the same error toast for the
// same error envelope. Keeps the `normalizeError(err).message` boilerplate
// out of components.
export function showErrorToast(error: unknown, status?: number): void {
  notifications.show({ color: 'red', message: normalizeError(error, status).message });
}

export function showSuccessToast(message: string): void {
  notifications.show({ color: 'teal', message });
}
