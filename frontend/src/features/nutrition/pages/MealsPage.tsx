import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useDisclosure } from '@mantine/hooks';
import {
  Alert,
  Button,
  Center,
  Container,
  Divider,
  Group,
  Loader,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { normalizeError } from '../../../lib/errors';
import { shiftDays, todayString as today } from '../../../lib/format';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useDailyIntake,
  useDeleteMeal,
  useGoal,
  useMealsOnDate,
  type MealType,
  type MealWithItems,
} from '../api';
import { DailyIntakeCard } from '../components/DailyIntakeCard';
import { LogMealModal } from '../components/LogMealModal';
import { MealCard } from '../components/MealCard';

const MEAL_TYPE_ORDER: MealType[] = ['breakfast', 'lunch', 'dinner', 'snack'];

export function MealsPage() {
  const { t } = useTranslation('nutrition');
  const [date, setDate] = useState<string>(today());
  const meals = useMealsOnDate(date);
  const intake = useDailyIntake(date);
  const goal = useGoal();
  const remove = useDeleteMeal();
  const [logOpen, log] = useDisclosure(false);

  const isToday = date === today();

  const onDelete = async (mealId: string) => {
    if (!window.confirm(t('meals.delete_confirm'))) return;
    try {
      await remove.mutateAsync(mealId);
      showSuccessToast(t('meals.deleted'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  const grouped = groupByType(meals.data ?? []);

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('meals.title')}</Title>
        <Button onClick={log.open}>{t('meals.log_meal')}</Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('meals.subtitle')}
      </Text>

      <Group mb="lg">
        <Button
          variant="subtle"
          onClick={() => setDate(shiftDays(date, -1))}
          aria-label={t('meals.previous_day')}
        >
          ← {t('meals.previous_day')}
        </Button>
        <TextInput
          type="date"
          value={date}
          onChange={(e) => setDate(e.currentTarget.value)}
          aria-label={t('meals.date')}
        />
        <Button
          variant="subtle"
          onClick={() => setDate(shiftDays(date, 1))}
          aria-label={t('meals.next_day')}
          disabled={date >= today()}
        >
          {t('meals.next_day')} →
        </Button>
        {!isToday && (
          <Button variant="default" onClick={() => setDate(today())}>
            {t('meals.today')}
          </Button>
        )}
      </Group>

      <Stack gap="lg">
        <DailyIntakeCard
          date={date}
          intake={intake.data}
          goal={goal.data}
          isToday={isToday}
        />

        <Divider />

        {meals.isLoading ? (
          <Center mih="20vh">
            <Loader />
          </Center>
        ) : meals.isError ? (
          <Alert color="red">{normalizeError(meals.error).message}</Alert>
        ) : (meals.data?.length ?? 0) === 0 ? (
          <Text c="dimmed" ta="center" py="xl">
            {t('meals.empty')}
          </Text>
        ) : (
          <Stack gap="md">
            {MEAL_TYPE_ORDER.map((mealType) => {
              const list = grouped[mealType] ?? [];
              if (list.length === 0) return null;
              return (
                <Stack key={mealType} gap="xs">
                  {list.map((meal) => (
                    <MealCard key={meal.id} meal={meal} onDelete={onDelete} />
                  ))}
                </Stack>
              );
            })}
          </Stack>
        )}
      </Stack>

      <LogMealModal opened={logOpen} onClose={log.close} defaultDate={date} />
    </Container>
  );
}

function groupByType(
  meals: MealWithItems[],
): Partial<Record<MealType, MealWithItems[]>> {
  const out: Partial<Record<MealType, MealWithItems[]>> = {};
  for (const m of meals) {
    (out[m.meal_type] ??= []).push(m);
  }
  for (const list of Object.values(out)) {
    list?.sort(
      (a, b) =>
        new Date(a.occurred_at).getTime() - new Date(b.occurred_at).getTime(),
    );
  }
  return out;
}

