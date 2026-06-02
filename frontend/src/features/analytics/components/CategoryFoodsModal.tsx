import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Anchor,
  Badge,
  Center,
  Loader,
  Modal,
  Table,
  Text,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import { round1, round2 } from '../../../lib/format';
import { useCategoryFoods, type BreakdownMode } from '../api';

interface CategoryFoodsModalProps {
  opened: boolean;
  onClose: () => void;
  // Real category id, or null for the uncategorized bucket.
  categoryId: string | null;
  categoryName: string;
  start: string;
  end: string;
  // Mirrors the donut's mode so the list shown to the user matches
  // what they were looking at — switching the toggle while the modal
  // is open immediately reflows the food list.
  breakdownMode: BreakdownMode;
}

// Modal popped open from a legend "info" button on the category
// breakdown card. Lists the foods driving the slice — each row links
// to the food detail page where the user can (re)assign a category.
// The uncategorized case is the headline use: tracking down what still
// needs to be categorized to make the analytics more meaningful.
export function CategoryFoodsModal({
  opened,
  onClose,
  categoryId,
  categoryName,
  start,
  end,
  breakdownMode,
}: CategoryFoodsModalProps) {
  const { t } = useTranslation('analytics');
  const foods = useCategoryFoods(categoryId, start, end, opened, breakdownMode);

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={t('category_breakdown.info.title', { name: categoryName })}
      size="lg"
    >
      {foods.isLoading ? (
        <Center mih={120}>
          <Loader size="sm" />
        </Center>
      ) : foods.isError ? (
        <Alert color="red">{normalizeError(foods.error).message}</Alert>
      ) : !foods.data || foods.data.foods.length === 0 ? (
        <Text c="dimmed" ta="center" py="md">
          {t('category_breakdown.info.empty')}
        </Text>
      ) : (
        <>
          <Text size="sm" c="dimmed" mb="sm">
            {categoryId == null
              ? t('category_breakdown.info.hint_uncategorized')
              : t('category_breakdown.info.hint_categorized')}
          </Text>
          <Table verticalSpacing="xs" fz="sm" striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('category_breakdown.info.col_food')}</Table.Th>
                <Table.Th ta="right">
                  {t('category_breakdown.info.col_cost')}
                </Table.Th>
                <Table.Th ta="right">
                  {t('category_breakdown.info.col_protein')}
                </Table.Th>
                <Table.Th ta="right">
                  {t('category_breakdown.info.col_carbs')}
                </Table.Th>
                <Table.Th ta="right">
                  {t('category_breakdown.info.col_fat')}
                </Table.Th>
                <Table.Th ta="right">
                  {t('category_breakdown.info.col_meals')}
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {foods.data.foods.map((f) => (
                <Table.Tr key={f.food_type_id}>
                  <Table.Td>
                    <Anchor
                      component={Link}
                      to={`/foods/${f.food_type_id}`}
                      onClick={onClose}
                      size="sm"
                    >
                      {f.food_name}
                    </Anchor>
                  </Table.Td>
                  <Table.Td ta="right">{round2(f.total_cost)}</Table.Td>
                  <Table.Td ta="right">{round1(f.total_protein)}</Table.Td>
                  <Table.Td ta="right">{round1(f.total_carbs)}</Table.Td>
                  <Table.Td ta="right">{round1(f.total_fat)}</Table.Td>
                  <Table.Td ta="right">
                    <Badge variant="light" size="sm">
                      {f.meal_count}
                    </Badge>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </>
      )}
    </Modal>
  );
}
