import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { useDisclosure } from '@mantine/hooks';
import { z } from 'zod';
import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Modal,
  Paper,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useAuthStore } from '../../../auth/store';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useAddFamilyMember,
  useChangeMemberRole,
  useFamily,
  useRemoveFamilyMember,
  useUpdateFamily,
} from '../api';

const CURRENCY_PATTERN = /^[A-Z]{3}$/;

export function FamilyDetailPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('user');
  const navigate = useNavigate();
  const currentUser = useAuthStore((s) => s.user);

  const familyQuery = useFamily(id);
  const [editOpen, edit] = useDisclosure(false);
  const [addOpen, add] = useDisclosure(false);

  if (familyQuery.isLoading) {
    return (
      <Center mih="40vh">
        <Loader />
      </Center>
    );
  }
  if (familyQuery.isError || !familyQuery.data) {
    return (
      <Container size={720}>
        <Alert color="red">{normalizeError(familyQuery.error).message}</Alert>
      </Container>
    );
  }

  const family = familyQuery.data;
  const myMembership = currentUser?.families.find((f) => f.family_id === id);
  const isAdmin = myMembership?.role === 'admin';

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md">
        <Group>
          <Button variant="subtle" onClick={() => navigate('/families')}>
            ← {t('actions.back', { ns: 'common' })}
          </Button>
          <Title order={2}>{family.name}</Title>
          <Badge color={family.is_personal ? 'gray' : 'teal'} variant="light">
            {family.is_personal
              ? t('families.personal_badge')
              : t('families.shared_badge')}
          </Badge>
        </Group>
        {isAdmin && <Button onClick={edit.open}>{t('family_detail.edit')}</Button>}
      </Group>

      <Paper withBorder p="lg" radius="md" mb="lg">
        <Stack gap="xs">
          <Group>
            <Text fw={500}>{t('families.currency')}:</Text>
            <Text>{family.currency_code}</Text>
          </Group>
        </Stack>
      </Paper>

      <Group justify="space-between" mb="sm">
        <Title order={4}>{t('family_detail.members_section')}</Title>
        {isAdmin && !family.is_personal && (
          <Button size="sm" onClick={add.open}>
            {t('family_detail.add_member')}
          </Button>
        )}
      </Group>

      <MemberTable
        familyId={id}
        members={family.members}
        currentUserId={currentUser?.id ?? null}
        isAdmin={isAdmin}
        isPersonal={family.is_personal}
      />

      <EditFamilyModal
        opened={editOpen}
        onClose={edit.close}
        familyId={id}
        initial={{ name: family.name, currency_code: family.currency_code }}
      />
      <AddMemberModal
        opened={addOpen}
        onClose={add.close}
        familyId={id}
      />
    </Container>
  );
}

