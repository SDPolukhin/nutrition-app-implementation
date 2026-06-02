import { Link, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Stack,
  Title,
  Text,
  Card,
} from '@mantine/core';

import { FoodName } from '../../food/components/FoodName';
import { normalizeError } from '../../../lib/errors';
import { useCategories, useCategoryFoods } from '../api';

function findInForest(
  forest: { id: string; name: string; children: typeof forest }[],
  id: string,
): { name: string } | null {
  for (const node of forest) {
    if (node.id === id) return node;
    const inner = findInForest(node.children, id);
    if (inner) return inner;
  }
  return null;
}

export function CategoryDetailPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('categories');
  const tree = useCategories();
  const foods = useCategoryFoods(id);

  const category = tree.data ? findInForest(tree.data, id) : null;

  return (
    <Container size={760}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to="/categories">
          ← {t('detail.back')}
        </Button>
        <Title order={2}>{category?.name ?? '—'}</Title>
      </Group>

      <Title order={4} mb="sm">
        {t('detail.foods_section')}
      </Title>

      {foods.isLoading ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : foods.isError ? (
        <Alert color="red">{normalizeError(foods.error).message}</Alert>
      ) : foods.data && foods.data.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('detail.empty')}
        </Text>
      ) : (
        <Stack gap="xs">
          {(foods.data ?? []).map((foodTypeId) => (
            <Card key={foodTypeId} withBorder radius="md" padding="sm">
              <FoodName foodTypeId={foodTypeId} asLink />
            </Card>
          ))}
        </Stack>
      )}
    </Container>
  );
}
