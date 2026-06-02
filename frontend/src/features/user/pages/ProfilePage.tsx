import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Button,
  Container,
  Group,
  Paper,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useAuthStore } from '../../../auth/store';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useUpdateProfile } from '../api';

const RECEIPT_LANGUAGE_PATTERN = /^[a-z0-9_+]{1,16}$/;

export function ProfilePage() {
  const { t } = useTranslation('user');
  const user = useAuthStore((s) => s.user);
  const update = useUpdateProfile();

  const schema = z.object({
    name: z.string().min(1, t('validation.name_required')),
    default_family_id: z.string().min(1),
    receipt_language: z
      .string()
      .regex(RECEIPT_LANGUAGE_PATTERN, t('validation.language_invalid')),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: {
      name: '',
      default_family_id: '',
      receipt_language: '',
    },
    validate: zodResolver(schema),
  });

  // Hydrate form once user is loaded; setValues without dirtying the form
  // so the Save button only enables on real edits.
  useEffect(() => {
    if (!user) return;
    form.setInitialValues({
      name: user.name,
      default_family_id: user.default_family_id,
      receipt_language: user.receipt_language,
    });
    form.setValues({
      name: user.name,
      default_family_id: user.default_family_id,
      receipt_language: user.receipt_language,
    });
    form.resetDirty();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  if (!user) return null;

  const familyOptions = user.families.map((f) => ({
    value: f.family_id,
    label: f.is_personal ? `${f.name} (${t('families.personal_badge')})` : f.name,
  }));

  const onSubmit = form.onSubmit(async (values) => {
    try {
      await update.mutateAsync(values);
      showSuccessToast(t('profile.saved'));
      form.resetDirty();
    } catch (err) {
      showErrorToast(err);
    }
  });

  return (
    <Container size={560}>
      <Title order={2} mb="md">
        {t('profile.title')}
      </Title>
      <Paper withBorder p="lg" radius="md">
        <form onSubmit={onSubmit}>
          <Stack>
            <TextInput
              label={t('profile.email')}
              value={user.email}
              readOnly
              variant="filled"
            />
            <TextInput
              label={t('profile.name')}
              required
              {...form.getInputProps('name')}
            />
            <Select
              label={t('profile.default_family')}
              data={familyOptions}
              allowDeselect={false}
              checkIconPosition="right"
              {...form.getInputProps('default_family_id')}
            />
            <TextInput
              label={t('profile.receipt_language')}
              description={t('profile.receipt_language_hint')}
              required
              {...form.getInputProps('receipt_language')}
            />
            <Group justify="flex-end">
              <Button
                type="submit"
                loading={update.isPending}
                disabled={!form.isDirty()}
              >
                {t('profile.save')}
              </Button>
            </Group>
          </Stack>
        </form>
        <Text size="xs" c="dimmed" mt="md">
          {user.id}
        </Text>
      </Paper>
    </Container>
  );
}
