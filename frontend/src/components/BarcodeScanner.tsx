import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Alert, Button, Group, Loader, Modal, Stack, Text } from '@mantine/core';
import {
  BrowserMultiFormatReader,
  type IScannerControls,
} from '@zxing/browser';
import { BarcodeFormat, DecodeHintType } from '@zxing/library';

const PRODUCT_BARCODE_HINTS = new Map<DecodeHintType, unknown>([
  [
    DecodeHintType.POSSIBLE_FORMATS,
    [
      BarcodeFormat.EAN_13,
      BarcodeFormat.EAN_8,
      BarcodeFormat.UPC_A,
      BarcodeFormat.UPC_E,
      BarcodeFormat.CODE_128,
      BarcodeFormat.CODE_39,
      BarcodeFormat.QR_CODE,
    ],
  ],
  [DecodeHintType.TRY_HARDER, true],
]);

interface BarcodeScannerProps {
  opened: boolean;
  onClose: () => void;
  onDetected: (code: string) => void;
}

type ScanError = 'permission_denied' | 'no_camera' | 'unsupported' | 'generic';
type ScanStatus = 'idle' | 'starting' | 'running';

export function BarcodeScanner({
  opened,
  onClose,
  onDetected,
}: BarcodeScannerProps) {
  const { t } = useTranslation('food');
  const [videoEl, setVideoEl] = useState<HTMLVideoElement | null>(null);
  const [error, setError] = useState<ScanError | null>(null);
  const [status, setStatus] = useState<ScanStatus>('idle');

  const videoRef = useCallback((node: HTMLVideoElement | null) => {
    setVideoEl(node);
  }, []);

  useEffect(() => {
    if (!opened || !videoEl) return;

    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setError('unsupported');
      return;
    }

    setError(null);
    setStatus('starting');

    let cancelled = false;
    let stream: MediaStream | null = null;
    let controls: IScannerControls | null = null;

    const start = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: 'environment' },
            width: { ideal: 1920 },
            height: { ideal: 1080 },
          },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((tr) => tr.stop());
          return;
        }

        const reader = new BrowserMultiFormatReader(PRODUCT_BARCODE_HINTS);
        controls = await reader.decodeFromStream(
          stream,
          videoEl,
          (result, _err, c) => {
            if (cancelled) return;
            if (result) {
              c.stop();
              controls = null;
              onDetected(result.getText());
            }
          },
        );
        if (cancelled) {
          controls.stop();
          controls = null;
          return;
        }
        setStatus('running');
      } catch (err) {
        if (cancelled) return;
        setError(classifyError(err));
        setStatus('idle');
      }
    };

    void start();

    return () => {
      cancelled = true;
      controls?.stop();
      controls = null;
      stream?.getTracks().forEach((tr) => tr.stop());
      stream = null;
      setStatus('idle');
    };
  }, [opened, videoEl, onDetected]);

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={t('barcode.scanner_title')}
      size="lg"
      centered
    >
      <Stack>
        {error ? (
          <Alert color="red" title={t('barcode.scanner_error_title')}>
            {t(`barcode.scanner_error_${error}`)}
          </Alert>
        ) : (
          <Group gap="xs">
            {status === 'starting' && <Loader size="xs" />}
            <Text size="sm" c="dimmed">
              {status === 'starting'
                ? t('barcode.scanner_starting')
                : t('barcode.scanner_hint')}
            </Text>
          </Group>
        )}
        <video
          ref={videoRef}
          autoPlay
          muted
          playsInline
          style={{
            width: '100%',
            maxHeight: 360,
            background: 'black',
            borderRadius: 8,
            display: error ? 'none' : 'block',
          }}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t('barcode.scanner_cancel')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

function classifyError(err: unknown): ScanError {
  if (err instanceof DOMException) {
    if (err.name === 'NotAllowedError' || err.name === 'SecurityError')
      return 'permission_denied';
    if (err.name === 'NotFoundError' || err.name === 'OverconstrainedError')
      return 'no_camera';
  }
  return 'generic';
}