function MemberTable({
  familyId,
  members,
  currentUserId,
  isAdmin,
  isPersonal,
}: {
  familyId: string;
  members: Array<{ user_id: string; name: string; role: 'admin' | 'member' }>;
  currentUserId: string | null;
  isAdmin: boolean;
  isPersonal: boolean;
}) {
  const { t } = useTranslation('user');
  const change = useChangeMemberRole(familyId);
  const remove = useRemoveFamilyMember(familyId);

  const adminCount = members.filter((m) => m.role === 'admin').length;

  const onChangeRole = async (userId: string, role: 'admin' | 'member') => {
    try {
      await change.mutateAsync({ userId, role });
      showSuccessToast(t('family_detail.member_role_changed'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  const onRemove = async (userId: string, name: string) => {
    if (!window.confirm(t('family_detail.remove_member_confirm', { name }))) return;
    try {
      await remove.mutateAsync(userId);
      showSuccessToast(t('family_detail.member_removed'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  return (
    <Table withTableBorder withRowBorders>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>{t('profile.name')}</Table.Th>
          <Table.Th>{t('families.role')}</Table.Th>
          {isAdmin && <Table.Th />}
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {members.map((m) => {
          const isMe = m.user_id === currentUserId;
          const isLastAdmin = m.role === 'admin' && adminCount <= 1;
          return (
            <Table.Tr key={m.user_id}>
              <Table.Td>
                {m.name}
                {isMe && (
                  <Text component="span" c="dimmed" ml="xs">
                    {t('family_detail.you_label')}
                  </Text>
                )}
              </Table.Td>
              <Table.Td>
                {isAdmin && !isPersonal ? (
                  <Select
                    value={m.role}
                    data={[
                      { value: 'admin', label: t('families.role_admin') },
                      { value: 'member', label: t('families.role_member') },
                    ]}
                    onChange={(value) => {
                      if (value && value !== m.role) {
                        void onChangeRole(m.user_id, value as 'admin' | 'member');
                      }
                    }}
                    disabled={isLastAdmin && m.role === 'admin'}
                    size="xs"
                    w={140}
                    allowDeselect={false}
                    checkIconPosition="right"
                  />
                ) : m.role === 'admin' ? (
                  t('families.role_admin')
                ) : (
                  t('families.role_member')
                )}
              </Table.Td>
              {isAdmin && (
                <Table.Td align="right">
                  {!isPersonal && (
                    <ActionIcon
                      color="red"
                      variant="subtle"
                      disabled={isLastAdmin}
                      onClick={() => void onRemove(m.user_id, m.name)}
                      aria-label={t('family_detail.remove_member')}
                    >
                      ×
                    </ActionIcon>
                  )}
                </Table.Td>
              )}
            </Table.Tr>
          );
        })}
      </Table.Tbody>
    </Table>
  );
}

function EditFamilyModal({
  opened,
  onClose,
  familyId,
  initial,
}: {
  opened: boolean;
  onClose: () => void;
  familyId: string;
  initial: { name: string; currency_code: string };
}) {
  const { t } = useTranslation('user');
  const update = useUpdateFamily(familyId);
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    name: z.string().min(1, t('validation.name_required')),
    currency_code: z
      .string()
      .regex(CURRENCY_PATTERN, t('validation.currency_invalid')),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: initial,
    validate: zodResolver(schema),
  });

  useEffect(() => {
    form.setInitialValues(initial);
    form.setValues(initial);
    form.resetDirty();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial.name, initial.currency_code, opened]);

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await update.mutateAsync(values);
      showSuccessToast(t('families.saved'));
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal opened={opened} onClose={onClose} title={t('family_detail.edit_title')}>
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
            maxLength={3}
            required
            {...form.getInputProps('currency_code')}
            onChange={(e) =>
              form.setFieldValue('currency_code', e.currentTarget.value.toUpperCase())
            }
          />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={onClose}>
              {t('actions.cancel', { ns: 'common' })}
            </Button>
            <Button type="submit" loading={submitting} disabled={!form.isDirty()}>
              {t('actions.save', { ns: 'common' })}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function AddMemberModal({
  opened,
  onClose,
  familyId,
}: {
  opened: boolean;
  onClose: () => void;
  familyId: string;
}) {
  const { t } = useTranslation('user');
  const add = useAddFamilyMember(familyId);
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    email: z
      .string()
      .min(1, t('validation.email_required'))
      .email(t('validation.email_invalid')),
    role: z.enum(['admin', 'member']),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: { email: '', role: 'member' },
    validate: zodResolver(schema),
  });

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      await add.mutateAsync(values);
      showSuccessToast(t('family_detail.member_added'));
      form.reset();
      onClose();
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal opened={opened} onClose={onClose} title={t('family_detail.add_member_title')}>
      <form onSubmit={onSubmit}>
        <Stack>
          <TextInput
            label={t('family_detail.member_email')}
            description={t('family_detail.member_email_hint')}
            required
            {...form.getInputProps('email')}
          />
          <Select
            label={t('families.role')}
            data={[
              { value: 'admin', label: t('families.role_admin') },
              { value: 'member', label: t('families.role_member') },
            ]}
            allowDeselect={false}
            checkIconPosition="right"
            {...form.getInputProps('role')}
          />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={onClose}>
              {t('actions.cancel', { ns: 'common' })}
            </Button>
            <Button type="submit" loading={submitting}>
              {t('family_detail.add_member')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
