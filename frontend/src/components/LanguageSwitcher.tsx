import { useTranslation } from 'react-i18next';
import { Menu, UnstyledButton } from '@mantine/core';

import { SUPPORTED_LANGUAGES, type SupportedLanguage } from '../lib/i18n';

const LABEL_KEYS: Record<SupportedLanguage, string> = {
  en: 'language.english',
  ru: 'language.russian',
};

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation('common');
  const current = (i18n.resolvedLanguage ?? 'en') as SupportedLanguage;

  return (
    <Menu shadow="md" width={160}>
      <Menu.Target>
        <UnstyledButton
          aria-label={t('language.label')}
          style={{ padding: '4px 8px', fontSize: 14 }}
        >
          {t(LABEL_KEYS[current])}
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>{t('language.label')}</Menu.Label>
        {SUPPORTED_LANGUAGES.map((lng) => (
          <Menu.Item
            key={lng}
            onClick={() => void i18n.changeLanguage(lng)}
            disabled={lng === current}
          >
            {t(LABEL_KEYS[lng])}
          </Menu.Item>
        ))}
      </Menu.Dropdown>
    </Menu>
  );
}
