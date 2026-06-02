import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { useDisclosure } from '@mantine/hooks';
import { z } from 'zod';
import {
  Anchor,
  Badge,
  Button,
  Card,
  Container,
  Group,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useAuthStore } from '../../../auth/store';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useCreateFamily } from '../api';

const CURRENCY_PATTERN = /^[A-Z]{3}$/;

export function FamiliesListPage() {
  const { t } = useTranslation('user');
  const families = useAuthStore((s) => s.user?.families ?? []);
  const [modalOpen, modal] = useDisclosure(false);

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('families.title')}</Title>
        <Button onClick={modal.open}>{t('families.create')}</Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('families.subtitle')}
      </Text>
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
        {families.map((f) => (
          <Card key={f.family_id} withBorder padding="lg" radius="md">
            <Group justify="space-between" mb="xs">
              <Text fw={600}>{f.name}</Text>
              <Badge color={f.is_personal ? 'gray' : 'teal'} variant="light">
                {f.is_personal
                  ? t('families.personal_badge')
                  : t('families.shared_badge')}
              </Badge>
            </Group>
            <Text size="sm" c="dimmed" mb="md">
              {t('families.role')}:{' '}
              {f.role === 'admin'
                ? t('families.role_admin')
                : t('families.role_member')}
            </Text>
            <Anchor component={Link} to={`/families/${f.family_id}`} size="sm">
              {t('families.details')}
            </Anchor>
          </Card>
        ))}
      </SimpleGrid>

      <CreateFamilyModal opened={modalOpen} onClose={modal.close} />
    </Container>
  );
}

function CreateFamilyModal({
  opened,
  onClose,
}: {
  opened: boolean;
  onClose: () => void;
}) {
  const { t } = useTranslation('user');
  const create = useCreateFamily();
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    name: z.string().min(1, t('validation.name_required')),
    currency_code: z
      .string()
      .regex(CURRENCY_PATTERN, t('validation.currency_invalid'))
      .or(z.literal(''))
      .optional(),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: { name: '', currency_code: '' },
    validate: zodResolver(schema),
  });

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await create.mutateAsync({
        name: values.name,
        ...(values.currency_code ? { currency_code: values.currency_code } : {}),
      });
      showSuccessToast(t('families.created'));
      form.reset();
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal opened={opened} onClose={onClose} title={t('families.create_title')}>
      <form onSubmit={onSubmit}>
        <Stack>
          <TextInput
            label={t('families.name')}
            required
            {...form.getInputProps('name')}
          />
          <TextInput
            label={t('families.currency')}
            description={t('families.currency_hint')}
            placeholder="USD"
            maxLength={3}
            {...form.getInputProps('currency_code')}
            onChange={(e) =>
              form.setFieldValue('currency_code', e.currentTarget.value.toUpperCase())
            }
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
