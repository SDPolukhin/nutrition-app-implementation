import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useDebouncedValue } from '@mantine/hooks';
import {
  Anchor,
  Badge,
  Button,
  Card,
  Container,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';

import { useSearchFoods, type FoodType } from '../api';

export function FoodSearchPage() {
  const { t } = useTranslation('food');
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [debounced] = useDebouncedValue(query, 250);

  const search = useSearchFoods(debounced, debounced.length > 0);
  const results = search.data ?? [];

  return (
    <Container size={960}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('search.title')}</Title>
        <Group>
          <Button variant="default" component={Link} to="/foods/barcode">
            {t('search.lookup_barcode')}
          </Button>
          <Button onClick={() => navigate('/foods/new')}>
            {t('search.create')}
          </Button>
        </Group>
      </Group>

      <Text c="dimmed" mb="lg">
        {t('search.subtitle')}
      </Text>

      <TextInput
        placeholder={t('search.placeholder')}
        value={query}
        onChange={(e) => setQuery(e.currentTarget.value)}
        rightSection={search.isFetching ? <Loader size="xs" /> : null}
        mb="lg"
        size="md"
      />

      {debounced.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('search.start_typing')}
        </Text>
      ) : results.length === 0 && !search.isFetching ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('search.empty')}
        </Text>
      ) : (
        <Stack gap="xs">
          <Text size="sm" c="dimmed">
            {t('search.results_count', { count: results.length })}
          </Text>
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
            {results.map((food) => (
              <FoodCard key={food.id} food={food} />
            ))}
          </SimpleGrid>
        </Stack>
      )}
    </Container>
  );
}

function FoodCard({ food }: { food: FoodType }) {
  const { t } = useTranslation('food');
  return (
    <Card
      withBorder
      padding="md"
      radius="md"
      component={Link}
      to={`/foods/${food.id}`}
      style={{ textDecoration: 'none', color: 'inherit' }}
    >
      <Group justify="space-between" mb="xs">
        <Text fw={600}>{food.name}</Text>
        <Badge
          variant="light"
          color={food.created_by_family_id ? 'teal' : 'gray'}
        >
          {food.created_by_family_id
            ? t('detail.scope_family')
            : t('detail.scope_global')}
        </Badge>
      </Group>
      <Group gap="md" mb="xs">
        <MacroChip label={t('nutrition.protein')} value={food.protein_per_100g} />
        <MacroChip label={t('nutrition.carbs')} value={food.carbs_per_100g} />
        <MacroChip label={t('nutrition.fat')} value={food.fat_per_100g} />
        <MacroChip
          label={t('nutrition.calories')}
          value={food.calories_per_100g}
          unit={t('nutrition.kcal_unit')}
        />
      </Group>
      {food.barcode && (
        <Anchor size="xs" c="dimmed" component="span">
          {food.barcode}
        </Anchor>
      )}
    </Card>
  );
}

function MacroChip({
  label,
  value,
  unit,
}: {
  label: string;
  value: number;
  unit?: string;
}) {
  const { t } = useTranslation('food');
  return (
    <Text size="xs" c="dimmed">
      <Text component="span" fw={600} c="default">
        {value}
      </Text>{' '}
      {unit ?? t('nutrition.grams_unit')} {label}
    </Text>
  );
}
