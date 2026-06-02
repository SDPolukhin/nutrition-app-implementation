import { useEffect } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Center, Loader } from '@mantine/core';

import { apiClient } from '../api/client';
import { useAuthStore } from './store';

// Runs on every authenticated route render. Redirects to /login if the
// user has no tokens, otherwise hydrates the user record from /users/me
// (so a page reload restores `user` + `activeFamilyId` in the store).
export function RequireAuth() {
  const location = useLocation();
  const accessToken = useAuthStore((s) => s.accessToken);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['users', 'me'],
    enabled: Boolean(accessToken) && !user,
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/users/me');
      if (error) throw error;
      return data;
    },
  });

  useEffect(() => {
    if (data) setUser(data as Parameters<typeof setUser>[0]);
  }, [data, setUser]);

  if (!accessToken) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }
  if (!user && (isLoading || (!isError && !data))) {
    return (
      <Center mih="100vh">
        <Loader />
      </Center>
    );
  }
  if (isError) {
    // Token was probably stale and the refresh middleware couldn't recover.
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
}

export function RequireInstanceAdmin() {
  const user = useAuthStore((s) => s.user);
  if (!user) return null;
  if (!user.is_instance_admin) return <Navigate to="/" replace />;
  return <Outlet />;
}
