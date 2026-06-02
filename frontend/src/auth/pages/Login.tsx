import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useForm, zodResolver } from '@mantine/form';
import { z } from 'zod';
import {
  Anchor,
  Button,
  Container,
  Group,
  Paper,
  PasswordInput,
  Stack,
  TextInput,
  Title,
  Text,
} from '@mantine/core';
import { apiClient } from '../../api/client';
import { showErrorToast } from '../../lib/notifications';
import { useAuthStore } from '../store';

export function LoginPage() {
  const { t } = useTranslation('auth');
  const navigate = useNavigate();
  const location = useLocation();
  const setTokens = useAuthStore((s) => s.setTokens);
  const [submitting, setSubmitting] = useState(false);

  const schema = z.object({
    email: z
      .string({ required_error: t('login.validation.email_required') })
      .min(1, t('login.validation.email_required'))
      .email(t('login.validation.email_invalid')),
    password: z
      .string({ required_error: t('login.validation.password_required') })
      .min(1, t('login.validation.password_required')),
  });

  const form = useForm<z.infer<typeof schema>>({
    initialValues: { email: '', password: '' },
    validate: zodResolver(schema),
  });

  const onSubmit = form.onSubmit(async (values) => {
    setSubmitting(true);
    try {
      const { data, error, response } = await apiClient.POST('/auth/login', {
        body: values,
      });
      if (error || !data) {
        showErrorToast(error, response?.status);
        return;
      }
      setTokens({
        accessToken: data.access_token,
        refreshToken: data.refresh_token,
      });
      const fromState = location.state as { from?: { pathname?: string } } | null;
      navigate(fromState?.from?.pathname ?? '/', { replace: true });
    } finally {
      setSubmitting(false);
    }
  });

  return (
    <Container size={420} my={60}>
      <Title order={2} ta="center">
        {t('login.title')}
      </Title>
      <Paper withBorder shadow="sm" p="xl" mt="lg" radius="md">
        <form onSubmit={onSubmit}>
          <Stack>
            <TextInput
              label={t('login.email')}
              autoComplete="email"
              required
              {...form.getInputProps('email')}
            />
            <PasswordInput
              label={t('login.password')}
              autoComplete="current-password"
              required
              {...form.getInputProps('password')}
            />
            <Button type="submit" loading={submitting}>
              {t('login.submit')}
            </Button>
          </Stack>
        </form>
        <Group justify="center" mt="lg" gap="xs">
          <Text size="sm">{t('login.no_account')}</Text>
          <Anchor component={Link} to="/register" size="sm">
            {t('login.register_link')}
          </Anchor>
        </Group>
      </Paper>
    </Container>
  );
}
