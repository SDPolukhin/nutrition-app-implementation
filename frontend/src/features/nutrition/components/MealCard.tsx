import { useTranslation } from 'react-i18next';
import { ActionIcon, Card, Group, Skeleton, Stack, Text } from '@mantine/core';

import { FoodName } from '../../food/components/FoodName';
import { useFoodItem } from '../../inventory/api';
import { round1 } from '../../../lib/format';
import type { MealWithItems } from '../api';

interface MealCardProps {
  meal: MealWithItems;
  onDelete: (mealId: string) => void;
}

export function MealCard({ meal, onDelete }: MealCardProps) {
  const { t } = useTranslation('nutrition');
  const { t: tInv } = useTranslation('inventory');
  return (
    <Card withBorder radius="md" padding="md">
      <Group justify="space-between" mb="xs">
        <Text fw={600}>{t(`meal_types.${meal.meal_type}`)}</Text>
        <Group gap="sm">
          <Text size="sm" c="dimmed">
            {new Date(meal.occurred_at).toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
            })}
          </Text>
          <ActionIcon
            variant="subtle"
            color="red"
            size="sm"
            onClick={() => onDelete(meal.id)}
            aria-label={t('actions.delete', { ns: 'common' })}
          >
            ×
          </ActionIcon>
        </Group>
      </Group>
      <Stack gap={4}>
        {meal.items.map((item) => (
          <Group key={item.id} gap="xs">
            <Text size="sm" style={{ flex: 1 }}>
              <ResolvedFoodName foodItemId={item.food_item_id} />
            </Text>
            <Text size="sm" c="dimmed">
              {round1(item.quantity_consumed)} {tInv(`units.${item.unit}`)}
            </Text>
          </Group>
        ))}
      </Stack>
      {meal.notes && (
        <Text size="xs" c="dimmed" mt="xs" fs="italic">
          {meal.notes}
        </Text>
      )}
    </Card>
  );
}

// food_item_id (inventory entry) → food_type_id → food name. The
// /inventory/items/:id endpoint resolves the first hop; FoodName resolves
// the second. Both queries are React-Query-cached, so the same
// food_item_id across multiple meals issues exactly one fetch each.
function ResolvedFoodName({ foodItemId }: { foodItemId: string }) {
  const item = useFoodItem(foodItemId);
  if (item.isLoading) return <Skeleton height={16} width={120} />;
  if (item.isError || !item.data) return <span>{foodItemId.slice(0, 8)}</span>;
  return <FoodName foodTypeId={item.data.food_type_id} asLink />;
}

