import { useTranslation } from 'react-i18next';
import {
  Alert,
  Group,
  Loader,
  Paper,
  Stack,
  Text,
  Title,
} from '@mantine/core';

import { useCategories } from '../../category/api';
import type { RecipeViolation, ValidateResponseBody } from '../api';

interface ValidationPanelProps {
  data: ValidateResponseBody | undefined;
  isFetching: boolean;
  hasIngredients: boolean;
}

export function ValidationPanel({
  data,
  isFetching,
  hasIngredients,
}: ValidationPanelProps) {
  const { t } = useTranslation('recipe');
  const categories = useCategories();

  const nameOf = (categoryId: string): string => {
    const find = (forest: { id: string; name: string; children: typeof forest }[]): string | null => {
      for (const node of forest) {
        if (node.id === categoryId) return node.name;
        const inner = find(node.children);
        if (inner) return inner;
      }
      return null;
    };
    return find(categories.data ?? []) ?? categoryId.slice(0, 8);
  };

  return (
    <Paper withBorder p="md" radius="md">
      <Group justify="space-between" mb="sm">
        <Title order={5}>{t('validation.panel_title')}</Title>
        {isFetching && <Loader size="xs" />}
      </Group>
      {!hasIngredients ? (
        <Text size="sm" c="dimmed">
          {t('validation.no_ingredients')}
        </Text>
      ) : !data ? (
        <Text size="sm" c="dimmed">
          {t('validation.running')}
        </Text>
      ) : data.valid ? (
        <Alert color="teal">{t('validation.valid')}</Alert>
      ) : (
        <Stack gap="xs">
          {data.violations.map((v) => (
            <ViolationRow key={v.category_id} violation={v} name={nameOf(v.category_id)} />
          ))}
        </Stack>
      )}
    </Paper>
  );
}

function ViolationRow({
  violation: v,
  name,
}: {
  violation: RecipeViolation;
  name: string;
}) {
  const { t } = useTranslation('recipe');
  const actual = Math.round(v.actual_fraction * 100);
  let message: string;
  if (v.is_required_missing) {
    message = t('validation.violation_required_missing');
  } else if (v.min_fraction != null && v.actual_fraction < v.min_fraction) {
    message = t('validation.violation_too_low', {
      min: Math.round(v.min_fraction * 100),
      actual,
    });
  } else if (v.max_fraction != null && v.actual_fraction > v.max_fraction) {
    message = t('validation.violation_too_high', {
      max: Math.round(v.max_fraction * 100),
      actual,
    });
  } else {
    message = `${actual}%`;
  }

  return (
    <Alert color="red" variant="light">
      <Group justify="space-between">
        <Text fw={500}>{name}</Text>
        <Text size="sm">{message}</Text>
      </Group>
    </Alert>
  );
}
