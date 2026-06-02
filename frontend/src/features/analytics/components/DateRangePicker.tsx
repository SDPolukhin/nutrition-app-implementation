import { useTranslation } from 'react-i18next';
import { Group, Select, TextInput } from '@mantine/core';

import {
  shiftDays,
  startOfYearString,
  todayString,
} from '../../../lib/format';
import type { RangePreset } from '../dateUtils';

interface DateRangePickerProps {
  start: string;
  end: string;
  preset: RangePreset;
  onChange: (next: { start: string; end: string; preset: RangePreset }) => void;
}

export function DateRangePicker({
  start,
  end,
  preset,
  onChange,
}: DateRangePickerProps) {
  const { t } = useTranslation('analytics');

  const onPreset = (next: RangePreset) => {
    if (next === 'custom') {
      onChange({ start, end, preset: 'custom' });
      return;
    }
    const today = todayString();
    let s = start;
    if (next === '7d') s = shiftDays(today, -7);
    else if (next === '30d') s = shiftDays(today, -30);
    else if (next === '90d') s = shiftDays(today, -90);
    else if (next === 'ytd') s = startOfYearString();
    onChange({ start: s, end: today, preset: next });
  };

  return (
    <Group gap="md" wrap="nowrap">
      <Select
        label={t('range.preset_label')}
        data={[
          { value: '7d', label: t('range.presets.7d') },
          { value: '30d', label: t('range.presets.30d') },
          { value: '90d', label: t('range.presets.90d') },
          { value: 'ytd', label: t('range.presets.ytd') },
        ]}
        value={preset === 'custom' ? null : preset}
        onChange={(v) => v && onPreset(v as RangePreset)}
        allowDeselect={false}
        checkIconPosition="right"
        w={180}
      />
      <TextInput
        type="date"
        label={t('range.start_date')}
        value={start}
        onChange={(e) =>
          onChange({ start: e.currentTarget.value, end, preset: 'custom' })
        }
      />
      <TextInput
        type="date"
        label={t('range.end_date')}
        value={end}
        onChange={(e) =>
          onChange({ start, end: e.currentTarget.value, preset: 'custom' })
        }
      />
    </Group>
  );
}
