import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useDisclosure } from '@mantine/hooks';
import {
  Alert,
  Badge,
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

import { normalizeError } from '../../../lib/errors';
import { round2 } from '../../../lib/format';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useDeleteFoodItem,
  useFoodItem,
  useItemHistory,
  type FoodItem,
  type FoodItemOrigin,
  type InventoryEvent,
  type InventoryEventType,
} from '../api';
import { RecordEventModal } from '../components/RecordEventModal';

// Acquisition is not stored in inventory_events — it's implied by the
// food_items row itself (see migration inventory_0004 which dropped the
// PURCHASED event type). The history view synthesizes a leading row
// from the origin tag so users can see when the item entered inventory
// and what it cost.
type DisplayBadge = InventoryEventType | FoodItemOrigin;

const BADGE_COLORS: Record<DisplayBadge, string> = {
  CONSUMED: 'blue',
  COOKED_INTO: 'grape',
  DISPOSED: 'red',
  OTHER: 'gray',
  PURCHASED: 'teal',
  PREPARED: 'grape',
  MANUAL: 'gray',
};

interface DisplayRow {
  key: string;
  badge: DisplayBadge;
  badgeLabel: string;
  quantity: number;
  occurredAt: string;
  related: string | null;
  cost: string | null;
}

export function InventoryItemHistoryPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('inventory');
  const navigate = useNavigate();
  const item = useFoodItem(id);
  const history = useItemHistory(id);
  const deleteItem = useDeleteFoodItem();
  const [recordOpen, record] = useDisclosure(false);
  const [deleteOpen, deleteModal] = useDisclosure(false);
  const [defaultType] = useState<InventoryEventType>('CONSUMED');

  const handleDelete = async () => {
    try {
      await deleteItem.mutateAsync(id);
      showSuccessToast(t('list.deleted'));
      navigate('/inventory');
    } catch (err) {
      showErrorToast(err);
    }
  };

  const rows: DisplayRow[] = [
    ...(item.data ? [acquisitionRow(item.data, t)] : []),
    ...(history.data ?? []).map((e) => eventRow(e, t)),
  ];

  const loading = item.isLoading || history.isLoading;
  const errored = item.isError || history.isError;
  const errorObj = item.error ?? history.error;

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md">
        <Group>
          <Button variant="subtle" component={Link} to="/inventory">
            ← {t('history.back')}
          </Button>
          <Title order={2}>{t('history.title')}</Title>
        </Group>
        <Group>
          <Button color="red" variant="light" onClick={deleteModal.open}>
            {t('list.delete')}
          </Button>
          <Button onClick={record.open}>{t('history.record')}</Button>
        </Group>
      </Group>

      {loading ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : errored ? (
        <Alert color="red">{normalizeError(errorObj).message}</Alert>
      ) : rows.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('history.empty')}
        </Text>
      ) : (
        <Stack gap="sm">
          <Table withTableBorder withRowBorders>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('history.event_type')}</Table.Th>
                <Table.Th>{t('history.quantity')}</Table.Th>
                <Table.Th>{t('history.cost')}</Table.Th>
                <Table.Th>{t('history.occurred_at')}</Table.Th>
                <Table.Th>{t('history.related')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((row) => (
                <Table.Tr key={row.key}>
                  <Table.Td>
                    <Badge variant="light" color={BADGE_COLORS[row.badge]}>
                      {row.badgeLabel}
                    </Badge>
                  </Table.Td>
                  <Table.Td>{round2(row.quantity)}</Table.Td>
                  <Table.Td>{row.cost ?? '—'}</Table.Td>
                  <Table.Td>{new Date(row.occurredAt).toLocaleString()}</Table.Td>
                  <Table.Td>{row.related ?? '—'}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Stack>
      )}

      <RecordEventModal
        opened={recordOpen}
        onClose={record.close}
        foodItemId={id}
        defaultEventType={defaultType}
      />
      <Modal
        opened={deleteOpen}
        onClose={deleteModal.close}
        title={t('list.delete_title')}
        centered
      >
        <Stack>
          <Text size="sm">{t('list.delete_confirm')}</Text>
          <Group justify="flex-end">
            <Button variant="subtle" onClick={deleteModal.close}>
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

function acquisitionRow(
  item: FoodItem,
  t: (key: string) => string,
): DisplayRow {
  const cost =
    item.cost != null
      ? `${round2(item.cost)} ${item.currency_code ?? ''}`.trim()
      : null;
  return {
    key: `acquired-${item.id}`,
    badge: item.origin,
    badgeLabel: t(`origin.${item.origin}`),
    quantity: item.initial_quantity,
    occurredAt: item.acquired_date,
    related: item.receipt_line_item ?? null,
    cost,
  };
}

function eventRow(
  event: InventoryEvent,
  t: (key: string) => string,
): DisplayRow {
  return {
    key: event.id,
    badge: event.event_type,
    badgeLabel: t(`events.${event.event_type}`),
    quantity: event.quantity_affected,
    occurredAt: event.occurred_at,
    related: event.related_entity_type
      ? `${event.related_entity_type}: ${event.related_entity_id?.slice(0, 8) ?? '—'}`
      : null,
    cost: null,
  };
}

