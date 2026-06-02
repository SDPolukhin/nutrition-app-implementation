import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Button,
  Group,
  NumberInput,
  Stack,
  TextInput,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';

import { useAssignFoodToCategory } from '../../category/api';
import { CategoryPicker } from '../../category/components/CategoryPicker';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useCreateFood, type FoodType } from '../api';

interface CreateFoodFormProps {
  prefillBarcode?: string | null;
  onCreated?: (food: FoodType) => void;
  submitLabel?: string;
  showCancel?: boolean;
  onCancel?: () => void;
}

// Reusable food-creation form. Hosts the macro fields + category suggestions
// + a hidden "auto-assign suggested category" step on success. Used by the
// standalone CreateFoodPage and by inline "create new" affordances inside
// other modals (inventory add-item, meal logging purchase source).
export function CreateFoodForm({
  prefillBarcode,
  onCreated,
  submitLabel,
  showCancel = false,
  onCancel,
}: CreateFoodFormProps) {
  const { t } = useTranslation('food');
  const create = useCreateFood();
  const assign = useAssignFoodToCategory();
  const [submitting, setSubmitting] = useState(false);
  // ID of the category the user picked from the embedded CategoryPicker
  // (or null if they leave it blank). The picker surfaces suggested
  // categories at the top of the list and the full taxonomy below, so
  // there's no separate "suggestion accepted" state — it's just the
  // ID the picker is currently showing.
  const [categoryId, setCategoryId] = useState<string | null>(null);

  const schema = z.object({
    name: z.string().min(1, t('validation.name_required')),
    protein_per_100g: z
      .number({ required_error: t('validation.macro_required') })
      .min(0, t('validation.macro_range'))
      .max(100, t('validation.macro_range')),
    carbs_per_100g: z
      .number({ required_error: t('validation.macro_required') })
      .min(0, t('validation.macro_range'))
      .max(100, t('validation.macro_range')),
    fat_per_100g: z
      .number({ required_error: t('validation.macro_required') })
      .min(0, t('validation.macro_range'))
      .max(100, t('validation.macro_range')),
    calories_per_100g: z
      .number({ required_error: t('validation.macro_required') })
      .min(0, t('validation.calories_range'))
      .max(2000, t('validation.calories_range')),
    barcode: z.string().optional(),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: {
      name: '',
      protein_per_100g: 0,
      carbs_per_100g: 0,
      fat_per_100g: 0,
      calories_per_100g: 0,
      barcode: prefillBarcode ?? '',
    },
    validate: zodResolver(schema),
  });

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      const body = {
        name: values.name,
        protein_per_100g: values.protein_per_100g,
        carbs_per_100g: values.carbs_per_100g,
        fat_per_100g: values.fat_per_100g,
        calories_per_100g: values.calories_per_100g,
        ...(values.barcode ? { barcode: values.barcode } : {}),
      };
      const created = await create.mutateAsync(body);
      showSuccessToast(t('create.created'));
      if (categoryId) {
        try {
          await assign.mutateAsync({
            food_type_id: created.id,
            category_id: categoryId,
          });
        } catch (assignErr) {
          notifications.show({
            color: 'orange',
            message: normalizeError(assignErr).message,
          });
        }
      }
      onCreated?.(created as FoodType);
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <form onSubmit={onSubmit}>
      <Stack>
        <TextInput
          label={t('create.name')}
          required
          {...form.getInputProps('name')}
        />
        <CategoryPicker
          foodName={form.values.name}
          value={categoryId}
          onChange={setCategoryId}
          label={t('create.category')}
          placeholder={t('create.category_placeholder')}
        />
        <TextInput
          label={t('create.barcode')}
          description={t('create.barcode_hint')}
          {...form.getInputProps('barcode')}
        />
        <Group grow>
          <NumberInput
            label={t('create.protein')}
            min={0}
            max={100}
            required
            {...form.getInputProps('protein_per_100g')}
          />
          <NumberInput
            label={t('create.carbs')}
            min={0}
            max={100}
            required
            {...form.getInputProps('carbs_per_100g')}
          />
        </Group>
        <Group grow>
          <NumberInput
            label={t('create.fat')}
            min={0}
            max={100}
            required
            {...form.getInputProps('fat_per_100g')}
          />
          <NumberInput
            label={t('create.calories')}
            min={0}
            max={2000}
            required
            {...form.getInputProps('calories_per_100g')}
          />
        </Group>
        <Group justify="flex-end">
          {showCancel && (
            <Button variant="subtle" onClick={onCancel} type="button">
              {t('actions.cancel', { ns: 'common' })}
            </Button>
          )}
          <Button type="submit" loading={submitting}>
            {submitLabel ?? t('create.submit')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}
