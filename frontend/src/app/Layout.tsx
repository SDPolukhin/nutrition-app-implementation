import { NavLink as RouterNavLink, Outlet } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  AppShell,
  Burger,
  Group,
  NavLink,
  ScrollArea,
  Title,
} from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';

import { useAuthStore } from '../auth/store';
import { FamilySwitcher } from '../components/FamilySwitcher';
import { LanguageSwitcher } from '../components/LanguageSwitcher';
import { UserMenu } from '../components/UserMenu';

interface NavEntry {
  to: string;
  labelKey: string;
  adminOnly?: boolean;
}

const NAV: NavEntry[] = [
  { to: '/', labelKey: 'nav.meals' },
  { to: '/foods', labelKey: 'nav.foods' },
  { to: '/inventory', labelKey: 'nav.inventory' },
  { to: '/goals', labelKey: 'nav.goals' },
  { to: '/recipes', labelKey: 'nav.recipes' },
  { to: '/categories', labelKey: 'nav.categories' },
  { to: '/recommendations', labelKey: 'nav.recommendations' },
  { to: '/analytics', labelKey: 'nav.analytics' },
  { to: '/admin', labelKey: 'nav.admin', adminOnly: true },
];

export function MainLayout() {
  const { t } = useTranslation('common');
  const [opened, { toggle }] = useDisclosure();
  const isInstanceAdmin = useAuthStore((s) => s.user?.is_instance_admin ?? false);

  const visibleNav = NAV.filter((n) => !n.adminOnly || isInstanceAdmin);

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{
        width: 240,
        breakpoint: 'sm',
        collapsed: { mobile: !opened },
      }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="sm">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <Title order={4}>{t('app.name')}</Title>
          </Group>
          <Group gap="md">
            <FamilySwitcher />
            <LanguageSwitcher />
            <UserMenu />
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="sm">
        <ScrollArea>
          {visibleNav.map((entry) => (
            <NavLink
              key={entry.to}
              component={RouterNavLink}
              to={entry.to}
              end={entry.to === '/'}
              label={t(entry.labelKey)}
            />
          ))}
        </ScrollArea>
      </AppShell.Navbar>
      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
