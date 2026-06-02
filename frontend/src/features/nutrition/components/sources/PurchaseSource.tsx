import { useTranslation } from 'react-i18next';
import { Stack, Text } from '@mantine/core';

import {
  PurchaseEntryForm,
  emptyPurchaseDraft,
  isPurchaseDraftReady,
  type PurchaseDraft,
} from '../../../inventory/components/PurchaseEntryForm';

export type { PurchaseDraft } from '../../../inventory/components/PurchaseEntryForm';
export { emptyPurchaseDraft, isPurchaseDraftReady };

interface PurchaseSourceProps {
  value: PurchaseDraft;
  onChange: (next: PurchaseDraft) => void;
}

// Spontaneous-purchase flow inline in the meal-log modal. Reuses the
// PurchaseEntryForm extracted from the inventory AddItemModal, with the
// acquired-date hidden (implied = today). The /inventory/items POST is
// fired on meal-log submit by LogMealModal, not here.
export function PurchaseSource({ value, onChange }: PurchaseSourceProps) {
  const { t } = useTranslation('nutrition');

  return (
    <Stack gap="xs">
      <Text size="xs" c="dimmed">
        {t('log.purchase.help')}
      </Text>
      <PurchaseEntryForm
        value={value}
        onChange={onChange}
        showAcquiredDate={false}
        showQuantityAndUnit={false}
      />
    </Stack>
  );
}
