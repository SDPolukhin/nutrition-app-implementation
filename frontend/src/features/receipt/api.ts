import { useMutation } from '@tanstack/react-query';

import { apiClient } from '../../api/client';
import { useAuthStore } from '../../auth/store';

export interface ParsedReceiptItem {
  raw_text: string;
  parsed_name: string;
  quantity: number;
  unit_price: number | null;
  total: number | null;
  confidence: number;
  food_type_id: string | null;
  food_type_name: string | null;
}

export interface ParseReceiptResponse {
  items: ParsedReceiptItem[];
  total: number | null;
  retailer: string | null;
  currency: string;
  auto_matched_count: number;
  unmatched_count: number;
}

export interface MappingEntry {
  parsed_name: string;
  food_type_id: string;
  food_name: string;
}

// Multipart upload bypasses openapi-fetch (which is built around JSON
// bodies) and uses raw fetch against the same /api/* dev proxy. The auth
// store provides bearer + family headers; if the access token expires
// during a slow OCR call the user will see a 401 and need to re-upload —
// acceptable trade-off for a low-frequency, high-cost endpoint.
export function useParseReceipt() {
  return useMutation<
    ParseReceiptResponse,
    Error,
    { file: File; language?: string; currency?: string }
  >({
    mutationFn: async ({ file, language, currency }) => {
      const fd = new FormData();
      fd.append('file', file);
      if (language) fd.append('language', language);
      if (currency) fd.append('currency', currency);

      const { accessToken, activeFamilyId } = useAuthStore.getState();
      const headers: Record<string, string> = {};
      if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
      if (activeFamilyId) headers['X-Family-Id'] = activeFamilyId;

      const res = await fetch('/api/parse-receipt', {
        method: 'POST',
        body: fd,
        headers,
      });
      if (!res.ok) {
        // Try to surface the backend's standardized error envelope.
        const body = await res.json().catch(() => null);
        const err = new Error(
          (body?.error?.message as string | undefined) ?? res.statusText,
        );
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (err as any).body = body;
        throw err;
      }
      return (await res.json()) as ParseReceiptResponse;
    },
  });
}

export function useSaveMappings() {
  return useMutation({
    mutationFn: async (vars: {
      retailer: string | null;
      mappings: MappingEntry[];
    }) => {
      const { data, error } = await apiClient.POST(
        '/parse-receipt/mappings',
        {
          body: {
            retailer: vars.retailer ?? null,
            mappings: vars.mappings,
          },
        },
      );
      if (error || !data) throw error ?? new Error('save mappings failed');
      return data;
    },
  });
}

export function useDeleteMapping() {
  return useMutation({
    mutationFn: async (vars: {
      retailer: string | null;
      parsed_name: string;
    }) => {
      const { error } = await apiClient.DELETE('/parse-receipt/mappings', {
        body: {
          retailer: vars.retailer ?? null,
          parsed_name: vars.parsed_name,
        },
      });
      if (error) throw error;
    },
  });
}
