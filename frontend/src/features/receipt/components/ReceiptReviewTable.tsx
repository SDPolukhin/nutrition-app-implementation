import { useTranslation } from 'react-i18next';
import {
  ActionIcon,
  Badge,
  Group,
  NumberInput,
  Stack,
  Table,
  Text,
} from '@mantine/core';

import { FoodPicker } from '../../food/components/FoodPicker';
import type { FoodType } from '../../food/api';
import { round2 } from '../../../lib/format';

export interface ReviewRow {
  raw_text: string;
  parsed_name: string;
  quantity: number;
  total: number | null;
  confidence: number;
  food: FoodType | null;
  // Whether the original parse auto-matched this row. Used to decide
  // whether to send a mapping write on confirm — only newly-picked or
  // user-changed rows produce mapping updates.
  initial_food_type_id: string | null;
  removed: boolean;
}

interface ReceiptReviewTableProps {
  rows: ReviewRow[];
  onChange: (index: number, patch: Partial<ReviewRow>) => void;
  onRemove: (index: number) => void;
}

export function ReceiptReviewTable({
  rows,
  onChange,
  onRemove,
}: ReceiptReviewTableProps) {
  const { t } = useTranslation('receipt');

  return (
    <Table withTableBorder withRowBorders striped highlightOnHover>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>{t('review.raw_text')} / {t('review.parsed_name')}</Table.Th>
          <Table.Th>{t('review.food')}</Table.Th>
          <Table.Th>{t('review.qty')}</Table.Th>
          <Table.Th>{t('review.total_col')}</Table.Th>
          <Table.Th />
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {rows.map((row, idx) => {
          const lowConfidence = row.confidence < 0.6;
          return (
            <Table.Tr
              key={idx}
              style={{
                opacity: row.removed ? 0.4 : 1,
                textDecoration: row.removed ? 'line-through' : undefined,
              }}
            >
              <Table.Td style={{ maxWidth: 240 }}>
                <Stack gap={2}>
                  <Group gap="xs">
                    <Text fw={500}>{row.parsed_name}</Text>
                    <Badge
                      size="xs"
                      variant="light"
                      color={lowConfidence ? 'orange' : 'gray'}
                    >
                      {t('review.confidence', {
                        percent: Math.round(row.confidence * 100),
                      })}
                    </Badge>
                  </Group>
                  <Text size="xs" c="dimmed" style={{ wordBreak: 'break-all' }}>
                    {row.raw_text}
                  </Text>
                  {lowConfidence && (
                    <Text size="xs" c="orange">
                      {t('review.low_confidence')}
                    </Text>
                  )}
                </Stack>
              </Table.Td>
              <Table.Td style={{ minWidth: 280 }}>
                <Stack gap={4}>
                  <FoodPicker
                    value={row.food}
                    onChange={(food) => onChange(idx, { food })}
                    disabled={row.removed}
                  />
                  {row.initial_food_type_id && row.food?.id === row.initial_food_type_id && (
                    <Badge size="xs" variant="outline" color="teal">
                      {t('review.auto_matched_badge')}
                    </Badge>
                  )}
                  {!row.food && !row.removed && (
                    <Badge size="xs" variant="outline" color="orange">
                      {t('review.unmatched_badge')}
                    </Badge>
                  )}
                </Stack>
              </Table.Td>
              <Table.Td style={{ width: 100 }}>
                <NumberInput
                  min={0}
                  decimalScale={2}
                  value={row.quantity}
                  onChange={(v) =>
                    onChange(idx, {
                      quantity: typeof v === 'number' ? v : 0,
                    })
                  }
                  disabled={row.removed}
                />
              </Table.Td>
              <Table.Td style={{ width: 100 }}>
                {row.total != null ? round2(row.total) : '—'}
              </Table.Td>
              <Table.Td align="right">
                <ActionIcon
                  variant="subtle"
                  color="red"
                  onClick={() => onRemove(idx)}
                  aria-label={t('review.row_remove')}
                >
                  ×
                </ActionIcon>
              </Table.Td>
            </Table.Tr>
          );
        })}
      </Table.Tbody>
    </Table>
  );
}

