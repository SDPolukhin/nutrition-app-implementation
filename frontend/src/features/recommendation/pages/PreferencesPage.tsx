import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Card,
  Center,
  Container,
  Group,
  Loader,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useFitPreferences,
  useNextSuggestion,
  useRecordSuggestionResponse,
} from '../api';

export function PreferencesPage() {
  const { t } = useTranslation('recommendation');
  const next = useNextSuggestion();
  const record = useRecordSuggestionResponse();
  const fit = useFitPreferences();
  const [sessionCount, setSessionCount] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  const onPick = async (sideId: 'food_a' | 'food_b') => {
    if (!next.data || submitting) return;
    setSubmitting(true);
    try {
      await record.mutateAsync({
        food_a_id: next.data.food_a.id,
        food_b_id: next.data.food_b.id,
        chosen_food_id:
          sideId === 'food_a' ? next.data.food_a.id : next.data.food_b.id,
      });
      setSessionCount((n) => n + 1);
      showSuccessToast(t('preferences.recorded'));
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  };

  const onSkip = () => {
    void next.refetch();
  };

  const onFit = async () => {
    try {
      const result = await fit.mutateAsync();
      showSuccessToast(
        t('preferences.fit_done', {
          items: result.total_items,
          iterations: result.iterations,
        }),
      );
      setSessionCount(0);
    } catch (err) {
      showErrorToast(err);
    }
  };

  return (
    <Container size={760}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to="/recommendations">
          ← {t('page.back_to_recommend')}
        </Button>
        <Title order={2}>{t('preferences.title')}</Title>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('preferences.subtitle')}
      </Text>

      <Group justify="space-between" mb="md">
        <Text size="sm" c="dimmed">
          {t('preferences.session_count', { count: sessionCount })}
        </Text>
        <Button
          variant="default"
          loading={fit.isPending}
          disabled={sessionCount === 0}
          onClick={() => void onFit()}
        >
          {t('preferences.fit_button')}
        </Button>
      </Group>

      {next.isLoading ? (
        <Center mih="30vh">
          <Stack align="center" gap="sm">
            <Loader />
            <Text c="dimmed">{t('preferences.loading_pair')}</Text>
          </Stack>
        </Center>
      ) : next.data === null ? (
        <Alert color="yellow" title={t('preferences.no_history_title')}>
          {t('preferences.no_history_body')}
        </Alert>
      ) : next.isError ? (
        <Alert color="red">{normalizeError(next.error).message}</Alert>
      ) : next.data ? (
        <Group align="stretch" gap="md" grow>
          <PickCard
            label="A"
            name={next.data.food_a.name}
            disabled={submitting}
            onPick={() => void onPick('food_a')}
          />
          <PickCard
            label="B"
            name={next.data.food_b.name}
            disabled={submitting}
            onPick={() => void onPick('food_b')}
          />
        </Group>
      ) : null}

      {next.data && (
        <Group justify="center" mt="md">
          <Button variant="subtle" onClick={onSkip}>
            {t('preferences.skip')}
          </Button>
        </Group>
      )}

      <Text size="xs" c="dimmed" mt="lg" ta="center">
        {t('preferences.fit_hint')}
      </Text>
    </Container>
  );
}

function PickCard({
  label,
  name,
  disabled,
  onPick,
}: {
  label: string;
  name: string;
  disabled: boolean;
  onPick: () => void;
}) {
  return (
    <Card
      withBorder
      radius="md"
      padding="xl"
      style={{
        cursor: disabled ? 'wait' : 'pointer',
        minHeight: 220,
      }}
      onClick={() => !disabled && onPick()}
    >
      <Stack justify="space-between" h="100%">
        <Text size="xs" c="dimmed">
          {label}
        </Text>
        <Text size="xl" fw={600} ta="center" my="md">
          {name}
        </Text>
        <Button fullWidth disabled={disabled} onClick={onPick}>
          {label}
        </Button>
      </Stack>
    </Card>
  );
}
