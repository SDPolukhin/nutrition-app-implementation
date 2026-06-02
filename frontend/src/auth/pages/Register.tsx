import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Alert,
  Anchor,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Paper,
  PasswordInput,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { apiClient } from '../../api/client';
import { showErrorToast } from '../../lib/notifications';
import { useAuthStore } from '../store';

type Mode = 'open' | 'closed' | 'invite';

export function RegisterPage() {
  const { t } = useTranslation('auth');
  const navigate = useNavigate();
  const setTokens = useAuthStore((s) => s.setTokens);
  const [submitting, setSubmitting] = useState(false);

  const modeQuery = useQuery({
    queryKey: ['auth', 'registration-mode'],
    queryFn: async (): Promise<Mode> => {
      const { data, error } = await apiClient.GET('/auth/registration-mode');
      if (error || !data) throw error ?? new Error('mode lookup failed');
      return data.mode;
    },
  });

  if (modeQuery.isLoading) {
    return (
      <Center mih="60vh">
        <Loader />
      </Center>
    );
  }
  const mode: Mode = modeQuery.data ?? 'closed';

  if (mode === 'closed') {
    return (
      <Container size={460} my={60}>
        <Alert color="yellow" title={t('register.closed_title')}>
          {t('register.closed_body')}
        </Alert>
        <Group justify="center" mt="lg">
          <Anchor component={Link} to="/login">
            {t('register.login_link')}
          </Anchor>
        </Group>
      </Container>
    );
  }

  return (
    <RegisterForm
      mode={mode}
      submitting={submitting}
      onSubmit={async (values) => {
        setSubmitting(true);
        try {
          const { data, error, response } = await apiClient.POST(
            '/auth/register',
            {
              body: {
                email: values.email,
                password: values.password,
                name: values.name,
                ...(mode === 'invite' ? { invite_token: values.invite_token } : {}),
              },
            },
          );
          if (error || !data) {
            showErrorToast(error, response?.status);
            return;
          }
          setTokens({
            accessToken: data.access_token,
            refreshToken: data.refresh_token,
          });
          navigate('/', { replace: true });
        } finally {
          setSubmitting(false);
        }
      }}
    />
  );
}

function RegisterForm({
  mode,
  submitting,
  onSubmit,
}: {
  mode: 'open' | 'invite';
  submitting: boolean;
  onSubmit: (values: {
    email: string;
    password: string;
    name: string;
    invite_token?: string;
  }) => void | Promise<void>;
}) {
  const { t } = useTranslation('auth');
  const schema = z.object({
    name: z.string().min(1, t('register.validation.name_required')),
    email: z
      .string()
      .min(1, t('register.validation.email_required'))
      .email(t('register.validation.email_invalid')),
    password: z
      .string()
      .min(1, t('register.validation.password_required'))
      .min(12, t('register.validation.password_too_short')),
    invite_token:
      mode === 'invite'
        ? z.string().min(1, t('register.validation.invite_token_required'))
        : z.string().optional(),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: { name: '', email: '', password: '', invite_token: '' },
    validate: zodResolver(schema),
  });

  return (
    <Container size={460} my={60}>
      <Title order={2} ta="center">
        {t('register.title')}
      </Title>
      <Paper withBorder shadow="sm" p="xl" mt="lg" radius="md">
        <form onSubmit={form.onSubmit((values) => void onSubmit(values))}>
          <Stack>
            <TextInput
              label={t('register.name')}
              autoComplete="name"
              required
              {...form.getInputProps('name')}
            />
            <TextInput
              label={t('register.email')}
              autoComplete="email"
              required
              {...form.getInputProps('email')}
            />
            <PasswordInput
              label={t('register.password')}
              description={t('register.password_hint')}
              autoComplete="new-password"
              required
              {...form.getInputProps('password')}
            />
            {mode === 'invite' && (
              <TextInput
                label={t('register.invite_token')}
                description={t('register.invite_token_hint')}
                required
                {...form.getInputProps('invite_token')}
              />
            )}
            <Button type="submit" loading={submitting}>
              {t('register.submit')}
            </Button>
          </Stack>
        </form>
        <Group justify="center" mt="lg" gap="xs">
          <Text size="sm">{t('register.have_account')}</Text>
          <Anchor component={Link} to="/login" size="sm">
            {t('register.login_link')}
          </Anchor>
        </Group>
      </Paper>
    </Container>
  );
}
