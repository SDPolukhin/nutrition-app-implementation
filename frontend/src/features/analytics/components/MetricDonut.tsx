import { useTranslation } from 'react-i18next';
import { Box, Stack, Text } from '@mantine/core';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';

import { round1, round2 } from '../../../lib/format';
import { colorFor, type VisibleSlice } from './analyticsTree';

interface MetricDonutProps {
  title: string;
  unit: string;
  slices: VisibleSlice[];
  // Fired with the slice's clickableId. The host (CategoryBreakdownCard)
  // owns the expand/hide state — clicking an expandable slice asks it
  // to drill in, propagating to every donut that shares the same legend.
  onSliceClick: (clickableId: string) => void;
}

function tooltipFormatter(value: number): string {
  return String(round2(value));
}

export function MetricDonut({
  title,
  unit,
  slices,
  onSliceClick,
}: MetricDonutProps) {
  const { t } = useTranslation('analytics');
  const total = slices.reduce((acc, s) => acc + s.value, 0);

  return (
    <Stack gap={4}>
      <Stack gap={0} ta="center">
        <Text fw={600} size="sm">
          {title}
        </Text>
        <Text size="xs" c="dimmed">
          {round1(total)} {unit}
        </Text>
      </Stack>
      <Box h={180}>
        {slices.length === 0 ? (
          <Text c="dimmed" ta="center" pt="lg" size="sm">
            {t('category_breakdown.no_data')}
          </Text>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={slices}
                dataKey="value"
                nameKey="label"
                innerRadius="55%"
                outerRadius="85%"
                paddingAngle={1}
                isAnimationActive
                onClick={(_, idx) => {
                  const slice = slices[idx as number];
                  if (slice?.canExpand && slice.clickableId) {
                    onSliceClick(slice.clickableId);
                  }
                }}
              >
                {slices.map((s) => (
                  <Cell
                    key={s.id}
                    fill={colorFor(s.rootIndex, s.depth)}
                    style={{ cursor: s.canExpand ? 'pointer' : 'default' }}
                  />
                ))}
              </Pie>
              <Tooltip formatter={tooltipFormatter} />
            </PieChart>
          </ResponsiveContainer>
        )}
      </Box>
    </Stack>
  );
}
