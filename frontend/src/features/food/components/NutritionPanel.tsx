import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Group, SegmentedControl, Stack, Table, Text } from '@mantine/core';

import { round1 } from '../../../lib/format';
import { useNutrition, useServings, type ServingLabel } from '../api';

const ALL_LABELS: ServingLabel[] = ['cup', 'tablespoon', 'teaspoon', 'serving'];

function isScaled(
  v: { protein: number; carbs: number; fat: number; calories: number; grams?: number },
): v is { grams: number; protein: number; carbs: number; fat: number; calories: number } {
  return typeof v.grams === 'number';
}

export function NutritionPanel({ foodId }: { foodId: string }) {
  const { t } = useTranslation('food');
  const servings = useServings(foodId);
  const [selected, setSelected] = useState<ServingLabel | 'per_100g'>('per_100g');
  const nutrition = useNutrition(
    foodId,
    selected === 'per_100g' ? undefined : selected,
  );

  // Show only the labels that actually have servings defined for this food.
  const availableLabels: ServingLabel[] = (servings.data ?? [])
    .map((s) => s.label)
    .filter((l, i, arr) => arr.indexOf(l) === i);

  const segments = [
    { value: 'per_100g', label: t('nutrition.per_100g') },
    ...ALL_LABELS.filter((l) => availableLabels.includes(l)).map((l) => ({
      value: l,
      label: t(`servings.labels.${l}`),
    })),
  ];

  const macros = nutrition.data;
  const grams = macros && isScaled(macros) ? macros.grams : 100;

  return (
    <Stack gap="sm">
      <SegmentedControl
        data={segments}
        value={selected}
        onChange={(v) => setSelected(v as ServingLabel | 'per_100g')}
      />
      {macros ? (
        <Table withTableBorder withRowBorders>
          <Table.Tbody>
            <Table.Tr>
              <Table.Th>{t('nutrition.protein')}</Table.Th>
              <Table.Td>
                {round1(macros.protein)} {t('nutrition.grams_unit')}
              </Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Th>{t('nutrition.carbs')}</Table.Th>
              <Table.Td>
                {round1(macros.carbs)} {t('nutrition.grams_unit')}
              </Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Th>{t('nutrition.fat')}</Table.Th>
              <Table.Td>
                {round1(macros.fat)} {t('nutrition.grams_unit')}
              </Table.Td>
            </Table.Tr>
            <Table.Tr>
              <Table.Th>{t('nutrition.calories')}</Table.Th>
              <Table.Td>
                {round1(macros.calories)} {t('nutrition.kcal_unit')}
              </Table.Td>
            </Table.Tr>
          </Table.Tbody>
        </Table>
      ) : null}
      <Group gap="xs" justify="flex-end">
        <Text size="xs" c="dimmed">
          {round1(grams)} {t('nutrition.grams_unit')}
        </Text>
      </Group>
    </Stack>
  );
}

