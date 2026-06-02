import { useTranslation } from 'react-i18next';
import { useQueries } from '@tanstack/react-query';
import { Select, type SelectProps } from '@mantine/core';

import { apiClient } from '../../../api/client';
import { round2 } from '../../../lib/format';
import { foodQueryKeys } from '../../food/api';
import { useInventory, type CurrentInventoryRow } from '../api';

interface InventoryItemSelectProps
  extends Omit<SelectProps, 'data' | 'value' | 'onChange'> {
  value: string | null;
  onChange: (foodItemId: string | null, row: CurrentInventoryRow | null) => void;
}

// Picker that lets the user choose an active inventory item by its food
// name + remaining quantity. Resolves food names by issuing one /foods/:id
// query per unique food_type_id (deduped by React Query).
export function InventoryItemSelect({
  value,
  onChange,
  ...selectProps
}: InventoryItemSelectProps) {
  const { t } = useTranslation('inventory');
  const inventory = useInventory();
  const rows = inventory.data ?? [];

  const uniqueTypeIds = Array.from(new Set(rows.map((r) => r.food_type_id)));
  const foodQueries = useQueries({
    queries: uniqueTypeIds.map((id) => ({
      queryKey: foodQueryKeys.detail(id),
      queryFn: async () => {
        const { data, error } = await apiClient.GET('/foods/{food_id}', {
          params: { path: { food_id: id } },
        });
        if (error || !data) throw error ?? new Error('food fetch failed');
        return data;
      },
    })),
  });

  const nameById: Record<string, string> = {};
  uniqueTypeIds.forEach((id, idx) => {
    const data = foodQueries[idx]?.data;
    if (data) nameById[id] = data.name;
  });

  const data = rows.map((row) => {
    const name = nameById[row.food_type_id] ?? row.food_type_id.slice(0, 8);
    const unitLabel = t(`units.${row.unit}`);
    return {
      value: row.food_item_id,
      label: `${name} — ${round2(row.remaining_quantity)} ${unitLabel}`,
    };
  });

  return (
    <Select
      data={data}
      value={value}
      onChange={(next) => {
        const row = rows.find((r) => r.food_item_id === next) ?? null;
        onChange(next, row);
      }}
      searchable
      checkIconPosition="right"
      nothingFoundMessage={t('list.empty')}
      {...selectProps}
    />
  );
}

