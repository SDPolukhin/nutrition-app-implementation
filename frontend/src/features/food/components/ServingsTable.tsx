import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { useDisclosure } from '@mantine/hooks';
import { z } from 'zod';
import {
  ActionIcon,
  Button,
  Center,
  Checkbox,
  Group,
  Loader,
  Modal,
  NumberInput,
  Select,
  Stack,
  Table,
  Text,
} from '@mantine/core';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useAddServing,
  useDeleteServing,
  useServings,
  type ServingLabel,
} from '../api';

const SERVING_LABELS: ServingLabel[] = ['cup', 'tablespoon', 'teaspoon', 'serving'];

export function ServingsTable({ foodId }: { foodId: string }) {
  const { t } = useTranslation('food');
  const servings = useServings(foodId);
  const remove = useDeleteServing(foodId);
  const [addOpen, add] = useDisclosure(false);

  const onRemove = async (servingId: string) => {
    if (!window.confirm(t('servings.remove_confirm'))) return;
    try {
      await remove.mutateAsync(servingId);
      showSuccessToast(t('servings.removed'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  if (servings.isLoading) {
    return (
      <Center mih="10vh">
        <Loader size="sm" />
      </Center>
    );
  }
  const rows = servings.data ?? [];

  return (
    <Stack>
      <Group justify="flex-end">
        <Button size="sm" onClick={add.open}>
          {t('servings.add')}
        </Button>
      </Group>
      {rows.length === 0 ? (
        <Text c="dimmed" ta="center" py="md">
          {t('servings.empty')}
        </Text>
      ) : (
        <Table withTableBorder withRowBorders>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('servings.label_col')}</Table.Th>
              <Table.Th>{t('servings.grams_col')}</Table.Th>
              <Table.Th>{t('servings.default_col')}</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((s) => (
              <Table.Tr key={s.id}>
                <Table.Td>{t(`servings.labels.${s.label}`)}</Table.Td>
                <Table.Td>
                  {s.grams} {t('nutrition.grams_unit')}
                </Table.Td>
                <Table.Td>
                  {s.is_default ? t('servings.default_yes') : t('servings.default_no')}
                </Table.Td>
                <Table.Td align="right">
                  <ActionIcon
                    variant="subtle"
                    color="red"
                    onClick={() => void onRemove(s.id)}
                    aria-label={t('servings.remove')}
                  >
                    ×
                  </ActionIcon>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
      <AddServingModal opened={addOpen} onClose={add.close} foodId={foodId} />
    </Stack>
  );
}

function AddServingModal({
  opened,
  onClose,
  foodId,
}: {
  opened: boolean;
  onClose: () => void;
  foodId: string;
}) {
  const { t } = useTranslation('food');
  const addServing = useAddServing(foodId);
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    label: z.enum(['cup', 'tablespoon', 'teaspoon', 'serving']),
    grams: z.number().gt(0, t('validation.grams_required')).max(5000),
    is_default: z.boolean(),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: { label: 'serving', grams: 100, is_default: false },
    validate: zodResolver(schema),
  });

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await addServing.mutateAsync(values);
      showSuccessToast(t('servings.added'));
      form.reset();
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal opened={opened} onClose={onClose} title={t('servings.add_title')}>
      <form onSubmit={onSubmit}>
        <Stack>
          <Select
            label={t('servings.label_col')}
            data={SERVING_LABELS.map((l) => ({
              value: l,
              label: t(`servings.labels.${l}`),
            }))}
            allowDeselect={false}
            checkIconPosition="right"
            {...form.getInputProps('label')}
          />
          <NumberInput
            label={t('servings.grams_col')}
            min={0}
            max={5000}
            decimalScale={1}
            required
            {...form.getInputProps('grams')}
          />
          <Checkbox
            label={t('servings.default_col') || t('servings.default_yes')}
            {...form.getInputProps('is_default', { type: 'checkbox' })}
          />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={onClose}>
              {t('actions.cancel', { ns: 'common' })}
            </Button>
            <Button type="submit" loading={submitting}>
              {t('actions.create', { ns: 'common' })}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
