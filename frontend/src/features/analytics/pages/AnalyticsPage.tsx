import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Card,
  Center,
  Container,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import {
  useCostByCategory,
  useCostEfficiency,
  useNutritionByCategory,
  useWasteRate,
  type BreakdownMode,
} from '../api';
import { round, round1 } from '../../../lib/format';
import { shiftDays, todayString } from '../../../lib/format';
import { CategoryBreakdownCard } from '../components/CategoryBreakdownCard';
import { DateRangePicker } from '../components/DateRangePicker';
import { IntakeTrendsCard } from '../components/IntakeTrendsCard';
import type { RangePreset } from '../dateUtils';

export function AnalyticsPage() {
  const { t } = useTranslation('analytics');
  const today = todayString();
  const [range, setRange] = useState<{
    start: string;
    end: string;
    preset: RangePreset;
  }>({ start: shiftDays(today, -30), end: today, preset: '30d' });
  // Recipes-mode by default — prepared dishes appear under their own
  // category (with the new template-category feature). Ingredients
  // expands them back to their raw constituents.
  const [breakdownMode, setBreakdownMode] = useState<BreakdownMode>('recipes');

  const enabled = range.start <= range.end;
  const cost = useCostByCategory(range.start, range.end, enabled, breakdownMode);
  const nutrition = useNutritionByCategory(
    range.start, range.end, enabled, breakdownMode,
  );
  const waste = useWasteRate(range.start, range.end, enabled);
  const efficiency = useCostEfficiency(range.start, range.end, enabled);

  return (
    <Container size={1200}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('page.title')}</Title>
        <Button variant="default" component={Link} to="/analytics/trends">
          {t('page.trends_link')}
        </Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('page.subtitle')}
      </Text>

      <Card withBorder padding="md" radius="md" mb="lg">
        <DateRangePicker
          start={range.start}
          end={range.end}
          preset={range.preset}
          onChange={setRange}
        />
        {!enabled && (
          <Alert color="red" mt="sm">
            {t('validation.end_before_start')}
          </Alert>
        )}
      </Card>

      <Stack gap="lg">
        <CategoryBreakdownCard
          cost={cost.data}
          nutrition={nutrition.data}
          isLoading={cost.isLoading || nutrition.isLoading}
          error={cost.error ?? nutrition.error}
          start={range.start}
          end={range.end}
          breakdownMode={breakdownMode}
          onBreakdownModeChange={setBreakdownMode}
        />
        <IntakeTrendsCard start={range.start} end={range.end} enabled={enabled} />
        <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="lg">
          <WasteRateCard
            data={waste.data}
            isLoading={waste.isLoading}
            error={waste.error}
          />
          <CostEfficiencyCard
            data={efficiency.data}
            isLoading={efficiency.isLoading}
            error={efficiency.error}
          />
        </SimpleGrid>
      </Stack>
    </Container>
  );
}

function SectionWrapper({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <Card withBorder padding="lg" radius="md">
      <Title order={4} mb="sm">
        {title}
      </Title>
      {children}
    </Card>
  );
}

function StateOr<T>({
  data,
  isLoading,
  error,
  emptyText,
  empty,
  render,
}: {
  data: T | undefined;
  isLoading: boolean;
  error: unknown;
  emptyText: string;
  empty: (data: T) => boolean;
  render: (data: T) => React.ReactNode;
}) {
  if (isLoading)
    return (
      <Center mih={120}>
        <Loader size="sm" />
      </Center>
    );
  if (error)
    return <Alert color="red">{normalizeError(error).message}</Alert>;
  if (!data)
    return <Alert color="red">{normalizeError(undefined).message}</Alert>;
  if (empty(data))
    return (
      <Text c="dimmed" ta="center" py="md">
        {emptyText}
      </Text>
    );
  return <>{render(data)}</>;
}

function WasteRateCard({
  data,
  isLoading,
  error,
}: {
  data: ReturnType<typeof useWasteRate>['data'];
  isLoading: boolean;
  error: unknown;
}) {
  const { t } = useTranslation('analytics');
  return (
    <SectionWrapper title={t('waste_rate.title')}>
      <StateOr
        data={data}
        isLoading={isLoading}
        error={error}
        emptyText={t('waste_rate.empty')}
        empty={(d) => d.by_category.length === 0 && d.overall_waste_rate === 0}
        render={(d) => (
          <Stack>
            <Group justify="space-between">
              <Text fw={500}>{t('waste_rate.overall')}</Text>
              <Text fw={700} c={d.overall_waste_rate > 0.15 ? 'red' : 'teal'}>
                {round1(d.overall_waste_rate * 100)}%
              </Text>
            </Group>
            <Text size="sm" fw={500}>
              {t('waste_rate.by_category')}
            </Text>
            <Table verticalSpacing="xs" fz="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('waste_rate.table_category')}</Table.Th>
                  <Table.Th>{t('waste_rate.table_rate')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {d.by_category.map((c) => (
                  <Table.Tr key={c.category}>
                    <Table.Td>{c.category}</Table.Td>
                    <Table.Td>{round1(c.waste_rate * 100)}%</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Stack>
        )}
      />
    </SectionWrapper>
  );
}

function CostEfficiencyCard({
  data,
  isLoading,
  error,
}: {
  data: ReturnType<typeof useCostEfficiency>['data'];
  isLoading: boolean;
  error: unknown;
}) {
  const { t } = useTranslation('analytics');
  return (
    <SectionWrapper title={t('cost_efficiency.title')}>
      <StateOr
        data={data}
        isLoading={isLoading}
        error={error}
        emptyText={t('cost_efficiency.empty')}
        empty={(d) => d.by_food.length === 0}
        render={(d) => (
          <Stack>
            <SimpleGrid cols={2} spacing="md">
              <Stack gap={2}>
                <Text size="xs" c="dimmed">
                  {t('cost_efficiency.per_calorie')}
                </Text>
                <Text fw={700}>{round(d.cost_per_calorie, 4)}</Text>
              </Stack>
              <Stack gap={2}>
                <Text size="xs" c="dimmed">
                  {t('cost_efficiency.per_gram_protein')}
                </Text>
                <Text fw={700}>{round(d.cost_per_gram_protein, 4)}</Text>
              </Stack>
            </SimpleGrid>
            <Text size="sm" fw={500}>
              {t('cost_efficiency.by_food_section')}
            </Text>
            <Table verticalSpacing="xs" fz="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('cost_efficiency.table_food')}</Table.Th>
                  <Table.Th>{t('cost_efficiency.table_cost')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {d.by_food.map((f) => (
                  <Table.Tr key={f.food}>
                    <Table.Td>{f.food}</Table.Td>
                    <Table.Td>{round(f.cost_per_gram_protein, 4)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Stack>
        )}
      />
    </SectionWrapper>
  );
}

