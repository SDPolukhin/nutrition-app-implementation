import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Alert,
  Badge,
  Box,
  Button,
  Center,
  Container,
  Divider,
  Group,
  Loader,
  NumberInput,
  Paper,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';

import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useFood, useForkFood, useUpdateFood } from '../api';
import { NutritionPanel } from '../components/NutritionPanel';
import { ServingsTable } from '../components/ServingsTable';
import {
  useAssignFoodToCategory,
  useFoodCategory,
} from '../../category/api';
import { CategoryPicker } from '../../category/components/CategoryPicker';

export function FoodDetailPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('food');
  const navigate = useNavigate();
  const food = useFood(id);
  const fork = useForkFood();
  const [editing, setEditing] = useState(false);

  const handleFork = async () => {
    try {
      const copy = await fork.mutateAsync(id);
      showSuccessToast(t('detail.customized'));
      navigate(`/foods/${copy.id}`);
    } catch (err) {
      const e = normalizeError(err);
      // The backend returns the existing override's id when a CONFLICT
      // is hit — surface a "go to existing" path so the user can edit
      // the override they already created instead of staring at an
      // unhelpful error.
      const details =
        typeof err === 'object' && err !== null && 'error' in err
          ? (err as { error?: { details?: { food_type_id?: string } } }).error
              ?.details
          : undefined;
      const existingId = details?.food_type_id;
      if (existingId) {
        notifications.show({
          color: 'orange',
          message: t('detail.customize_existing'),
        });
        navigate(`/foods/${existingId}`);
        return;
      }
      notifications.show({ color: 'red', message: e.message });
    }
  };

  if (food.isLoading) {
    return (
      <Center mih="40vh">
        <Loader />
      </Center>
    );
  }
  if (food.isError || !food.data) {
    return (
      <Container size={760}>
        <Alert color="red">{normalizeError(food.error).message}</Alert>
      </Container>
    );
  }
  const f = food.data;
  // Globals (created_by_family_id == null) and prepared dishes are
  // read-only — gate edit affordances on owning-family + non-recipe.
  const editable =
    f.created_by_family_id !== null && f.recipe_template_id === null;
  // Globals can be forked into a family-scoped override the active
  // family can then edit. Prepared-dish stand-ins cannot be forked
  // because their macros belong to a recipe.
  const forkable =
    f.created_by_family_id === null && f.recipe_template_id === null;

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md" wrap="wrap">
        <Group>
          <Button variant="subtle" component={Link} to="/foods">
            ← {t('detail.back')}
          </Button>
          <Title order={2}>{f.name}</Title>
          <Badge variant="light" color={f.created_by_family_id ? 'teal' : 'gray'}>
            {f.created_by_family_id
              ? t('detail.scope_family')
              : t('detail.scope_global')}
          </Badge>
        </Group>
        <Group>
          {forkable && (
            <Button
              variant="default"
              onClick={handleFork}
              loading={fork.isPending}
            >
              {t('detail.customize')}
            </Button>
          )}
          {editable && (
            <Button
              variant={editing ? 'subtle' : 'default'}
              onClick={() => setEditing((v) => !v)}
            >
              {editing ? t('detail.edit_cancel') : t('detail.edit')}
            </Button>
          )}
        </Group>
      </Group>
      {forkable && (
        <Alert color="blue" mb="lg" variant="light">
          {t('detail.customize_hint')}
        </Alert>
      )}

      <Paper withBorder p="lg" radius="md" mb="lg">
        <Stack gap="xs">
          <Group>
            <Text fw={500}>{t('detail.barcode')}:</Text>
            <Text>{f.barcode ?? t('detail.no_barcode')}</Text>
          </Group>
          <Group>
            <Text fw={500}>{t('detail.source')}:</Text>
            <Text>{t(`source.${f.source}`)}</Text>
          </Group>
        </Stack>
      </Paper>

      <Title order={4} mb="sm">
        {t('detail.category_section')}
      </Title>
      <Paper withBorder p="lg" radius="md" mb="lg">
        <CategoryAssignment foodTypeId={f.id} foodName={f.name} />
      </Paper>

      <Title order={4} mb="sm">
        {t('detail.macros_section')}
      </Title>
      <Paper withBorder p="lg" radius="md" mb="lg">
        {editable && editing ? (
          <EditableMacrosPanel
            foodId={f.id}
            initial={{
              name: f.name,
              protein_per_100g: f.protein_per_100g,
              carbs_per_100g: f.carbs_per_100g,
              fat_per_100g: f.fat_per_100g,
              calories_per_100g: f.calories_per_100g,
              barcode: f.barcode ?? '',
            }}
            onDone={() => setEditing(false)}
          />
        ) : (
          <NutritionPanel foodId={f.id} />
        )}
      </Paper>

      <Divider my="lg" />

      <Title order={4} mb="sm">
        {t('detail.servings_section')}
      </Title>
      <ServingsTable foodId={f.id} />
    </Container>
  );
}

