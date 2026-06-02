import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Avatar, Menu, UnstyledButton } from '@mantine/core';

import { apiClient } from '../api/client';
import { useAuthStore } from '../auth/store';

export function UserMenu() {
  const { t } = useTranslation('common');
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const refreshToken = useAuthStore((s) => s.refreshToken);
  const clear = useAuthStore((s) => s.clear);

  if (!user) return null;

  const initials = user.name
    .split(/\s+/)
    .map((p) => p[0]?.toUpperCase() ?? '')
    .slice(0, 2)
    .join('');

  const onLogout = async () => {
    if (refreshToken) {
      // Best-effort — server-side revocation is nice but the client clearing
      // local state is what actually logs the user out.
      await apiClient
        .POST('/auth/logout', { body: { refresh_token: refreshToken } })
        .catch(() => undefined);
    }
    clear();
    navigate('/login', { replace: true });
  };

  return (
    <Menu shadow="md" width={200} position="bottom-end">
      <Menu.Target>
        <UnstyledButton aria-label={user.name}>
          <Avatar color="teal" radius="xl" size="md">
            {initials || '?'}
          </Avatar>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>{user.email}</Menu.Label>
        <Menu.Item onClick={() => navigate('/profile')}>
          {t('user.profile')}
        </Menu.Item>
        <Menu.Item onClick={() => navigate('/families')}>
          {t('user.families')}
        </Menu.Item>
        <Menu.Divider />
        <Menu.Item color="red" onClick={() => void onLogout()}>
          {t('user.logout')}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}
