import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  Group,
  Paper,
  Stack,
  Text,
  TextInput,
} from '@mantine/core';

import { useAuthStore } from '../../../auth/store';

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const LANGUAGE_PATTERN = /^[a-z0-9_+]{1,16}$/;
const CURRENCY_PATTERN = /^[A-Z]{3}$/;

export interface UploadValues {
  file: File;
  language?: string;
  currency?: string;
}

interface ReceiptUploadFormProps {
  parsing: boolean;
  onSubmit: (values: UploadValues) => void;
}

export function ReceiptUploadForm({
  parsing,
  onSubmit,
}: ReceiptUploadFormProps) {
  const { t } = useTranslation('receipt');
  const userLang = useAuthStore((s) => s.user?.receipt_language ?? '');
  const inputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState<string>(userLang);
  const [currency, setCurrency] = useState<string>('');
  const [errors, setErrors] = useState<{
    file?: string;
    language?: string;
    currency?: string;
  }>({});

  const onPick = (next: File | null) => {
    setFile(next);
    setErrors((e) => ({ ...e, file: undefined }));
  };

  const onParse = () => {
    const next: typeof errors = {};
    if (!file) next.file = t('errors.no_file');
    if (language && !LANGUAGE_PATTERN.test(language))
      next.language = t('errors.language_pattern');
    if (currency && !CURRENCY_PATTERN.test(currency))
      next.currency = t('errors.currency_pattern');
    setErrors(next);
    if (Object.keys(next).length > 0 || !file) return;
    onSubmit({
      file,
      language: language || undefined,
      currency: currency || undefined,
    });
  };

  return (
    <Paper withBorder p="lg" radius="md">
      <Stack>
        <input
          ref={inputRef}
          type="file"
          accept="image/*"
          style={{ display: 'none' }}
          onChange={(e) => {
            onPick(e.currentTarget.files?.[0] ?? null);
            e.currentTarget.value = '';
          }}
        />
        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          style={{ display: 'none' }}
          onChange={(e) => {
            onPick(e.currentTarget.files?.[0] ?? null);
            e.currentTarget.value = '';
          }}
        />
        <Paper
          withBorder
          radius="md"
          p="lg"
          onClick={() => inputRef.current?.click()}
          style={{
            cursor: 'pointer',
            borderStyle: 'dashed',
            borderColor: errors.file
              ? 'var(--mantine-color-red-6)'
              : undefined,
            textAlign: 'center',
          }}
        >
          {file ? (
            <Stack gap={4} align="center">
              <Text fw={500}>
                {t('upload.selected', {
                  name: file.name,
                  size: Math.round(file.size / 1024),
                })}
              </Text>
              <Button
                variant="subtle"
                size="xs"
                onClick={(e) => {
                  e.stopPropagation();
                  setFile(null);
                  if (inputRef.current) inputRef.current.value = '';
                }}
              >
                {t('upload.remove_file')}
              </Button>
            </Stack>
          ) : (
            <Stack gap={4} align="center">
              <Text fw={500}>{t('upload.drop_label')}</Text>
              <Text size="xs" c="dimmed">
                {t('upload.drop_hint', {
                  maxMb: Math.round(MAX_UPLOAD_BYTES / 1024 / 1024),
                })}
              </Text>
            </Stack>
          )}
        </Paper>
        {errors.file && (
          <Text size="xs" c="red">
            {errors.file}
          </Text>
        )}

        <Group justify="center">
          <Button
            variant="default"
            onClick={() => cameraInputRef.current?.click()}
          >
            {t('upload.take_photo')}
          </Button>
        </Group>

        <Group grow>
          <TextInput
            label={t('upload.language')}
            description={t('upload.language_hint')}
            placeholder="eng+rus"
            value={language}
            onChange={(e) => setLanguage(e.currentTarget.value)}
            error={errors.language}
          />
          <TextInput
            label={t('upload.currency')}
            description={t('upload.currency_hint')}
            placeholder="EUR"
            maxLength={3}
            value={currency}
            onChange={(e) =>
              setCurrency(e.currentTarget.value.toUpperCase())
            }
            error={errors.currency}
          />
        </Group>

        <Group justify="flex-end">
          <Button onClick={onParse} loading={parsing}>
            {parsing ? t('upload.parsing') : t('upload.parse')}
          </Button>
        </Group>
      </Stack>
    </Paper>
  );
}
