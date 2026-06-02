import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm } from '@mantine/form';
import {
  ActionIcon,
  Alert,
  Button,
  Checkbox,
  Group,
  NumberInput,
  Paper,
  Select,
  Stack,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';

import {
  flattenForSelect,
  useCategories,
} from '../../category/api';
import { showErrorToast } from '../../../lib/notifications';
import type { RecipeConstraint, RecipeConstraintIn } from '../api';

export interface TemplateFormValues {
  name: string;
  instructions: string;
  // Empty string = "no category" — the form coerces it to null on submit
  // so the backend stores it correctly.
  category_id: string;
  constraints: Array<{
    category_id: string;
    min_pct: number;
    max_pct: number;
    is_required: boolean;
  }>;
}

interface TemplateFormProps {
  mode: 'create' | 'edit';
  initial?: {
    name: string;
    instructions: string | null;
    category_id: string | null;
    constraints: RecipeConstraint[];
  };
  submitting: boolean;
  onSubmit: (body: {
    name: string;
    instructions: string | null;
    category_id: string | null;
    constraints: RecipeConstraintIn[];
  }) => void | Promise<void>;
}

export function TemplateForm({
  mode,
  initial,
  submitting,
  onSubmit,
}: TemplateFormProps) {
  const { t } = useTranslation('recipe');
  const categories = useCategories();
  const [touched, setTouched] = useState(false);

  const form = useForm<TemplateFormValues>({
    initialValues: {
      name: '',
      instructions: '',
      category_id: '',
      constraints: [],
    },
    validate: {
      name: (v) => (v.trim() ? null : t('validation.name_required')),
      constraints: {
        category_id: (v) =>
          v ? null : t('constraint.label_placeholder'),
        min_pct: (v) =>
          v >= 0 && v <= 100 ? null : t('validation.fraction_range'),
        max_pct: (v, values, path) => {
          if (v < 0 || v > 100) return t('validation.fraction_range');
          // path = "constraints.0.max_pct" — peek at the corresponding min
          const idx = Number(path?.split('.')[1] ?? '-1');
          const min = values.constraints[idx]?.min_pct ?? 0;
          if (v < min) return t('validation.max_below_min');
          return null;
        },
      },
    },
  });

  useEffect(() => {
    if (initial) {
      form.setInitialValues({
        name: initial.name,
        instructions: initial.instructions ?? '',
        category_id: initial.category_id ?? '',
        constraints: initial.constraints.map((c) => ({
          category_id: c.category_id,
          min_pct: Math.round(c.min_fraction * 100),
          max_pct: Math.round(c.max_fraction * 100),
          is_required: c.is_required,
        })),
      });
      form.reset();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial?.name, initial?.category_id, initial?.constraints.length]);

  const categoryOptions = flattenForSelect(categories.data ?? []);
  const categoriesEmpty =
    !categories.isLoading && (categories.data ?? []).length === 0;

  const submit = form.onSubmit(async (values) => {
    setTouched(true);
    // Extra guard: reject if any constraint reuses a category — backend
    // would also reject but the message will be friendlier here.
    const seen = new Set<string>();
    for (const c of values.constraints) {
      if (seen.has(c.category_id)) {
        notifications.show({
          color: 'red',
          message: t('validation.duplicate_category'),
        });
        return;
      }
      seen.add(c.category_id);
    }
    try {
      await onSubmit({
        name: values.name.trim(),
        instructions: values.instructions.trim() || null,
        category_id: values.category_id || null,
        constraints: values.constraints.map((c) => ({
          category_id: c.category_id,
          min_fraction: c.min_pct / 100,
          max_fraction: c.max_pct / 100,
          is_required: c.is_required,
        })),
      });
    } catch (err) {
      showErrorToast(err);
    }
  });

  return (
    <Paper withBorder p="lg" radius="md">
      <form onSubmit={submit}>
        <Stack>
          <TextInput
            label={t('form.name')}
            required
            {...form.getInputProps('name')}
          />
          <Textarea
            label={t('form.instructions')}
            placeholder={t('form.instructions_placeholder')}
            autosize
            minRows={2}
            {...form.getInputProps('instructions')}
          />

          <Select
            label={t('form.category_label')}
            description={t('form.category_help')}
            placeholder={t('form.category_none')}
            data={categoryOptions}
            searchable
            clearable
            checkIconPosition="right"
            {...form.getInputProps('category_id')}
          />

          <Group justify="space-between" mt="sm">
            <Title order={5}>{t('form.constraints_section')}</Title>
            <Button
              size="xs"
              variant="light"
              disabled={categoriesEmpty}
              onClick={() =>
                form.insertListItem('constraints', {
                  category_id: '',
                  min_pct: 0,
                  max_pct: 100,
                  is_required: false,
                })
              }
            >
              {t('form.add_constraint')}
            </Button>
          </Group>
          <Text size="xs" c="dimmed">
            {t('form.constraints_help')}
          </Text>

          {categoriesEmpty && (
            <Alert color="yellow">{t('form.no_categories')}</Alert>
          )}

          {form.values.constraints.map((_c, idx) => (
            <Group key={idx} align="flex-end" wrap="nowrap" gap="xs">
              <Select
                label={idx === 0 ? t('constraint.label') : undefined}
                placeholder={t('constraint.label_placeholder')}
                data={categoryOptions}
                searchable
                checkIconPosition="right"
                style={{ flex: 1 }}
                {...form.getInputProps(`constraints.${idx}.category_id`)}
              />
              <NumberInput
                label={idx === 0 ? t('form.min_fraction') : undefined}
                min={0}
                max={100}
                w={90}
                suffix="%"
                {...form.getInputProps(`constraints.${idx}.min_pct`)}
              />
              <NumberInput
                label={idx === 0 ? t('form.max_fraction') : undefined}
                min={0}
                max={100}
                w={90}
                suffix="%"
                {...form.getInputProps(`constraints.${idx}.max_pct`)}
              />
              <Checkbox
                label={idx === 0 ? t('form.required') : undefined}
                {...form.getInputProps(`constraints.${idx}.is_required`, {
                  type: 'checkbox',
                })}
              />
              <ActionIcon
                color="red"
                variant="subtle"
                onClick={() => form.removeListItem('constraints', idx)}
                aria-label={t('form.remove_constraint')}
              >
                ×
              </ActionIcon>
            </Group>
          ))}

          <Group justify="flex-end" mt="md">
            <Button type="submit" loading={submitting} disabled={!touched && !form.isDirty() && mode === 'edit'}>
              {mode === 'create' ? t('form.submit_create') : t('form.submit_save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Paper>
  );
}
