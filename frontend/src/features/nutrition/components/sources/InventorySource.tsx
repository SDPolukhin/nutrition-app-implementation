import { useTranslation } from 'react-i18next';
import { Anchor, Group, Text } from '@mantine/core';

import {
  InventoryItemSelect,
} from '../../../inventory/components/InventoryItemSelect';
import { useInventory, type CurrentInventoryRow } from '../../../inventory/api';
import { round2 } from '../../../../lib/format';
import type { MealUnit } from '../../api';

export interface InventoryDraft {
  food_item_id: string;
}

export function emptyInventoryDraft(): InventoryDraft {
  return { food_item_id: '' };
}

interface InventorySourceProps {
  value: InventoryDraft;
  onChange: (next: InventoryDraft) => void;
  // Picking an item with a known unit propagates the unit back so the
  // shared "Quantity + Unit" controls in MealItemRow default sensibly.
  onUnitInferred?: (unit: MealUnit) => void;
  // Wired to the row's "use all" quick-fill — receives the picked
  // inventory row so the host can read remaining_quantity.
  onPicked?: (row: CurrentInventoryRow | null) => void;
  error?: string | null;
  label?: string;
}

export function InventorySource({
  value,
  onChange,
  onUnitInferred,
  onPicked,
  error,
  label,
}: InventorySourceProps) {
  const { t } = useTranslation('nutrition');
  const { t: tInv } = useTranslation('inventory');
  const inventory = useInventory();

  const row = value.food_item_id
    ? (inventory.data ?? []).find((r) => r.food_item_id === value.food_item_id)
    : null;

  return (
    <>
      <InventoryItemSelect
        label={label ?? t('log.food_item')}
        required
        style={{ flex: 1 }}
        value={value.food_item_id || null}
        onChange={(id, picked) => {
          onChange({ food_item_id: id ?? '' });
          if (picked) {
            onUnitInferred?.(picked.unit);
            onPicked?.(picked);
          } else {
            onPicked?.(null);
          }
        }}
        error={error ?? undefined}
      />
      {row && (
        <Group gap="xs" justify="flex-end">
          <Text size="xs" c="dimmed">
            {t('log.remaining', {
              quantity: round2(row.remaining_quantity),
              unit: tInv(`units.${row.unit}`),
            })}
          </Text>
          {onPicked && (
            <Anchor size="xs" onClick={() => onPicked(row)}>
              {t('log.use_all')}
            </Anchor>
          )}
        </Group>
      )}
    </>
  );
}
