import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Group,
  NumberInput,
  Select,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';

import { BarcodeScanner } from '../../../components/BarcodeScanner';
import { FoodPickerWithCreate } from '../../food/components/FoodPickerWithCreate';
import { useBarcodeLookup, type FoodType } from '../../food/api';
import { useActiveFamilyCurrency } from '../../user/api';
import { todayString as today } from '../../../lib/format';
import { showErrorToast } from '../../../lib/notifications';
import type { InventoryUnit } from '../api';

export interface PurchaseDraft {
  food: FoodType | null;
  initial_quantity: number;
  unit: InventoryUnit;
  cost: number | null;
  currency_code: string;
  receipt_line_item: string;
  acquired_date: string;
}

const UNITS: InventoryUnit[] = ['grams', 'cup', 'tablespoon', 'teaspoon', 'serving'];
const CURRENCY_PATTERN = /^[A-Z]{3}$/;

export function emptyPurchaseDraft(currency_code = ''): PurchaseDraft {
  return {
    food: null,
    initial_quantity: 0,
    unit: 'grams',
    cost: null,
    currency_code,
    receipt_line_item: '',
    acquired_date: today(),
  };
}

export function isPurchaseDraftReady(d: PurchaseDraft): boolean {
  return Boolean(d.food) && d.initial_quantity > 0;
}

interface PurchaseEntryFormProps {
  value: PurchaseDraft;
  onChange: (next: PurchaseDraft) => void;
  // The meal-logging surface hides the date field — purchases are
  // implicitly "today" — but the standalone inventory modal exposes it.
  showAcquiredDate?: boolean;
  // The meal-logging surface manages its own quantity + unit beside the
  // source-specific body (so the consumed amount can differ from the
  // purchased amount). Inventory's standalone surface keeps quantity here.
  showQuantityAndUnit?: boolean;
  // Optional label/description for the food picker (host can override).
  foodLabel?: string;
}

// Combined "buy a food" form. Owns the FoodPicker + barcode scanner +
// price/currency fields. Used both by the inventory AddItemModal and
// (indirectly via PurchaseSource) the meal-log modal.
export function PurchaseEntryForm({
  value,
  onChange,
  showAcquiredDate = true,
  showQuantityAndUnit = true,
  foodLabel,
}: PurchaseEntryFormProps) {
  const { t } = useTranslation('inventory');
  const { t: tFood } = useTranslation('food');
  const lookup = useBarcodeLookup();
  const familyCurrency = useActiveFamilyCurrency();
  const [scannerOpen, setScannerOpen] = useState(false);
  const [notFoundFor, setNotFoundFor] = useState<string | null>(null);

  // Pre-fill currency from the family default the first time we know it.
  useEffect(() => {
    if (!value.currency_code && familyCurrency) {
      onChange({ ...value, currency_code: familyCurrency });
    }
    // Only when familyCurrency lands; ignore unrelated value changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [familyCurrency]);

  const set = useCallback(
    <K extends keyof PurchaseDraft>(key: K, v: PurchaseDraft[K]) => {
      onChange({ ...value, [key]: v });
    },
    [onChange, value],
  );

  const onBarcodeDetected = useCallback(
    async (code: string) => {
      setScannerOpen(false);
      setNotFoundFor(null);
      try {
        const result = await lookup.mutateAsync(code.trim());
        if (result.status === 'found' && result.food) {
          set('food', result.food);
        } else {
          setNotFoundFor(code.trim());
        }
      } catch (err) {
        showErrorToast(err);
      }
    },
    [lookup, set],
  );

  const currencyValid =
    value.currency_code === '' || CURRENCY_PATTERN.test(value.currency_code);

  return (
    <Stack gap="sm">
      <FoodPickerWithCreate
        label={foodLabel ?? t('add.food')}
        required
        value={value.food}
        onChange={(food) => set('food', food)}
        prefillBarcode={notFoundFor}
        rightSection={
          <Button
            variant="default"
            onClick={() => setScannerOpen(true)}
            loading={lookup.isPending}
          >
            {tFood('barcode.scan')}
          </Button>
        }
      />
      {notFoundFor && !value.food && (
        <Alert color="yellow" title={tFood('barcode.not_found_title')}>
          <Text size="sm">{tFood('barcode.not_found_body')}</Text>
        </Alert>
      )}

      {showQuantityAndUnit && (
        <Group grow>
          {showAcquiredDate && (
            <TextInput
              label={t('add.acquired_date')}
              type="date"
              required
              value={value.acquired_date}
              onChange={(e) => set('acquired_date', e.currentTarget.value)}
            />
          )}
          <NumberInput
            label={t('add.initial_quantity')}
            min={0}
            decimalScale={2}
            required
            value={value.initial_quantity}
            onChange={(v) => set('initial_quantity', typeof v === 'number' ? v : 0)}
          />
          <Select
            label={t('add.unit')}
            data={UNITS.map((u) => ({ value: u, label: t(`units.${u}`) }))}
            allowDeselect={false}
            checkIconPosition="right"
            value={value.unit}
            onChange={(v) => v && set('unit', v as InventoryUnit)}
          />
        </Group>
      )}

      <Group grow>
        <NumberInput
          label={t('add.cost')}
          min={0}
          decimalScale={2}
          value={value.cost ?? ''}
          onChange={(v) =>
            set('cost', typeof v === 'number' ? v : null)
          }
        />
        <TextInput
          label={t('add.currency')}
          description={t('add.currency_hint')}
          maxLength={3}
          value={value.currency_code}
          onChange={(e) =>
            set('currency_code', e.currentTarget.value.toUpperCase())
          }
          error={
            value.currency_code && !currencyValid
              ? t('validation.currency_invalid')
              : undefined
          }
        />
      </Group>
      <TextInput
        label={t('add.receipt_line_item')}
        description={t('add.receipt_line_item_hint')}
        value={value.receipt_line_item}
        onChange={(e) => set('receipt_line_item', e.currentTarget.value)}
      />

      <BarcodeScanner
        opened={scannerOpen}
        onClose={() => setScannerOpen(false)}
        onDetected={(code) => void onBarcodeDetected(code)}
      />
    </Stack>
  );
}
