import i18n from './i18n';

// The backend's documented error envelope (service-spec.md §5.4):
//   { "error": { "code": "...", "message": "...", "details": {...} } }
// We translate off the stable `code`, never the human `message`.
export interface BackendErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
}

function isBackendError(value: unknown): value is BackendErrorEnvelope {
  if (typeof value !== 'object' || value === null) return false;
  const v = value as { error?: unknown };
  if (typeof v.error !== 'object' || v.error === null) return false;
  return typeof (v.error as { code?: unknown }).code === 'string';
}

export interface NormalizedError {
  code: string | null;
  message: string;
  status: number | null;
}

// Translate any thrown/returned error from the API client into a
// user-facing message. Falls back through:
//   1. Backend error code (translated via errors.codes.<CODE>)
//   2. HTTP status family (401 → unauthorized, 403 → forbidden, …)
//   3. Backend's human message (untranslated, but at least informative)
//   4. Generic "something went wrong"
export function normalizeError(error: unknown, status?: number): NormalizedError {
  const t = i18n.getFixedT(null, 'errors');

  if (isBackendError(error)) {
    const code = error.error.code;
    const codeKey = `codes.${code}`;
    const translated = t(codeKey);
    if (translated !== codeKey) {
      return { code, message: translated, status: status ?? null };
    }
    return { code, message: error.error.message || t('generic'), status: status ?? null };
  }

  if (status === 401) return { code: null, message: t('unauthorized'), status };
  if (status === 403) return { code: null, message: t('forbidden'), status };
  if (status === 404) return { code: null, message: t('not_found'), status };
  if (status === 409) return { code: null, message: t('conflict'), status };

  if (error instanceof Error && error.message) {
    return { code: null, message: error.message, status: status ?? null };
  }

  return { code: null, message: t('generic'), status: status ?? null };
}
