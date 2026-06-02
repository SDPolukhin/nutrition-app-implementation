import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Center,
  Checkbox,
  Container,
  Group,
  Image,
  Loader,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';

import { useAddInventoryItems } from '../../inventory/api';
import type { FoodType } from '../../food/api';
import { normalizeError } from '../../../lib/errors';
import { todayString as today } from '../../../lib/format';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useParseReceipt,
  useSaveMappings,
  type MappingEntry,
  type ParseReceiptResponse,
} from '../api';
import {
  ReceiptUploadForm,
  type UploadValues,
} from '../components/ReceiptUploadForm';
import {
  ReceiptReviewTable,
  type ReviewRow,
} from '../components/ReceiptReviewTable';

interface ParsedState {
  result: ParseReceiptResponse;
  imagePreviewUrl: string | null;
}

export function ReceiptParsingPage() {
  const { t } = useTranslation('receipt');
  const navigate = useNavigate();
  const parse = useParseReceipt();
  const saveMappings = useSaveMappings();
  const addItems = useAddInventoryItems();

  const [parsed, setParsed] = useState<ParsedState | null>(null);
  const [rows, setRows] = useState<ReviewRow[]>([]);
  const [currency, setCurrency] = useState('');
  const [retailer, setRetailer] = useState<string | null>(null);
  const [savePersistedMappings, setSavePersistedMappings] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // Free the object URL we created for the image preview when we move
  // away from this page or reset.
  useEffect(() => {
    return () => {
      if (parsed?.imagePreviewUrl) URL.revokeObjectURL(parsed.imagePreviewUrl);
    };
  }, [parsed?.imagePreviewUrl]);

  const onUpload = async (values: UploadValues) => {
    try {
      const result = await parse.mutateAsync(values);
      const imagePreviewUrl = URL.createObjectURL(values.file);
      setParsed({ result, imagePreviewUrl });
      setRetailer(result.retailer);
      setCurrency(result.currency);
      setRows(
        result.items.map((item) => ({
          raw_text: item.raw_text,
          parsed_name: item.parsed_name,
          quantity: item.quantity,
          total: item.total,
          confidence: item.confidence,
          food: item.food_type_id
            ? ({
                id: item.food_type_id,
                name: item.food_type_name ?? item.parsed_name,
                // The minimal subset FoodPicker reads. The picker re-fetches
                // full details if needed.
                protein_per_100g: 0,
                carbs_per_100g: 0,
                fat_per_100g: 0,
                calories_per_100g: 0,
                source: 'openfoodfacts',
                external_id: null,
                barcode: null,
                created_by_family_id: null,
                recipe_template_id: null,
                created_at: '',
              } satisfies FoodType)
            : null,
          initial_food_type_id: item.food_type_id,
          removed: false,
        })),
      );
    } catch (err) {
      showErrorToast(err);
    }
  };

  const onChangeRow = (index: number, patch: Partial<ReviewRow>) =>
    setRows((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], ...patch };
      return next;
    });
  const onRemoveRow = (index: number) =>
    setRows((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], removed: !next[index].removed };
      return next;
    });

  const activeRows = useMemo(
    () => rows.filter((r) => !r.removed),
    [rows],
  );
  const missingFoodCount = activeRows.filter((r) => !r.food).length;
  const canConfirm = activeRows.length > 0 && missingFoodCount === 0;

  const onConfirm = async () => {
    if (!parsed || !canConfirm) return;
    setSubmitting(true);
    try {
      // Persist new / changed mappings if the user opted in.
      if (savePersistedMappings) {
        const mappings: MappingEntry[] = [];
        for (const row of activeRows) {
          if (
            row.food &&
            (row.initial_food_type_id == null ||
              row.initial_food_type_id !== row.food.id)
          ) {
            mappings.push({
              parsed_name: row.parsed_name,
              food_type_id: row.food.id,
              food_name: row.food.name,
            });
          }
        }
        if (mappings.length > 0) {
          await saveMappings
            .mutateAsync({ retailer, mappings })
            .catch((err) => {
              notifications.show({
                color: 'orange',
                message: normalizeError(err).message,
              });
            });
        }
      }

      // Bulk add to inventory in the receipt's currency.
      await addItems.mutateAsync(
        activeRows.map((row) => ({
          food_type_id: row.food!.id,
          acquired_date: today(),
          initial_quantity: row.quantity,
          unit: 'serving',
          cost: row.total ?? null,
          currency_code: currency || null,
          receipt_line_item: row.raw_text,
        })),
      );
      showSuccessToast(t('review.added'));
      navigate('/inventory');
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  };

  const reset = () => {
    if (parsed?.imagePreviewUrl) URL.revokeObjectURL(parsed.imagePreviewUrl);
    setParsed(null);
    setRows([]);
    setCurrency('');
    setRetailer(null);
  };

  return (
    <Container size={1100}>
      <Button
        variant="subtle"
        component={Link}
        to="/inventory"
        px={0}
        mb="xs"
      >
        ← {t('page.back_to_inventory')}
      </Button>
      <Title order={2} mb="xs">
        {t('page.title')}
      </Title>
      <Text c="dimmed" mb="lg">
        {t('page.subtitle')}
      </Text>

      {!parsed ? (
        parse.isPending ? (
          <Center mih="40vh">
            <Stack align="center" gap="sm">
              <Loader />
              <Text c="dimmed">{t('upload.parsing')}</Text>
            </Stack>
          </Center>
        ) : (
          <ReceiptUploadForm
            parsing={parse.isPending}
            onSubmit={(values) => void onUpload(values)}
          />
        )
      ) : (
        <ReviewView
          parsed={parsed}
          rows={rows}
          retailer={retailer}
          currency={currency}
          missingFoodCount={missingFoodCount}
          canConfirm={canConfirm}
          submitting={submitting}
          savePersistedMappings={savePersistedMappings}
          onChangeRow={onChangeRow}
          onRemoveRow={onRemoveRow}
          onCurrencyChange={setCurrency}
          onSaveMappingsToggle={setSavePersistedMappings}
          onConfirm={() => void onConfirm()}
          onReset={reset}
        />
      )}
    </Container>
  );
}

