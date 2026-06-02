import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Group, Modal, Stack } from '@mantine/core';

import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useAddInventoryItems } from '../api';
import {
  PurchaseEntryForm,
  emptyPurchaseDraft,
  isPurchaseDraftReady,
  type PurchaseDraft,
} from './PurchaseEntryForm';

export function AddItemModal({
  opened,
  onClose,
}: {
  opened: boolean;
  onClose: () => void;
}) {
  const { t } = useTranslation('inventory');
  const add = useAddInventoryItems();
  const [submitting, setSubmitting] = useState(false);
  const [draft, setDraft] = useState<PurchaseDraft>(() => emptyPurchaseDraft());

  const reset = () => setDraft(emptyPurchaseDraft());

  const onSubmit = async () => {
    if (!isPurchaseDraftReady(draft)) return;
    setSubmitting(true);
    try {
      await add.mutateAsync([
        {
          food_type_id: draft.food!.id,
          acquired_date: draft.acquired_date,
          initial_quantity: draft.initial_quantity,
          unit: draft.unit,
          ...(draft.cost != null
            ? { cost: draft.cost }
            : {}),
          ...(draft.currency_code
            ? { currency_code: draft.currency_code }
            : {}),
          ...(draft.receipt_line_item
            ? { receipt_line_item: draft.receipt_line_item }
            : {}),
        },
      ]);
      showSuccessToast(t('add.added'));
      reset();
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal opened={opened} onClose={onClose} title={t('add.title')} size="lg">
      <Stack>
        <PurchaseEntryForm value={draft} onChange={setDraft} />
        <Group justify="flex-end">
          <Button variant="subtle" onClick={onClose}>
            {t('actions.cancel', { ns: 'common' })}
          </Button>
          <Button
            onClick={() => void onSubmit()}
            loading={submitting}
            disabled={!isPurchaseDraftReady(draft)}
          >
            {t('add.submit')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}
