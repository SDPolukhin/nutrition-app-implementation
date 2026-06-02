import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Alert,
  Button,
  Center,
  Container,
  Group,
  Loader,
  NumberInput,
  Paper,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useGoal, useSaveGoal } from '../api';

export function GoalsPage() {
  const { t } = useTranslation('nutrition');
  const goal = useGoal();
  const save = useSaveGoal();
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    protein_target: z
      .number()
      .gt(0, t('validation.target_positive'))
      .max(1000, t('validation.protein_max')),
    carbs_target: z
      .number()
      .gt(0, t('validation.target_positive'))
      .max(2000, t('validation.carbs_max')),
    fat_target: z
      .number()
      .gt(0, t('validation.target_positive'))
      .max(500, t('validation.fat_max')),
    calories_target: z
      .number()
      .gt(0, t('validation.target_positive'))
      .max(10000, t('validation.calories_max')),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: {
      protein_target: 100,
      carbs_target: 250,
      fat_target: 70,
      calories_target: 2000,
    },
    validate: zodResolver(schema),
  });

  useEffect(() => {
    if (goal.data) {
      const values = {
        protein_target: goal.data.protein_target,
        carbs_target: goal.data.carbs_target,
        fat_target: goal.data.fat_target,
        calories_target: goal.data.calories_target,
      };
      form.setInitialValues(values);
      form.setValues(values);
      form.resetDirty();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [goal.data]);

  if (goal.isLoading) {
    return (
      <Center mih="40vh">
        <Loader />
      </Center>
    );
  }

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await save.mutateAsync({
        hasExisting: Boolean(goal.data),
        body: values,
      });
      showSuccessToast(t('goals.saved'));
      form.resetDirty();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Container size={560}>
      <Title order={2} mb="md">
        {t('goals.title')}
      </Title>
      <Text c="dimmed" mb="lg">
        {t('goals.subtitle')}
      </Text>
      {!goal.data && (
        <Alert color="blue" mb="lg">
          {t('goals.not_set')}
        </Alert>
      )}
      <Paper withBorder p="lg" radius="md">
        <form onSubmit={onSubmit}>
          <Stack>
            <NumberInput
              label={t('goals.protein')}
              min={0}
              max={1000}
              required
              {...form.getInputProps('protein_target')}
            />
            <NumberInput
              label={t('goals.carbs')}
              min={0}
              max={2000}
              required
              {...form.getInputProps('carbs_target')}
            />
            <NumberInput
              label={t('goals.fat')}
              min={0}
              max={500}
              required
              {...form.getInputProps('fat_target')}
            />
            <NumberInput
              label={t('goals.calories')}
              min={0}
              max={10000}
              required
              {...form.getInputProps('calories_target')}
            />
            <Group justify="space-between">
              {goal.data && (
                <Text size="xs" c="dimmed">
                  {t('goals.updated_at', {
                    date: new Date(goal.data.updated_at).toLocaleString(),
                  })}
                </Text>
              )}
              <Button
                type="submit"
                loading={submitting}
                // When no goal exists yet the form sits on the suggested
                // baseline values and is therefore not "dirty" — keep
                // save enabled in that case so the user can persist the
                // baseline as-is on first visit.
                disabled={Boolean(goal.data) && !form.isDirty()}
                ml="auto"
              >
                {t('goals.save')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Paper>
    </Container>
  );
}
