import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useDebouncedValue } from '@mantine/hooks';
import {
  ActionIcon,
  Alert,
  Button,
  Group,
  NumberInput,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';

import { useInventory, type CurrentInventoryRow } from '../../inventory/api';
import { InventoryItemSelect } from '../../inventory/components/InventoryItemSelect';
import { useValidateTemplate, type RecipeIngredient } from '../api';
import { ValidationPanel } from './ValidationPanel';

export interface DishPreparationDraft {
  ingredients: Array<{ food_item_id: string; quantity_grams: number }>;
  total_weight_grams: number | '';
}

export function emptyDishPreparationDraft(): DishPreparationDraft {
  return {
    ingredients: [{ food_item_id: '', quantity_grams: 0 }],
    total_weight_grams: '',
  };
}

export function isDishPreparationReady(d: DishPreparationDraft): boolean {
  const validIngredients = d.ingredients.filter(
    (r) => r.food_item_id && r.quantity_grams > 0,
  );
  return validIngredients.length > 0 && typeof d.total_weight_grams === 'number' && d.total_weight_grams > 0;
}

export function validIngredientsFromDraft(d: DishPreparationDraft): RecipeIngredient[] {
  return d.ingredients
    .filter((r) => r.food_item_id && r.quantity_grams > 0)
    .map((r) => ({
      food_item_id: r.food_item_id,
      quantity_grams: r.quantity_grams,
    }));
}

interface DishPreparationFormProps {
  templateId: string | null;
  value: DishPreparationDraft;
  onChange: (next: DishPreparationDraft) => void;
  // Layout flag: pages render side-by-side (ingredients + ValidationPanel)
  // via SimpleGrid; modals stack vertically.
  layout?: 'grid' | 'stacked';
  showValidation?: boolean;
}

// Reusable ingredients editor used both by the standalone CookingPage and
// inline by the meal-log Recipe source. Owns the ingredient rows and the
// total-weight override; *does not* fire the prepare mutation — callers
// decide when/whether to call usePrepareDish.
export function DishPreparationForm({
  templateId,
  value,
  onChange,
  layout = 'grid',
  showValidation = true,
}: DishPreparationFormProps) {
  const { t } = useTranslation('recipe');
  const inventory = useInventory();

  const validIngredients = validIngredientsFromDraft(value);
  const [debouncedIngredients] = useDebouncedValue(validIngredients, 400);
  const validation = useValidateTemplate(
    templateId ?? '',
    debouncedIngredients,
    Boolean(templateId) && debouncedIngredients.length > 0,
  );

  // Default total_weight to the running sum of ingredient weights — the
  // user can override (e.g., to account for evaporation during cooking).
  const sumGrams = value.ingredients.reduce(
    (acc, r) => acc + (r.quantity_grams > 0 ? r.quantity_grams : 0),
    0,
  );
  useEffect(() => {
    if (value.total_weight_grams === '' && sumGrams > 0) {
      onChange({ ...value, total_weight_grams: sumGrams });
    }
    // Trigger only when the running sum changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sumGrams]);

  const updateRow = (
    idx: number,
    patch: Partial<{ food_item_id: string; quantity_grams: number }>,
    row?: CurrentInventoryRow | null,
  ) => {
    const next = [...value.ingredients];
    next[idx] = { ...next[idx], ...patch };
    if (row && next[idx].quantity_grams === 0) {
      next[idx].quantity_grams = Math.max(
        1,
        Math.floor(row.remaining_quantity / 2),
      );
    }
    onChange({ ...value, ingredients: next });
  };

  const addRow = () =>
    onChange({
      ...value,
      ingredients: [...value.ingredients, { food_item_id: '', quantity_grams: 0 }],
    });

  const removeRow = (idx: number) => {
    if (value.ingredients.length === 1) return;
    onChange({
      ...value,
      ingredients: value.ingredients.filter((_, i) => i !== idx),
    });
  };

  const inventoryEmpty = inventory.data && inventory.data.length === 0;

  const ingredientsPanel = (
    <Paper withBorder p="md" radius="md">
      <Group justify="space-between" mb="xs">
        <Title order={5}>{t('cook.ingredients_section')}</Title>
        <Button
          size="xs"
          variant="light"
          onClick={addRow}
          disabled={!!inventoryEmpty}
        >
          {t('cook.add_ingredient')}
        </Button>
      </Group>
      <Text size="xs" c="dimmed" mb="sm">
        {t('cook.ingredients_help')}
      </Text>
      {inventoryEmpty && (
        <Alert color="yellow" mb="sm">
          {t('cook.no_inventory')}
        </Alert>
      )}
      <Stack gap="xs">
        {value.ingredients.map((row, idx) => (
          <Group key={idx} align="flex-end" wrap="nowrap" gap="xs">
            <InventoryItemSelect
              label={idx === 0 ? t('cook.ingredient') : undefined}
              style={{ flex: 1 }}
              value={row.food_item_id || null}
              onChange={(foodItemId, invRow) =>
                updateRow(idx, { food_item_id: foodItemId ?? '' }, invRow)
              }
            />
            <NumberInput
              label={idx === 0 ? t('cook.quantity_grams') : undefined}
              min={0}
              decimalScale={1}
              suffix=" g"
              w={120}
              value={row.quantity_grams}
              onChange={(v) =>
                updateRow(idx, { quantity_grams: typeof v === 'number' ? v : 0 })
              }
            />
            <ActionIcon
              color="red"
              variant="subtle"
              onClick={() => removeRow(idx)}
              disabled={value.ingredients.length === 1}
              aria-label={t('cook.remove_ingredient')}
            >
              ×
            </ActionIcon>
          </Group>
        ))}
      </Stack>
      <NumberInput
        mt="md"
        label={t('cook.total_weight')}
        description={t('cook.total_weight_help')}
        min={0}
        decimalScale={1}
        suffix=" g"
        value={value.total_weight_grams}
        onChange={(v) =>
          onChange({
            ...value,
            total_weight_grams: typeof v === 'number' ? v : '',
          })
        }
      />
    </Paper>
  );

  const validationPanel = showValidation && (
    <ValidationPanel
      data={validation.data}
      isFetching={validation.isFetching}
      hasIngredients={validIngredients.length > 0}
    />
  );

  if (layout === 'grid') {
    return (
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">
        {ingredientsPanel}
        {validationPanel}
      </SimpleGrid>
    );
  }
  return (
    <Stack>
      {ingredientsPanel}
      {validationPanel}
    </Stack>
  );
}
