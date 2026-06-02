import { useCallback, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Container,
  Group,
  Paper,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { BarcodeScanner } from '../../../components/BarcodeScanner';
import { showErrorToast } from '../../../lib/notifications';
import { useBarcodeLookup } from '../api';

export function BarcodeLookupPage() {
  const { t } = useTranslation('food');
  const navigate = useNavigate();
  const lookup = useBarcodeLookup();
  const [barcode, setBarcode] = useState('');
  const [notFoundFor, setNotFoundFor] = useState<string | null>(null);
  const [scannerOpen, setScannerOpen] = useState(false);

  const runLookup = useCallback(
    async (code: string) => {
      const trimmed = code.trim();
      setNotFoundFor(null);
      if (!trimmed) return;
      try {
        const result = await lookup.mutateAsync(trimmed);
        if (result.status === 'found' && result.food) {
          navigate(`/foods/${result.food.id}`);
        } else {
          setNotFoundFor(trimmed);
        }
      } catch (err) {
        showErrorToast(err);
      }
    },
    [lookup, navigate],
  );

  const onDetected = useCallback(
    (code: string) => {
      setBarcode(code);
      setScannerOpen(false);
      void runLookup(code);
    },
    [runLookup],
  );

  return (
    <Container size={560}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to="/foods">
          ← {t('detail.back')}
        </Button>
        <Title order={2}>{t('barcode.title')}</Title>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('barcode.subtitle')}
      </Text>
      <Paper withBorder p="lg" radius="md">
        <Stack>
          <TextInput
            label={t('barcode.input')}
            description={t('barcode.input_hint')}
            placeholder="0000000000000"
            value={barcode}
            onChange={(e) => setBarcode(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void runLookup(barcode);
            }}
            autoFocus
          />
          <Group justify="space-between">
            <Button variant="default" onClick={() => setScannerOpen(true)}>
              {t('barcode.scan')}
            </Button>
            <Button onClick={() => void runLookup(barcode)} loading={lookup.isPending}>
              {t('barcode.lookup')}
            </Button>
          </Group>
        </Stack>
      </Paper>

      {notFoundFor && (
        <Alert color="yellow" mt="lg" title={t('barcode.not_found_title')}>
          <Stack gap="xs">
            <Text>{t('barcode.not_found_body')}</Text>
            <Group>
              <Button
                component={Link}
                to={`/foods/new?barcode=${encodeURIComponent(notFoundFor)}`}
                size="sm"
              >
                {t('barcode.create_with_barcode')}
              </Button>
            </Group>
          </Stack>
        </Alert>
      )}

      <BarcodeScanner
        opened={scannerOpen}
        onClose={() => setScannerOpen(false)}
        onDetected={onDetected}
      />
    </Container>
  );
}
