import { useTranslation } from 'react-i18next';
import {
  ActionIcon,
  Group,
  NumberInput,
  Paper,
  SegmentedControl,
  Select,
  Stack,
} from '@mantine/core';

import type { CurrentInventoryRow } from '../../inventory/api';
import type { MealUnit } from '../api';
import {
  InventorySource,
  emptyInventoryDraft,
  type InventoryDraft,
} from './sources/InventorySource';
import {
  RecipeSource,
  emptyRecipeDraft,
  type RecipeDraft,
} from './sources/RecipeSource';
import {
  PurchaseSource,
  emptyPurchaseDraft,
  type PurchaseDraft,
} from './sources/PurchaseSource';

export type MealItemSource = 'inventory' | 'recipe' | 'purchase';

export interface MealItemDraft {
  source: MealItemSource;
  inventory: InventoryDraft;
  recipe: RecipeDraft;
  purchase: PurchaseDraft;
  quantity_consumed: number;
  unit: MealUnit;
}

export function emptyMealItemDraft(): MealItemDraft {
  return {
    source: 'inventory',
    inventory: emptyInventoryDraft(),
    recipe: emptyRecipeDraft(),
    purchase: emptyPurchaseDraft(),
    quantity_consumed: 0,
    unit: 'grams',
  };
}

const UNITS: MealUnit[] = ['grams', 'cup', 'tablespoon', 'teaspoon', 'serving'];

interface MealItemRowProps {
  index: number;
  value: MealItemDraft;
  onChange: (next: MealItemDraft) => void;
  onRemove: () => void;
  removable: boolean;
  quantityError?: string | null;
  inventoryError?: string | null;
}

export function MealItemRow({
  index,
  value,
  onChange,
  onRemove,
  removable,
  quantityError,
  inventoryError,
}: MealItemRowProps) {
  const { t } = useTranslation('nutrition');
  const { t: tInv } = useTranslation('inventory');

  const setSource = (next: MealItemSource) => onChange({ ...value, source: next });

  const setQuantity = (q: number) => onChange({ ...value, quantity_consumed: q });
  const setUnit = (u: MealUnit) => onChange({ ...value, unit: u });

  // Convenience: when an inventory item is picked, copy the row's unit
  // into the meal item's unit so the consumed-quantity field defaults
  // to the same unit the inventory tracks.
  const onInventoryPicked = (row: CurrentInventoryRow | null) => {
    if (row) {
      // "Use all" affordance: fill consumed_quantity from remaining.
      onChange({
        ...value,
        unit: row.unit,
        quantity_consumed: row.remaining_quantity,
      });
    }
  };

  return (
    <Paper withBorder p="md" radius="md">
      <Stack gap="sm">
        <Group justify="space-between" align="center">
          <SegmentedControl
            value={value.source}
            onChange={(v) => setSource(v as MealItemSource)}
            data={[
              { value: 'inventory', label: t('log.source.inventory') },
              { value: 'recipe', label: t('log.source.recipe') },
              { value: 'purchase', label: t('log.source.purchase') },
            ]}
          />
          <ActionIcon
            color="red"
            variant="subtle"
            onClick={onRemove}
            disabled={!removable}
            aria-label={t('log.remove_item')}
          >
            ×
          </ActionIcon>
        </Group>

        <Stack gap="xs">
          {value.source === 'inventory' && (
            <InventorySource
              value={value.inventory}
              onChange={(d) => onChange({ ...value, inventory: d })}
              onUnitInferred={(u) => onChange({ ...value, unit: u })}
              onPicked={onInventoryPicked}
              error={inventoryError ?? undefined}
              label={index === 0 ? t('log.food_item') : undefined}
            />
          )}
          {value.source === 'recipe' && (
            <RecipeSource
              value={value.recipe}
              onChange={(d) => onChange({ ...value, recipe: d })}
            />
          )}
          {value.source === 'purchase' && (
            <PurchaseSource
              value={value.purchase}
              onChange={(d) => onChange({ ...value, purchase: d })}
            />
          )}
        </Stack>

        <Group align="flex-end" gap="xs">
          <NumberInput
            label={t('log.quantity')}
            min={0}
            decimalScale={2}
            w={140}
            value={value.quantity_consumed}
            onChange={(v) => setQuantity(typeof v === 'number' ? v : 0)}
            error={quantityError ?? undefined}
          />
          <Select
            label={t('log.unit')}
            data={UNITS.map((u) => ({ value: u, label: tInv(`units.${u}`) }))}
            allowDeselect={false}
            checkIconPosition="right"
            w={160}
            value={value.unit}
            onChange={(v) => v && setUnit(v as MealUnit)}
          />
        </Group>
      </Stack>
    </Paper>
  );
}
