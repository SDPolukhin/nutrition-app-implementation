import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Anchor,
  Button,
  Group,
  Modal,
  NumberInput,
  Select,
  Stack,
  Text,
} from '@mantine/core';
import { round2 } from '../../../lib/format';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useFoodItem,
  useRecordEvent,
  type InventoryEventType,
} from '../api';

const EVENT_TYPES: InventoryEventType[] = [
  'CONSUMED',
  'DISPOSED',
  'OTHER',
];

interface RecordEventModalProps {
  opened: boolean;
  onClose: () => void;
  foodItemId: string | null;
  defaultEventType?: InventoryEventType;
}

export function RecordEventModal({
  opened,
  onClose,
  foodItemId,
  defaultEventType = 'CONSUMED',
}: RecordEventModalProps) {
  const { t } = useTranslation('inventory');
  const record = useRecordEvent();
  const item = useFoodItem(foodItemId ?? undefined);
  const [submitting, setSubmitting] = useState(false);

  const unit = item.data?.unit ?? null;
  const remaining = item.data?.remaining_quantity ?? null;
  const unitLabel = unit ? t(`units.${unit}`) : '';

  const schema = z.object({
    event_type: z.enum(['CONSUMED', 'DISPOSED', 'OTHER']),
    quantity_affected: z.number().gt(0, t('validation.quantity_positive')),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: {
      event_type: defaultEventType as 'CONSUMED' | 'DISPOSED' | 'OTHER',
      quantity_affected: 0,
    },
    validate: zodResolver(schema),
  });

  // Reset on each open so a previous submission's values don't bleed in.
  useEffect(() => {
    if (opened) {
      form.setValues({
        event_type: defaultEventType as 'CONSUMED' | 'DISPOSED' | 'OTHER',
        quantity_affected: 0,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [opened, defaultEventType]);

  if (!foodItemId) return null;

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await record.mutateAsync({
        food_item_id: foodItemId,
        event_type: values.event_type,
        quantity_affected: values.quantity_affected,
      });
      showSuccessToast(t('record.recorded'));
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal opened={opened} onClose={onClose} title={t('record.title')}>
      <form onSubmit={onSubmit}>
        <Stack>
          <Select
            label={t('record.event_type')}
            data={EVENT_TYPES.map((e) => ({
              value: e,
              label: t(`events.${e}`),
            }))}
            allowDeselect={false}
            checkIconPosition="right"
            {...form.getInputProps('event_type')}
          />
          <Stack gap={4}>
            <NumberInput
              label={
                unitLabel
                  ? t('record.quantity_with_unit', { unit: unitLabel })
                  : t('record.quantity')
              }
              min={0}
              decimalScale={2}
              required
              suffix={unitLabel ? ` ${unitLabel}` : undefined}
              {...form.getInputProps('quantity_affected')}
            />
            {remaining != null && (
              <Group gap="xs" justify="space-between">
                <Text size="xs" c="dimmed">
                  {t('record.remaining', {
                    quantity: round2(remaining),
                    unit: unitLabel,
                  })}
                </Text>
                <Anchor
                  size="xs"
                  onClick={() =>
                    form.setFieldValue('quantity_affected', remaining)
                  }
                >
                  {t('record.use_all')}
                </Anchor>
              </Group>
            )}
          </Stack>
          <Group justify="flex-end">
            <Button variant="subtle" onClick={onClose}>
              {t('actions.cancel', { ns: 'common' })}
            </Button>
            <Button type="submit" loading={submitting}>
              {t('record.submit')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

