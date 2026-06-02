import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Center,
  Checkbox,
  Container,
  Group,
  Loader,
  Paper,
  Select,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { useDailyIntake } from '../../nutrition/api';
import { todayString } from '../../../lib/format';
import { showErrorToast } from '../../../lib/notifications';
import {
  useRecommend,
  type MealBreakdown,
  type MealType,
  type RecommendResponseBody,
} from '../api';
import { RecommendedMealCard } from '../components/RecommendedMealCard';

const MEAL_TYPES: MealType[] = ['breakfast', 'lunch', 'dinner', 'snack'];

export function RecommendPage() {
  const { t } = useTranslation('recommendation');
  const recommend = useRecommend();
  const today = todayString();
  const intake = useDailyIntake(today);

  const [mealType, setMealType] = useState<MealType>('dinner');
  const [autoFill, setAutoFill] = useState(true);
  const [result, setResult] = useState<RecommendResponseBody | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async () => {
    setSubmitting(true);
    setResult(null);
    try {
      const previous: MealBreakdown[] = [];
      if (autoFill && intake.data && intake.data.meal_count > 0) {
        // Backend expects a list of MealBreakdowns; we don't have per-meal
        // splits client-side, so we send a single aggregate that matches
        // the day's totals. Functionally equivalent for the goal-residual
        // computation the recommender uses.
        previous.push({
          protein: intake.data.total_protein,
          carbs: intake.data.total_carbs,
          fat: intake.data.total_fat,
          calories: intake.data.total_calories,
        });
      }
      const body = {
        meal_type: mealType,
        previous_meals_today: previous,
      };
      const response = await recommend.mutateAsync(body);
      setResult(response);
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Container size={1100}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('page.title')}</Title>
        <Button variant="default" component={Link} to="/recommendations/preferences">
          {t('page.preferences_link')}
        </Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('page.subtitle')}
      </Text>

      <Paper withBorder p="lg" radius="md" mb="lg">
        <Stack>
          <Title order={5}>{t('recommend.form_title')}</Title>
          <Select
            label={t('recommend.meal_type')}
            data={MEAL_TYPES.map((m) => ({
              value: m,
              label: t(`meal_types.${m}`, { ns: 'nutrition' }),
            }))}
            value={mealType}
            onChange={(v) => v && setMealType(v as MealType)}
            allowDeselect={false}
            checkIconPosition="right"
          />
          <Checkbox
            label={t('recommend.auto_fill')}
            description={t('recommend.auto_fill_hint')}
            checked={autoFill}
            onChange={(e) => setAutoFill(e.currentTarget.checked)}
          />
          <Group justify="flex-end">
            <Button onClick={() => void onSubmit()} loading={submitting}>
              {submitting ? t('recommend.submitting') : t('recommend.submit')}
            </Button>
          </Group>
        </Stack>
      </Paper>

      {submitting ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : result ? (
        result.recommendations.length === 0 ? (
          <Alert color="yellow">{t('recommend.no_results')}</Alert>
        ) : (
          <Stack gap="md">
            <Text size="sm" c="dimmed">
              {t('recommend.result_count', {
                count: result.recommendations.length,
              })}
            </Text>
            <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
              {result.recommendations.map((meal, idx) => (
                <RecommendedMealCard
                  key={idx}
                  meal={meal}
                  currency={result.currency}
                />
              ))}
            </SimpleGrid>
          </Stack>
        )
      ) : null}
    </Container>
  );
}

