import { useTranslation } from 'react-i18next';
import {
  Badge,
  Card,
  Divider,
  Group,
  Progress,
  Stack,
  Table,
  Text,
} from '@mantine/core';

import { round1, round2 } from '../../../lib/format';
import type { RecommendedMeal } from '../api';

interface RecommendedMealCardProps {
  meal: RecommendedMeal;
  currency: string;
}

export function RecommendedMealCard({
  meal,
  currency,
}: RecommendedMealCardProps) {
  const { t } = useTranslation('recommendation');
  const { t: tNutrition } = useTranslation('nutrition');
  const score = Math.round(meal.preference_score);

  return (
    <Card withBorder radius="md" padding="lg">
      <Group justify="space-between" mb="sm">
        <Stack gap={2}>
          <Text fw={600}>
            {meal.components.map((c) => c.food_type).join(' · ')}
          </Text>
          <Text size="sm" c="dimmed">
            {t('meal.cost', {
              cost: round2(meal.total_cost),
              currency,
            })}
          </Text>
        </Stack>
        <Badge variant="light" color={score >= 70 ? 'teal' : score >= 40 ? 'yellow' : 'gray'}>
          {t('meal.preference_score_value', { score })}
        </Badge>
      </Group>

      <Text size="sm" fw={500} mb={4}>
        {t('meal.components_section')}
      </Text>
      <Table withRowBorders={false} verticalSpacing={4} fz="sm" mb="sm">
        <Table.Tbody>
          {meal.components.map((c) => (
            <Table.Tr key={c.food_type_id}>
              <Table.Td>{c.food_type}</Table.Td>
              <Table.Td ta="right">
                {round1(c.quantity)} {c.unit}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>

      <Divider my="xs" />

      <Text size="sm" fw={500} mb={4}>
        {t('meal.totals_section')}
      </Text>
      <Stack gap={4}>
        <MacroLine
          label={tNutrition('macros.protein')}
          value={round1(meal.totals.protein)}
          unit={tNutrition('macros.grams_unit')}
        />
        <MacroLine
          label={tNutrition('macros.carbs')}
          value={round1(meal.totals.carbs)}
          unit={tNutrition('macros.grams_unit')}
        />
        <MacroLine
          label={tNutrition('macros.fat')}
          value={round1(meal.totals.fat)}
          unit={tNutrition('macros.grams_unit')}
        />
        <MacroLine
          label={tNutrition('macros.calories')}
          value={round1(meal.totals.calories)}
          unit={tNutrition('macros.kcal_unit')}
        />
      </Stack>

      {Object.keys(meal.deviations).length > 0 && (
        <>
          <Divider my="xs" />
          <Text size="xs" c="dimmed" mb={4}>
            {t('meal.deviations_section')}
          </Text>
          <Stack gap={4}>
            {Object.entries(meal.deviations).map(([macro, deviation]) => (
              <DeviationLine
                key={macro}
                label={tNutrition(`macros.${macro}`)}
                deviation={deviation}
              />
            ))}
          </Stack>
        </>
      )}
    </Card>
  );
}

function MacroLine({
  label,
  value,
  unit,
}: {
  label: string;
  value: number;
  unit: string;
}) {
  return (
    <Group justify="space-between">
      <Text size="sm">{label}</Text>
      <Text size="sm" c="dimmed">
        {value} {unit}
      </Text>
    </Group>
  );
}

function DeviationLine({
  label,
  deviation,
}: {
  label: string;
  deviation: number;
}) {
  // Deviation is signed and unitless-ish (relative to target). Cap and
  // colorize: green close to 0, yellow moderate, red far.
  const absPct = Math.min(150, Math.round(Math.abs(deviation) * 100));
  const color = absPct < 10 ? 'teal' : absPct < 30 ? 'yellow' : 'red';
  const sign = deviation >= 0 ? '+' : '−';
  return (
    <Group gap="sm" wrap="nowrap">
      <Text size="xs" w={70}>
        {label}
      </Text>
      <Progress value={Math.min(100, absPct)} color={color} style={{ flex: 1 }} />
      <Text size="xs" c="dimmed" w={50} ta="right">
        {sign}
        {absPct}%
      </Text>
    </Group>
  );
}

