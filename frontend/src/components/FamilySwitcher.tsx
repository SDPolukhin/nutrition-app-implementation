import { useTranslation } from 'react-i18next';
import { useQueryClient } from '@tanstack/react-query';
import { Select } from '@mantine/core';

import { useAuthStore } from '../auth/store';

// Switching the active family changes the X-Family-Id header on every
// subsequent API call. We invalidate all queries so the UI refetches with
// the new family context.
export function FamilySwitcher() {
  const { t } = useTranslation('common');
  const queryClient = useQueryClient();
  const families = useAuthStore((s) => s.user?.families ?? []);
  const activeFamilyId = useAuthStore((s) => s.activeFamilyId);
  const setActiveFamilyId = useAuthStore((s) => s.setActiveFamilyId);

  if (families.length === 0) return null;

  return (
    <Select
      aria-label={t('family.switcher_label')}
      data={families.map((f) => ({
        value: f.family_id,
        label: f.is_personal ? `${f.name} (${t('family.personal')})` : f.name,
      }))}
      value={activeFamilyId}
      onChange={(value) => {
        if (value && value !== activeFamilyId) {
          setActiveFamilyId(value);
          void queryClient.invalidateQueries();
        }
      }}
      allowDeselect={false}
      checkIconPosition="right"
      w={240}
      size="sm"
    />
  );
}
