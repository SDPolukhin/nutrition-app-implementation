import { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Group, Modal, Stack } from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';

import { FoodPicker } from './FoodPicker';
import { CreateFoodForm } from './CreateFoodForm';
import type { FoodType } from '../api';

interface FoodPickerWithCreateProps {
  value: FoodType | null;
  onChange: (food: FoodType | null) => void;
  label?: string;
  required?: boolean;
  style?: React.CSSProperties;
  // When provided, the inline create modal pre-fills its barcode field.
  // Useful after a barcode scan returns 404 — pass the scanned code so
  // creating the food picks up where the scan left off.
  prefillBarcode?: string | null;
  // Side affordance — caller's "Scan barcode" button slot. Rendered next
  // to the picker so the meal/inventory modal can wire its own scanner
  // without duplicating the picker layout here.
  rightSection?: React.ReactNode;
}

// FoodPicker + an explicit "Create new" button that opens an inline
// CreateFoodForm modal. Selecting the freshly-created food propagates
// back through onChange, so the host modal never has to navigate away
// to /foods/new just to register a novel ingredient.
export function FoodPickerWithCreate({
  value,
  onChange,
  label,
  required,
  style,
  prefillBarcode,
  rightSection,
}: FoodPickerWithCreateProps) {
  const { t } = useTranslation('food');
  const [opened, modal] = useDisclosure(false);
  // Snapshot the barcode at modal-open time so prop changes (e.g. a
  // subsequent scan) don't reset the field while the user is typing.
  const [snapshotBarcode, setSnapshotBarcode] = useState<string | null>(null);

  const openWithBarcode = useCallback(
    (barcode: string | null) => {
      setSnapshotBarcode(barcode);
      modal.open();
    },
    [modal],
  );

  return (
    <>
      <Stack gap={4}>
        <Group align="flex-end" gap="xs" wrap="nowrap">
          <FoodPicker
            label={label}
            required={required}
            style={style ?? { flex: 1 }}
            value={value}
            onChange={onChange}
          />
          {rightSection}
        </Group>
        <Group justify="flex-start">
          <Button
            variant="subtle"
            size="compact-xs"
            onClick={() => openWithBarcode(prefillBarcode ?? null)}
          >
            {t('create.cta_inline')}
          </Button>
        </Group>
      </Stack>
      <Modal
        opened={opened}
        onClose={modal.close}
        title={t('create.title_inline')}
        size="lg"
        zIndex={400}
      >
        <CreateFoodForm
          prefillBarcode={snapshotBarcode}
          showCancel
          onCancel={modal.close}
          onCreated={(food) => {
            onChange(food);
            modal.close();
          }}
        />
      </Modal>
    </>
  );
}
