import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useDisclosure } from '@mantine/hooks';
import {
  Alert,
  Anchor,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Modal,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';

import { FoodName } from '../../food/components/FoodName';
import { normalizeError } from '../../../lib/errors';
import { round2 } from '../../../lib/format';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useDeleteFoodItem, useInventory } from '../api';
import { AddItemModal } from '../components/AddItemModal';
import { RecordEventModal } from '../components/RecordEventModal';

export function InventoryListPage() {
  const { t } = useTranslation('inventory');
  const inventory = useInventory();
  const deleteItem = useDeleteFoodItem();
  const [addOpen, add] = useDisclosure(false);
  const [recordTarget, setRecordTarget] = useState<{
    foodItemId: string;
    eventType: 'CONSUMED' | 'DISPOSED';
  } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await deleteItem.mutateAsync(deleteTarget);
      showSuccessToast(t('list.deleted'));
      setDeleteTarget(null);
    } catch (err) {
      showErrorToast(err);
    }
  };

  return (
    <Container size={960}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('list.title')}</Title>
        <Group>
          <Button variant="default" component={Link} to="/receipts">
            {t('list.scan_receipt')}
          </Button>
          <Button onClick={add.open}>{t('list.add')}</Button>
        </Group>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('list.subtitle')}
      </Text>

      {inventory.isLoading ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : inventory.isError ? (
        <Alert color="red">{normalizeError(inventory.error).message}</Alert>
      ) : inventory.data && inventory.data.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('list.empty')}
        </Text>
      ) : (
        <Table withTableBorder withRowBorders striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('add.food')}</Table.Th>
              <Table.Th>{t('list.remaining_col')}</Table.Th>
              <Table.Th>{t('list.acquired_col')}</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {(inventory.data ?? []).map((row) => (
              <Table.Tr key={row.food_item_id}>
                <Table.Td>
                  <FoodName foodTypeId={row.food_type_id} asLink />
                </Table.Td>
                <Table.Td>
                  {round2(row.remaining_quantity)} {t(`units.${row.unit}`)}
                </Table.Td>
                <Table.Td>{new Date(row.acquired_date).toLocaleDateString()}</Table.Td>
                <Table.Td align="right">
                  <Stack gap={4} align="flex-end">
                    <Group gap="xs">
                      <Anchor
                        size="sm"
                        onClick={() =>
                          setRecordTarget({
                            foodItemId: row.food_item_id,
                            eventType: 'CONSUMED',
                          })
                        }
                      >
                        {t('list.consume')}
                      </Anchor>
                      <Anchor
                        size="sm"
                        c="red"
                        onClick={() =>
                          setRecordTarget({
                            foodItemId: row.food_item_id,
                            eventType: 'DISPOSED',
                          })
                        }
                      >
                        {t('list.dispose')}
                      </Anchor>
                      <Anchor
                        size="sm"
                        component={Link}
                        to={`/inventory/${row.food_item_id}`}
                      >
                        {t('list.history_link')}
                      </Anchor>
                      <Anchor
                        size="sm"
                        c="red"
                        onClick={() => setDeleteTarget(row.food_item_id)}
                      >
                        {t('list.delete')}
                      </Anchor>
                    </Group>
                  </Stack>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}

      <AddItemModal opened={addOpen} onClose={add.close} />
      <RecordEventModal
        opened={recordTarget !== null}
        onClose={() => setRecordTarget(null)}
        foodItemId={recordTarget?.foodItemId ?? null}
        defaultEventType={recordTarget?.eventType}
      />
      <Modal
        opened={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        title={t('list.delete_title')}
        centered
      >
        <Stack>
          <Text size="sm">{t('list.delete_confirm')}</Text>
          <Group justify="flex-end">
            <Button variant="subtle" onClick={() => setDeleteTarget(null)}>
              {t('list.delete_cancel')}
            </Button>
            <Button
              color="red"
              loading={deleteItem.isPending}
              onClick={handleDelete}
            >
              {t('list.delete')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Container>
  );
}

