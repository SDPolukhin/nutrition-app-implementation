import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Box,
  Card,
  Center,
  Loader,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import { normalizeError } from '../../../lib/errors';
import { round } from '../../../lib/format';
import { useGoal, useIntakeSummary } from '../../nutrition/api';
import {
  bucketIntake,
  pickResolution,
  type IntakeBucket,
} from './intakeBuckets';

interface IntakeTrendsCardProps {
  start: string;
  end: string;
  enabled: boolean;
}

export function IntakeTrendsCard({ start, end, enabled }: IntakeTrendsCardProps) {
  const { t, i18n } = useTranslation('analytics');
  const summary = useIntakeSummary(start, end, enabled);
  const goal = useGoal();

  const resolution = pickResolution(start, end);
  const buckets = useMemo(
    () => bucketIntake(summary.data?.days ?? [], resolution, i18n.language),
    [summary.data, resolution, i18n.language],
  );

  return (
    <Card withBorder padding="lg" radius="md">
      <Stack gap="xs" mb="md">
        <Title order={4}>{t('intake_trends.title')}</Title>
        <Text c="dimmed" size="sm">
          {t(`intake_trends.subtitle.${resolution}`)}
        </Text>
      </Stack>

      {summary.isLoading ? (
        <Center mih={220}>
          <Loader size="sm" />
        </Center>
      ) : summary.error ? (
        <Alert color="red">{normalizeError(summary.error).message}</Alert>
      ) : buckets.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('intake_trends.empty')}
        </Text>
      ) : (
        <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
          <IntakePanel
            buckets={buckets}
            metric="calories"
            title={t('intake_trends.calories.title')}
            unit={t('intake_trends.calories.unit')}
            color="#ff7043"
            dailyGoal={goal.data?.calories_target ?? null}
          />
          <IntakePanel
            buckets={buckets}
            metric="protein"
            title={t('intake_trends.protein.title')}
            unit={t('intake_trends.protein.unit')}
            color="#26a69a"
            dailyGoal={goal.data?.protein_target ?? null}
          />
        </SimpleGrid>
      )}
    </Card>
  );
}

interface IntakePanelProps {
  buckets: IntakeBucket[];
  metric: 'protein' | 'calories';
  title: string;
  unit: string;
  color: string;
  dailyGoal: number | null;
}

function IntakePanel({
  buckets,
  metric,
  title,
  unit,
  color,
  dailyGoal,
}: IntakePanelProps) {
  const { t } = useTranslation('analytics');

  // Scale the daily goal into a per-bucket target. When buckets are
  // uniform (daily, full weeks, etc.) a single ReferenceLine suffices.
  // When bucket sizes vary (partial weeks at range edges, calendar
  // months of 28-31 days), we use the *modal* bucket size so the line
  // represents the typical target. Bars above/below the line still
  // read meaningfully — partial buckets just look lower-than-average.
  const scaledTarget = useMemo(() => {
    if (dailyGoal == null) return null;
    if (buckets.length === 0) return null;
    const sizes = buckets.map((b) => b.bucket_days);
    const modal = sizes.sort((a, b) => b - a)[Math.floor(sizes.length / 2)];
    return dailyGoal * modal;
  }, [buckets, dailyGoal]);

  return (
    <Stack gap={4}>
      <Stack gap={0}>
        <Text fw={600} size="sm">
          {title}
        </Text>
        {scaledTarget != null && (
          <Text size="xs" c="dimmed">
            {t('intake_trends.target', {
              value: round(scaledTarget, 0),
              unit,
            })}
          </Text>
        )}
      </Stack>
      <Box h={240}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={buckets} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="label"
              fontSize={11}
              interval={buckets.length > 14 ? 'preserveStartEnd' : 0}
            />
            <YAxis fontSize={11} />
            <Tooltip
              formatter={(value: number) => [round(value, 0), unit]}
            />
            <Bar dataKey={metric} fill={color}>
              {buckets.map((b) => (
                <Cell key={b.key} fill={color} />
              ))}
            </Bar>
            {scaledTarget != null && (
              <ReferenceLine
                y={scaledTarget}
                stroke="#e53935"
                strokeDasharray="4 4"
                label={{
                  value: t('intake_trends.target_label'),
                  position: 'insideTopRight',
                  fontSize: 10,
                  fill: '#e53935',
                }}
                ifOverflow="extendDomain"
              />
            )}
          </BarChart>
        </ResponsiveContainer>
      </Box>
      {scaledTarget == null && (
        <Text size="xs" c="dimmed">
          {t('intake_trends.no_goal_hint')}
        </Text>
      )}
    </Stack>
  );
}
