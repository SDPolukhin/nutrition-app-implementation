import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';
import { useAuthStore, type AuthUser } from '../../auth/store';

// Stable query keys so hooks and invalidations agree.
export const userQueryKeys = {
  me: ['users', 'me'] as const,
  family: (id: string) => ['families', id] as const,
  invites: (status?: 'unconsumed' | 'consumed' | 'expired') =>
    ['admin', 'invites', status ?? 'all'] as const,
};

// Refetch /users/me and push the result into the auth store. Used by
// mutations whose response doesn't include the full user record (creating
// a family, adding members) but does affect the user's view of themselves.
async function refreshAuthUser(): Promise<void> {
  const { data, error } = await apiClient.GET('/users/me');
  if (!error && data) {
    useAuthStore.getState().setUser(data as AuthUser);
  }
}

// PATCH /users/me — name, default_family_id, receipt_language.
// The response is the updated UserMe, so we feed it back into the store
// directly without an extra round trip.
export function useUpdateProfile() {
  const setUser = useAuthStore((s) => s.setUser);
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name?: string;
      default_family_id?: string;
      receipt_language?: string;
    }) => {
      const { data, error } = await apiClient.PATCH('/users/me', { body });
      if (error || !data) throw error ?? new Error('update failed');
      return data;
    },
    onSuccess: (data) => {
      setUser(data as AuthUser);
      void queryClient.invalidateQueries({ queryKey: userQueryKeys.me });
    },
  });
}

// Returns the active family's currency_code (ISO 4217) once /families/{id}
// resolves, or null while loading / unauthenticated. `/users/me`'s family
// list doesn't carry currency, so we go through the family detail endpoint
// (react-query dedupes this for any other consumer in the same session).
//
// The cast on `data` works around an openapi-fetch typing quirk where
// `useFamily.data` is inferred as a union of every response body across
// the schema rather than the family-detail-specific shape. The runtime
// shape is FamilyResponse, which always has a string currency_code.
export function useActiveFamilyCurrency(): string | null {
  const activeFamilyId = useAuthStore((s) => s.activeFamilyId);
  const family = useFamily(activeFamilyId ?? undefined);
  const data = family.data as { currency_code?: string } | undefined;
  return data?.currency_code ?? null;
}

export function useFamily(id: string | undefined) {
  return useQuery({
    queryKey: userQueryKeys.family(id ?? ''),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/families/{id}', {
        params: { path: { id: id! } },
      });
      if (error || !data) throw error ?? new Error('family fetch failed');
      return data;
    },
  });
}

export function useCreateFamily() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name: string; currency_code?: string }) => {
      const { data, error } = await apiClient.POST('/families', { body });
      if (error || !data) throw error ?? new Error('create family failed');
      return data;
    },
    onSuccess: async () => {
      await refreshAuthUser();
      void queryClient.invalidateQueries({ queryKey: userQueryKeys.me });
    },
  });
}

export function useUpdateFamily(familyId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name?: string; currency_code?: string }) => {
      const { data, error } = await apiClient.PATCH('/families/{id}', {
        params: { path: { id: familyId } },
        body,
      });
      if (error || !data) throw error ?? new Error('update family failed');
      return data;
    },
    onSuccess: async (data) => {
      queryClient.setQueryData(userQueryKeys.family(familyId), data);
      // The user's families[] in /users/me also caches the family name;
      // refetch so the family switcher reflects renames.
      await refreshAuthUser();
    },
  });
}

export function useAddFamilyMember(familyId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { email: string; role?: 'admin' | 'member' }) => {
      const { data, error } = await apiClient.POST('/families/{id}/members', {
        params: { path: { id: familyId } },
        body,
      });
      if (error || !data) throw error ?? new Error('add member failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: userQueryKeys.family(familyId) }),
  });
}

export function useRemoveFamilyMember(familyId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (userId: string) => {
      const { error } = await apiClient.DELETE(
        '/families/{id}/members/{user_id}',
        { params: { path: { id: familyId, user_id: userId } } },
      );
      if (error) throw error;
    },
    onSuccess: async () => {
      await refreshAuthUser();
      void queryClient.invalidateQueries({
        queryKey: userQueryKeys.family(familyId),
      });
    },
  });
}

export function useChangeMemberRole(familyId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: { userId: string; role: 'admin' | 'member' }) => {
      const { data, error } = await apiClient.PATCH(
        '/families/{id}/members/{user_id}',
        {
          params: { path: { id: familyId, user_id: vars.userId } },
          body: { role: vars.role },
        },
      );
      if (error || !data) throw error ?? new Error('role change failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: userQueryKeys.family(familyId) }),
  });
}

export function useInvites(status: 'unconsumed' | 'consumed' | 'expired' | 'all') {
  return useQuery({
    queryKey: userQueryKeys.invites(status === 'all' ? undefined : status),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/admin/invites', {
        params: status === 'all' ? {} : { query: { status } },
      });
      if (error || !data) throw error ?? new Error('invites fetch failed');
      return data;
    },
  });
}

export function useMintInvite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: { bound_email?: string; expires_at?: string }) => {
      const { data, error } = await apiClient.POST('/admin/invites', { body });
      if (error || !data) throw error ?? new Error('mint invite failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ['admin', 'invites'],
      }),
  });
}

export function useRevokeInvite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await apiClient.DELETE('/admin/invites/{id}', {
        params: { path: { id } },
      });
      if (error) throw error;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['admin', 'invites'] }),
  });
}
