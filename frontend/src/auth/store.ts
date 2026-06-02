import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export interface AuthFamily {
  family_id: string;
  name: string;
  role: 'admin' | 'member';
  is_personal: boolean;
}

export interface AuthUser {
  id: string;
  email: string;
  name: string;
  default_family_id: string;
  receipt_language: string;
  is_instance_admin: boolean;
  families: AuthFamily[];
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: AuthUser | null;
  // Resolved family for outgoing requests. Persisted so a refresh keeps
  // the user in the same family they were viewing.
  activeFamilyId: string | null;

  setTokens: (tokens: { accessToken: string; refreshToken: string }) => void;
  setUser: (user: AuthUser) => void;
  setActiveFamilyId: (familyId: string) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      activeFamilyId: null,

      setTokens: ({ accessToken, refreshToken }) =>
        set({ accessToken, refreshToken }),
      setUser: (user) =>
        set((state) => ({
          user,
          activeFamilyId: state.activeFamilyId ?? user.default_family_id,
        })),
      setActiveFamilyId: (familyId) => set({ activeFamilyId: familyId }),
      clear: () =>
        set({
          accessToken: null,
          refreshToken: null,
          user: null,
          activeFamilyId: null,
        }),
    }),
    {
      name: 'nutrition-app-auth',
      // Persist only the fields that need to survive a reload. The user
      // record is refetched from /users/me on app boot, but we keep tokens
      // and activeFamilyId so that fetch can succeed.
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        activeFamilyId: state.activeFamilyId,
      }),
    },
  ),
);

export function useActiveFamilyId(): string | null {
  return useAuthStore((s) => s.activeFamilyId);
}
