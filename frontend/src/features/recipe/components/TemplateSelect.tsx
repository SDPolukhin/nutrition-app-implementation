import { useTranslation } from 'react-i18next';
import { Select, type SelectProps } from '@mantine/core';

import { useTemplates } from '../api';

interface TemplateSelectProps
  extends Omit<SelectProps, 'data' | 'value' | 'onChange'> {
  value: string | null;
  onChange: (templateId: string | null) => void;
}

// Picker over the active family's recipe templates. Used by the meal-log
// Recipe source to choose which template to instantiate.
export function TemplateSelect({ value, onChange, ...selectProps }: TemplateSelectProps) {
  const { t } = useTranslation('recipe');
  const templates = useTemplates();

  const data = (templates.data ?? []).map((tpl) => ({
    value: tpl.id,
    label: tpl.name,
  }));

  return (
    <Select
      data={data}
      value={value}
      onChange={onChange}
      searchable
      checkIconPosition="right"
      nothingFoundMessage={t('list.empty')}
      {...selectProps}
    />
  );
}
