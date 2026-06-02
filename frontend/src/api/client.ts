import createClient, { type Middleware } from 'openapi-fetch';

import { useAuthStore } from '../auth/store';
import i18n from '../lib/i18n';
import type { paths } from './generated';
import { queryClient } from './queryClient';

// All API calls hit `/api/...`; the Vite dev proxy strips the `/api`
// prefix before forwarding to the FastAPI backend on port 8000.
const BASE_URL = '/api';

// Endpoints that must NOT carry a stale Authorization header — refreshing,
// or the public registration-mode probe.
const PUBLIC_PATHS = new Set<string>([
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/registration-mode',
]);

const authMiddleware: Middleware = {
  async onRequest({ request, schemaPath }) {
    if (PUBLIC_PATHS.has(schemaPath)) return request;
    const { accessToken, activeFamilyId } = useAuthStore.getState();
    if (accessToken) {
      request.headers.set('Authorization', `Bearer ${accessToken}`);
    }
    if (activeFamilyId) {
      request.headers.set('X-Family-Id', activeFamilyId);
    }
    return request;
  },
};

// Tell the backend which language to localise responses in (e.g. seeded
// food names live in a JSONB ``name_translations`` column keyed by
// locale; without this header the backend defaults to English).
// ``resolvedLanguage`` is i18next's post-detection result and matches
// ``SUPPORTED_LANGUAGES`` exactly, so it can be sent verbatim.
const localeMiddleware: Middleware = {
  async onRequest({ request }) {
    const lng = i18n.resolvedLanguage ?? i18n.language;
    if (lng) {
      request.headers.set('Accept-Language', lng);
    }
    return request;
  },
};

// A second client without the auth middleware, used by the refresh flow so
// retries can't recurse through the same 401 handler.
const rawClient = createClient<paths>({ baseUrl: BASE_URL });

export const apiClient = createClient<paths>({ baseUrl: BASE_URL });
apiClient.use(authMiddleware);
apiClient.use(localeMiddleware);

// Switching language must refetch any query whose payload includes
// localised text (food catalog, errors echoed by the backend, …). The
// cheapest correct option is to invalidate every cached query — a
// language switch is rare and the resulting refetch wave is small.
i18n.on('languageChanged', () => {
  void queryClient.invalidateQueries();
});

// Refresh-and-retry: on a 401 with a refresh token present, call
// /auth/refresh, swap in the new access+refresh pair, and retry the
// original request once. Multiple concurrent 401s share a single in-flight
// refresh promise to avoid a thundering-herd of refresh calls.
let refreshInFlight: Promise<boolean> | null = null;

async function refreshTokens(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  const { refreshToken, setTokens, clear } = useAuthStore.getState();
  if (!refreshToken) {
    clear();
    return false;
  }
  refreshInFlight = (async () => {
    try {
      const { data, error } = await rawClient.POST('/auth/refresh', {
        body: { refresh_token: refreshToken },
      });
      if (error || !data) {
        clear();
        return false;
      }
      setTokens({
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
      });
      return true;
    } catch {
      clear();
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

const retryMiddleware: Middleware = {
  async onResponse({ request, response, schemaPath }) {
    if (response.status !== 401) return response;
    if (PUBLIC_PATHS.has(schemaPath)) return response;
    if (request.headers.get('X-Retry-After-Refresh') === '1') return response;

    const refreshed = await refreshTokens();
    if (!refreshed) return response;

    // Replay the original request once with the fresh access token.
    const { accessToken, activeFamilyId } = useAuthStore.getState();
    const retryHeaders = new Headers(request.headers);
    if (accessToken) retryHeaders.set('Authorization', `Bearer ${accessToken}`);
    if (activeFamilyId) retryHeaders.set('X-Family-Id', activeFamilyId);
    retryHeaders.set('X-Retry-After-Refresh', '1');

    return fetch(new Request(request, { headers: retryHeaders }));
  },
};

apiClient.use(retryMiddleware);
