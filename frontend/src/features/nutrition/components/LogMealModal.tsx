import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Group,
  Modal,
  Select,
  Stack,
  Text,
  Textarea,
  TextInput,
} from '@mantine/core';

import { useInventory } from '../../inventory/api';
import { useAddInventoryItems } from '../../inventory/api';
import { usePrepareAnyDish } from '../../recipe/api';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { todayString as today } from '../../../lib/format';
import {
  useLogMeal,
  type MealItemIn,
  type MealType,
  type MealUnit,
} from '../api';
import {
  MealItemRow,
  emptyMealItemDraft,
  type MealItemDraft,
} from './MealItemRow';
import { isPurchaseDraftReady } from './sources/PurchaseSource';
import { isRecipeDraftReady } from './sources/RecipeSource';
import { validIngredientsFromDraft } from '../../recipe/components/DishPreparationForm';

const MEAL_TYPES: MealType[] = ['breakfast', 'lunch', 'dinner', 'snack'];

interface RowError {
  inventory?: string;
  quantity?: string;
  general?: string;
}

export function LogMealModal({
  opened,
  onClose,
  defaultDate,
}: {
  opened: boolean;
  onClose: () => void;
  defaultDate: string;
}) {
  const { t } = useTranslation('nutrition');
  const inventory = useInventory();
  const log = useLogMeal();
  const addInventory = useAddInventoryItems();
  const prepareDish = usePrepareAnyDish();

  const [mealType, setMealType] = useState<MealType>('dinner');
  const [occurredAt, setOccurredAt] = useState(() =>
    defaultOccurredAt(defaultDate),
  );
  const [notes, setNotes] = useState('');
  const [items, setItems] = useState<MealItemDraft[]>(() => [
    emptyMealItemDraft(),
  ]);
  const [submitting, setSubmitting] = useState(false);
  const [orchestrating, setOrchestrating] = useState(false);
  const [errors, setErrors] = useState<RowError[]>([{}]);

  const reset = () => {
    setMealType('dinner');
    setOccurredAt(defaultOccurredAt(today()));
    setNotes('');
    setItems([emptyMealItemDraft()]);
    setErrors([{}]);
  };

  const updateItem = (idx: number, next: MealItemDraft) => {
    setItems((prev) => prev.map((it, i) => (i === idx ? next : it)));
    setErrors((prev) => prev.map((e, i) => (i === idx ? {} : e)));
  };

  const addItem = () => {
    setItems((prev) => [...prev, emptyMealItemDraft()]);
    setErrors((prev) => [...prev, {}]);
  };

  const removeItem = (idx: number) => {
    setItems((prev) => prev.filter((_, i) => i !== idx));
    setErrors((prev) => prev.filter((_, i) => i !== idx));
  };

  const validate = (): RowError[] => {
    return items.map((it) => {
      const err: RowError = {};
      if (it.quantity_consumed <= 0) {
        err.quantity = t('validation.quantity_positive');
      }
      if (it.source === 'inventory' && !it.inventory.food_item_id) {
        err.inventory = t('validation.food_item_required');
      } else if (it.source === 'recipe' && !isRecipeDraftReady(it.recipe)) {
        err.general = t('validation.recipe_incomplete');
      } else if (it.source === 'purchase' && !isPurchaseDraftReady(it.purchase)) {
        err.general = t('validation.purchase_incomplete');
      }
      return err;
    });
  };

  const onSubmit = async () => {
    const nextErrors = validate();
    setErrors(nextErrors);
    if (nextErrors.some((e) => Object.keys(e).length > 0)) return;

    setSubmitting(true);
    setOrchestrating(true);
    const resolved: MealItemIn[] = [];
    try {
      for (const it of items) {
        let foodItemId: string;
        if (it.source === 'inventory') {
          foodItemId = it.inventory.food_item_id;
        } else if (it.source === 'recipe') {
          const result = await prepareDish.mutateAsync({
            template_id: it.recipe.template_id,
            ingredients: validIngredientsFromDraft(it.recipe.preparation),
            total_weight_grams: Number(it.recipe.preparation.total_weight_grams),
          });
          foodItemId = result.food_item_id;
        } else {
          const result = await addInventory.mutateAsync([
            {
              food_type_id: it.purchase.food!.id,
              acquired_date: it.purchase.acquired_date,
              initial_quantity:
                it.purchase.initial_quantity > 0
                  ? it.purchase.initial_quantity
                  : it.quantity_consumed,
              unit: it.purchase.unit,
              ...(it.purchase.cost != null
                ? { cost: it.purchase.cost }
                : {}),
              ...(it.purchase.currency_code
                ? { currency_code: it.purchase.currency_code }
                : {}),
              ...(it.purchase.receipt_line_item
                ? { receipt_line_item: it.purchase.receipt_line_item }
                : {}),
            },
          ]);
          foodItemId = result[0].id;
        }
        resolved.push({
          food_item_id: foodItemId,
          quantity_consumed: it.quantity_consumed,
          unit: it.unit,
        });
      }
      setOrchestrating(false);

      await log.mutateAsync({
        meal_type: mealType,
        occurred_at: new Date(occurredAt).toISOString(),
        notes: notes || null,
        items: resolved,
      });
      showSuccessToast(t('log.logged'));
      reset();
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setOrchestrating(false);
      setSubmitting(false);
    }
  };

  const inventoryEmpty = inventory.data && inventory.data.length === 0;
  // The inventory-empty alert is informational now — recipe + purchase
  // sources work without any pre-existing inventory.
  const anyInventorySource = items.some((it) => it.source === 'inventory');

  return (
    <Modal opened={opened} onClose={onClose} title={t('log.title')} size="xl">
      <Stack>
        <Group grow>
          <Select
            label={t('log.meal_type')}
            data={MEAL_TYPES.map((m) => ({
              value: m,
              label: t(`meal_types.${m}`),
            }))}
            allowDeselect={false}
            checkIconPosition="right"
            value={mealType}
            onChange={(v) => v && setMealType(v as MealType)}
          />
          <TextInput
            label={t('log.occurred_at')}
            type="datetime-local"
            required
            value={occurredAt}
            onChange={(e) => setOccurredAt(e.currentTarget.value)}
          />
        </Group>
        <Textarea
          label={t('log.notes')}
          placeholder={t('log.notes_placeholder')}
          autosize
          minRows={1}
          value={notes}
          onChange={(e) => setNotes(e.currentTarget.value)}
        />

        {inventoryEmpty && anyInventorySource && (
          <Alert color="yellow">{t('log.no_inventory')}</Alert>
        )}

        <Stack gap="sm">
          <Group justify="space-between">
            <strong>{t('log.items')}</strong>
            <Button size="xs" variant="light" onClick={addItem}>
              {t('log.add_item')}
            </Button>
          </Group>
          {items.map((item, idx) => (
            <MealItemRow
              key={idx}
              index={idx}
              value={item}
              onChange={(next) => updateItem(idx, next)}
              onRemove={() => removeItem(idx)}
              removable={items.length > 1}
              quantityError={errors[idx]?.quantity ?? null}
              inventoryError={
                errors[idx]?.inventory ?? errors[idx]?.general ?? null
              }
            />
          ))}
        </Stack>

        {orchestrating && (
          <Text size="sm" c="dimmed">
            {t('log.creating_items')}
          </Text>
        )}

        <Group justify="flex-end">
          <Button variant="subtle" onClick={onClose}>
            {t('actions.cancel', { ns: 'common' })}
          </Button>
          <Button onClick={() => void onSubmit()} loading={submitting}>
            {t('log.submit')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

function defaultOccurredAt(dateString: string): string {
  // dateString is "YYYY-MM-DD". Default the time to "now" if today, else
  // 12:00 to avoid surprises with locale-dependent default times.
  const todaysDate = new Date();
  const todayStr = todaysDate.toISOString().slice(0, 10);
  if (dateString === todayStr) {
    const hh = String(todaysDate.getHours()).padStart(2, '0');
    const mm = String(todaysDate.getMinutes()).padStart(2, '0');
    return `${dateString}T${hh}:${mm}`;
  }
  return `${dateString}T12:00`;
}

// Re-export MealUnit so existing imports from this module continue to work.
export type { MealUnit };