interface EditableInitial {
  name: string;
  protein_per_100g: number;
  carbs_per_100g: number;
  fat_per_100g: number;
  calories_per_100g: number;
  barcode: string;
}

function EditableMacrosPanel({
  foodId,
  initial,
  onDone,
}: {
  foodId: string;
  initial: EditableInitial;
  onDone: () => void;
}) {
  const { t } = useTranslation('food');
  const update = useUpdateFood(foodId);
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    name: z.string().min(1, t('validation.name_required')),
    protein_per_100g: z
      .number()
      .min(0, t('validation.macro_range'))
      .max(100, t('validation.macro_range')),
    carbs_per_100g: z
      .number()
      .min(0, t('validation.macro_range'))
      .max(100, t('validation.macro_range')),
    fat_per_100g: z
      .number()
      .min(0, t('validation.macro_range'))
      .max(100, t('validation.macro_range')),
    calories_per_100g: z
      .number()
      .min(0, t('validation.calories_range'))
      .max(2000, t('validation.calories_range')),
    barcode: z.string(),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: initial,
    validate: zodResolver(schema),
  });

  // Re-seed when the underlying food row refreshes (e.g. after save) so
  // the form shows the persisted values rather than stale initial props.
  useEffect(() => {
    form.setInitialValues(initial);
    form.setValues(initial);
    form.resetDirty();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    initial.name,
    initial.protein_per_100g,
    initial.carbs_per_100g,
    initial.fat_per_100g,
    initial.calories_per_100g,
    initial.barcode,
  ]);

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await update.mutateAsync({
        name: values.name,
        protein_per_100g: values.protein_per_100g,
        carbs_per_100g: values.carbs_per_100g,
        fat_per_100g: values.fat_per_100g,
        calories_per_100g: values.calories_per_100g,
        barcode: values.barcode ? values.barcode : null,
      });
      showSuccessToast(t('detail.edit_saved'));
      onDone();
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
          <Button
            variant="subtle"
            onClick={() => {
              form.setValues(initial);
              form.resetDirty();
              onDone();
            }}
          >
            {t('detail.edit_cancel')}
          </Button>
          <Button
            type="submit"
            loading={submitting}
            disabled={!form.isDirty()}
          >
            {t('detail.edit_save')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

function CategoryAssignment({
  foodTypeId,
  foodName,
}: {
  foodTypeId: string;
  foodName: string;
}) {
  const { t } = useTranslation('food');
  const current = useFoodCategory(foodTypeId);
  const assign = useAssignFoodToCategory();
  const [pending, setPending] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (current.isLoading) {
    return <Loader size="sm" />;
  }

  const currentId = current.data?.id ?? null;
  const selected = pending ?? currentId;
  const dirty = selected !== currentId && selected !== null;

  const onSave = async () => {
    if (!selected) return;
    setSubmitting(true);
    try {
      await assign.mutateAsync({
        food_type_id: foodTypeId,
        category_id: selected,
      });
      setPending(null);
      showSuccessToast(t('detail.category_assigned'));
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Stack gap="sm">
      <Group>
        <Text fw={500}>{t('detail.category_section')}:</Text>
        <Text>{current.data?.name ?? t('detail.category_none')}</Text>
      </Group>
      <Group align="flex-end" wrap="nowrap">
        <Box style={{ flex: 1 }}>
          <CategoryPicker
            foodName={foodName}
            value={selected}
            onChange={setPending}
            placeholder={
              currentId
                ? t('detail.category_change')
                : t('detail.category_assign')
            }
          />
        </Box>
        <Button onClick={onSave} loading={submitting} disabled={!dirty}>
          {t('detail.edit_save')}
        </Button>
      </Group>
    </Stack>
  );
}
