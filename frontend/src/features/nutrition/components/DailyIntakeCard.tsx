import { useTranslation } from 'react-i18next';
import { Group, Paper, Progress, Stack, Text, Title } from '@mantine/core';

import type { DailyIntake, Goal } from '../api';

interface DailyIntakeCardProps {
  date: string;
  intake: DailyIntake | undefined;
  goal: Goal | null | undefined;
  isToday: boolean;
}

export function DailyIntakeCard({
  date,
  intake,
  goal,
  isToday,
}: DailyIntakeCardProps) {
  const { t } = useTranslation('nutrition');
  if (!intake) return null;

  const macros = [
    {
      key: 'protein',
      actual: intake.total_protein,
      target: goal?.protein_target,
      unit: t('macros.grams_unit'),
    },
    {
      key: 'carbs',
      actual: intake.total_carbs,
      target: goal?.carbs_target,
      unit: t('macros.grams_unit'),
    },
    {
      key: 'fat',
      actual: intake.total_fat,
      target: goal?.fat_target,
      unit: t('macros.grams_unit'),
    },
    {
      key: 'calories',
      actual: intake.total_calories,
      target: goal?.calories_target,
      unit: t('macros.kcal_unit'),
    },
  ];

  return (
    <Paper withBorder radius="md" p="lg">
      <Group justify="space-between" mb="md">
        <Title order={4}>
          {isToday
            ? t('intake.today_title')
            : t('intake.selected_title', { date })}
        </Title>
      </Group>
      {intake.meal_count === 0 ? (
        <Text c="dimmed">{t('intake.no_meals')}</Text>
      ) : (
        <Stack gap="md">
          {macros.map((m) => {
            const percent =
              m.target && m.target > 0
                ? Math.min(150, Math.round((m.actual / m.target) * 100))
                : null;
            const color =
              percent === null
                ? 'gray'
                : percent < 80
                  ? 'yellow'
                  : percent <= 110
                    ? 'teal'
                    : 'red';
            const barValue = percent === null ? 0 : Math.min(100, percent);
            return (
              <Stack gap={4} key={m.key}>
                <Group justify="space-between">
                  <Text size="sm" fw={500}>
                    {t(`macros.${m.key}`)}
                  </Text>
                  <Text size="sm" c="dimmed">
                    {m.target
                      ? t('intake.vs_target', {
                          actual: round1(m.actual),
                          target: m.target,
                          unit: m.unit,
                        })
                      : t('intake.actual_only', {
                          actual: round1(m.actual),
                          unit: m.unit,
                        })}
                  </Text>
                </Group>
                <Progress value={barValue} color={color} size="md" />
              </Stack>
            );
          })}
          {!goal && (
            <Text size="xs" c="dimmed">
              {t('intake.no_goal_hint')}
            </Text>
          )}
        </Stack>
      )}
    </Paper>
  );
}

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}
