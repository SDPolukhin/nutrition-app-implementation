import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { LineChart } from '@mantine/charts';
import {
  Alert,
  Button,
  Card,
  Center,
  Container,
  Group,
  Loader,
  NumberInput,
  Paper,
  Select,
  Stack,
  Text,
  Title,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import { useWeeklyTrend, type TrendMetric } from '../api';

const METRICS: TrendMetric[] = ['total_cost', 'total_calories', 'meal_count'];

export function TrendsPage() {
  const { t } = useTranslation('analytics');
  const [metric, setMetric] = useState<TrendMetric>('total_cost');
  const [weeks, setWeeks] = useState<number>(12);
  const trend = useWeeklyTrend(metric, weeks);

  return (
    <Container size={1100}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to="/analytics">
          ← {t('page.back_to_analytics')}
        </Button>
        <Title order={2}>{t('trends.title')}</Title>
      </Group>

      <Card withBorder padding="md" radius="md" mb="lg">
        <Group>
          <Select
            label={t('trends.metric_label')}
            data={METRICS.map((m) => ({
              value: m,
              label: t(`trends.metrics.${m}`),
            }))}
            value={metric}
            onChange={(v) => v && setMetric(v as TrendMetric)}
            allowDeselect={false}
            checkIconPosition="right"
            w={240}
          />
          <NumberInput
            label={t('trends.weeks_label')}
            min={1}
            max={104}
            value={weeks}
            onChange={(v) =>
              setWeeks(typeof v === 'number' ? Math.min(104, Math.max(1, v)) : 12)
            }
            w={120}
          />
        </Group>
      </Card>

      <Paper withBorder p="lg" radius="md">
        {trend.isLoading ? (
          <Center mih={240}>
            <Loader />
          </Center>
        ) : trend.isError ? (
          <Alert color="red">{normalizeError(trend.error).message}</Alert>
        ) : trend.data && trend.data.weeks.length === 0 ? (
          <Text c="dimmed" ta="center" py="xl">
            {t('trends.empty')}
          </Text>
        ) : (
          <Stack>
            <LineChart
              h={320}
              data={(trend.data?.weeks ?? []).map((w) => ({
                week: w.week_start.slice(5),
                value: w.value,
              }))}
              dataKey="week"
              series={[
                {
                  name: 'value',
                  color: 'teal.6',
                  label: t(`trends.metrics.${metric}`),
                },
              ]}
              withDots
              withLegend
              curveType="monotone"
            />
          </Stack>
        )}
      </Paper>
    </Container>
  );
}
