import { useState } from 'react';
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
  Code,
  Container,
  CopyButton,
  Group,
  Loader,
  Modal,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useInvites, useMintInvite, useRevokeInvite } from '../api';

type StatusFilter = 'all' | 'unconsumed' | 'consumed' | 'expired';

interface InviteRow {
  id: string;
  bound_email: string | null;
  expires_at: string | null;
  consumed_at: string | null;
  consumed_by: string | null;
  created_by: string;
  created_at: string;
}

interface MintedInvite extends InviteRow {
  token: string;
}

export function AdminInvitesPage() {
  const { t } = useTranslation('user');
  const [filter, setFilter] = useState<StatusFilter>('all');
  const [mintOpen, mint] = useDisclosure(false);
  const [minted, setMinted] = useState<MintedInvite | null>(null);

  const invitesQuery = useInvites(filter);
  const revoke = useRevokeInvite();

  const onRevoke = async (id: string) => {
    if (!window.confirm(t('invites.revoke_confirm'))) return;
    try {
      await revoke.mutateAsync(id);
      showSuccessToast(t('invites.revoked'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  return (
    <Container size={960}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('invites.title')}</Title>
        <Button onClick={mint.open}>{t('invites.mint')}</Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('invites.subtitle')}
      </Text>

      <Group mb="md">
        <Select
          label={t('invites.filter_label')}
          data={[
            { value: 'all', label: t('invites.filter.all') },
            { value: 'unconsumed', label: t('invites.filter.unconsumed') },
            { value: 'consumed', label: t('invites.filter.consumed') },
            { value: 'expired', label: t('invites.filter.expired') },
          ]}
          value={filter}
          onChange={(v) => v && setFilter(v as StatusFilter)}
          allowDeselect={false}
          checkIconPosition="right"
          w={220}
        />
      </Group>

      {invitesQuery.isLoading ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : invitesQuery.isError ? (
        <Alert color="red">{normalizeError(invitesQuery.error).message}</Alert>
      ) : (
        <InviteTable
          invites={invitesQuery.data?.invites ?? []}
          onRevoke={onRevoke}
        />
      )}

      <MintInviteModal
        opened={mintOpen}
        onClose={mint.close}
        onMinted={(invite) => {
          mint.close();
          setMinted(invite);
        }}
      />
      <MintedInviteModal
        invite={minted}
        onClose={() => setMinted(null)}
      />
    </Container>
  );
}

function InviteTable({
  invites,
  onRevoke,
}: {
  invites: InviteRow[];
  onRevoke: (id: string) => void | Promise<void>;
}) {
  const { t } = useTranslation('user');

  if (invites.length === 0) {
    return (
      <Text c="dimmed" ta="center" py="xl">
        {t('invites.table.empty')}
      </Text>
    );
  }

  const formatDate = (iso: string | null) => {
    if (!iso) return null;
    return new Date(iso).toLocaleString();
  };

  const statusFor = (inv: InviteRow): {
    key: 'unconsumed' | 'consumed' | 'expired';
    color: string;
  } => {
    if (inv.consumed_at) return { key: 'consumed', color: 'gray' };
    if (inv.expires_at && new Date(inv.expires_at).getTime() < Date.now()) {
      return { key: 'expired', color: 'orange' };
    }
    return { key: 'unconsumed', color: 'teal' };
  };

  return (
    <Table withTableBorder withRowBorders striped>
      <Table.Thead>
        <Table.Tr>
          <Table.Th>{t('invites.table.status')}</Table.Th>
          <Table.Th>{t('invites.table.bound_email')}</Table.Th>
          <Table.Th>{t('invites.table.expires_at')}</Table.Th>
          <Table.Th>{t('invites.table.created_at')}</Table.Th>
          <Table.Th>{t('invites.table.consumed')}</Table.Th>
          <Table.Th />
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {invites.map((inv) => {
          const status = statusFor(inv);
          return (
            <Table.Tr key={inv.id}>
              <Table.Td>
                <Badge color={status.color} variant="light">
                  {t(`invites.status.${status.key}`)}
                </Badge>
              </Table.Td>
              <Table.Td>
                {inv.bound_email ?? (
                  <Text c="dimmed" component="span">
                    {t('invites.table.any_email')}
                  </Text>
                )}
              </Table.Td>
              <Table.Td>
                {formatDate(inv.expires_at) ?? (
                  <Text c="dimmed" component="span">
                    {t('invites.table.no_expiry')}
                  </Text>
                )}
              </Table.Td>
              <Table.Td>{formatDate(inv.created_at)}</Table.Td>
              <Table.Td>{formatDate(inv.consumed_at) ?? '—'}</Table.Td>
              <Table.Td align="right">
                {status.key === 'unconsumed' && (
                  <ActionIcon
                    color="red"
                    variant="subtle"
                    onClick={() => void onRevoke(inv.id)}
                    aria-label={t('invites.revoke')}
                  >
                    ×
                  </ActionIcon>
                )}
              </Table.Td>
            </Table.Tr>
          );
        })}
      </Table.Tbody>
    </Table>
  );
}

function MintInviteModal({
  opened,
  onClose,
  onMinted,
}: {
  opened: boolean;
  onClose: () => void;
  onMinted: (invite: MintedInvite) => void;
}) {
  const { t } = useTranslation('user');
  const mint = useMintInvite();
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    bound_email: z
      .string()
      .email(t('validation.email_invalid'))
      .or(z.literal(''))
      .optional(),
    expires_at: z.string().optional(),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: { bound_email: '', expires_at: '' },
    validate: zodResolver(schema),
  });

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      const body: { bound_email?: string; expires_at?: string } = {};
      if (values.bound_email) body.bound_email = values.bound_email;
      if (values.expires_at) {
        // datetime-local emits "YYYY-MM-DDTHH:mm" in local TZ; convert to RFC 3339.
        body.expires_at = new Date(values.expires_at).toISOString();
      }
      const result = await mint.mutateAsync(body);
      form.reset();
      onMinted(result as MintedInvite);
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Modal opened={opened} onClose={onClose} title={t('invites.mint_title')}>
      <form onSubmit={onSubmit}>
        <Stack>
          <TextInput
            label={t('invites.bound_email')}
            description={t('invites.bound_email_hint')}
            placeholder="bob@example.com"
            {...form.getInputProps('bound_email')}
          />
          <TextInput
            label={t('invites.expires_at')}
            description={t('invites.expires_at_hint')}
            type="datetime-local"
            {...form.getInputProps('expires_at')}
          />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={onClose}>
              {t('actions.cancel', { ns: 'common' })}
            </Button>
            <Button type="submit" loading={submitting}>
              {t('invites.mint')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function MintedInviteModal({
  invite,
  onClose,
}: {
  invite: MintedInvite | null;
  onClose: () => void;
}) {
  const { t } = useTranslation('user');
  return (
    <Modal
      opened={Boolean(invite)}
      onClose={onClose}
      title={t('invites.created')}
      closeOnClickOutside={false}
      withCloseButton={false}
    >
      {invite && (
        <Stack>
          <Alert color="yellow">{t('invites.token_warning')}</Alert>
          <Text fw={500}>{t('invites.token_label')}</Text>
          <Code block style={{ wordBreak: 'break-all' }}>
            {invite.token}
          </Code>
          <Group justify="flex-end">
            <CopyButton value={invite.token}>
              {({ copied, copy }) => (
                <Button onClick={copy} variant={copied ? 'filled' : 'light'}>
                  {copied ? t('invites.copied') : t('invites.copy')}
                </Button>
              )}
            </CopyButton>
            <Button onClick={onClose}>
              {t('actions.confirm', { ns: 'common' })}
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}