function ReviewView({
  parsed,
  rows,
  retailer,
  currency,
  missingFoodCount,
  canConfirm,
  submitting,
  savePersistedMappings,
  onChangeRow,
  onRemoveRow,
  onCurrencyChange,
  onSaveMappingsToggle,
  onConfirm,
  onReset,
}: {
  parsed: ParsedState;
  rows: ReviewRow[];
  retailer: string | null;
  currency: string;
  missingFoodCount: number;
  canConfirm: boolean;
  submitting: boolean;
  savePersistedMappings: boolean;
  onChangeRow: (idx: number, patch: Partial<ReviewRow>) => void;
  onRemoveRow: (idx: number) => void;
  onCurrencyChange: (next: string) => void;
  onSaveMappingsToggle: (next: boolean) => void;
  onConfirm: () => void;
  onReset: () => void;
}) {
  const { t } = useTranslation('receipt');
  const activeCount = rows.filter((r) => !r.removed).length;

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Stack gap={4}>
          <Group gap="xs">
            <Text fw={600}>
              {retailer ?? (
                <Text component="span" c="dimmed" fs="italic">
                  {t('review.no_retailer')}
                </Text>
              )}
            </Text>
            <Text size="sm" c="dimmed">
              ·{' '}
              {t('review.header_summary', {
                matched: parsed.result.auto_matched_count,
                unmatched: parsed.result.unmatched_count,
              })}
            </Text>
            {parsed.result.total != null && (
              <Text size="sm" c="dimmed">
                · {t('review.total')}: {parsed.result.total} {currency}
              </Text>
            )}
          </Group>
        </Stack>
        <Button variant="subtle" onClick={onReset}>
          {t('review.back_to_upload')}
        </Button>
      </Group>

      <SimpleGrid cols={{ base: 1, md: 5 }} spacing="lg">
        {parsed.imagePreviewUrl && (
          <Paper
            withBorder
            p="xs"
            radius="md"
            style={{ gridColumn: 'span 2', alignSelf: 'flex-start' }}
          >
            <Image
              src={parsed.imagePreviewUrl}
              alt={t('review.image_preview_alt')}
              fit="contain"
              maw="100%"
            />
          </Paper>
        )}
        <Stack gap="md" style={{ gridColumn: 'span 3' }}>
          <Group grow>
            <TextInput
              label={t('review.currency')}
              maxLength={3}
              value={currency}
              onChange={(e) =>
                onCurrencyChange(e.currentTarget.value.toUpperCase())
              }
            />
          </Group>
          <ReceiptReviewTable
            rows={rows}
            onChange={onChangeRow}
            onRemove={onRemoveRow}
          />
          {missingFoodCount > 0 && (
            <Alert color="orange">
              {t('review.missing_food_warning', { count: missingFoodCount })}
            </Alert>
          )}
          <Checkbox
            label={t('review.save_mappings')}
            checked={savePersistedMappings}
            onChange={(e) => onSaveMappingsToggle(e.currentTarget.checked)}
          />
          <Group justify="flex-end">
            <Button
              loading={submitting}
              disabled={!canConfirm}
              onClick={onConfirm}
            >
              {submitting
                ? t('review.confirm_pending')
                : t('review.confirm', { count: activeCount })}
            </Button>
          </Group>
        </Stack>
      </SimpleGrid>
    </Stack>
  );
}

