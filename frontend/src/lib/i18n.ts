import i18n from 'i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import { initReactI18next } from 'react-i18next';

import enAnalytics from '../locales/en/analytics.json';
import enAuth from '../locales/en/auth.json';
import enCommon from '../locales/en/common.json';
import enErrors from '../locales/en/errors.json';
import enCategories from '../locales/en/categories.json';
import enFood from '../locales/en/food.json';
import enInventory from '../locales/en/inventory.json';
import enNutrition from '../locales/en/nutrition.json';
import enRecipe from '../locales/en/recipe.json';
import enReceipt from '../locales/en/receipt.json';
import enRecommendation from '../locales/en/recommendation.json';
import enUser from '../locales/en/user.json';
import ruAnalytics from '../locales/ru/analytics.json';
import ruAuth from '../locales/ru/auth.json';
import ruCategories from '../locales/ru/categories.json';
import ruCommon from '../locales/ru/common.json';
import ruErrors from '../locales/ru/errors.json';
import ruFood from '../locales/ru/food.json';
import ruInventory from '../locales/ru/inventory.json';
import ruNutrition from '../locales/ru/nutrition.json';
import ruRecipe from '../locales/ru/recipe.json';
import ruReceipt from '../locales/ru/receipt.json';
import ruRecommendation from '../locales/ru/recommendation.json';
import ruUser from '../locales/ru/user.json';

export const SUPPORTED_LANGUAGES = ['en', 'ru'] as const;
export type SupportedLanguage = (typeof SUPPORTED_LANGUAGES)[number];

// Adding a new language: drop matching JSONs under src/locales/<code>/,
// add them to the resources map below, and append the code to
// SUPPORTED_LANGUAGES. Nothing else needs to change.
const resources = {
  en: {
    common: enCommon,
    auth: enAuth,
    errors: enErrors,
    user: enUser,
    food: enFood,
    inventory: enInventory,
    categories: enCategories,
    nutrition: enNutrition,
    recipe: enRecipe,
    receipt: enReceipt,
    recommendation: enRecommendation,
    analytics: enAnalytics,
  },
  ru: {
    common: ruCommon,
    auth: ruAuth,
    errors: ruErrors,
    user: ruUser,
    food: ruFood,
    inventory: ruInventory,
    categories: ruCategories,
    nutrition: ruNutrition,
    recipe: ruRecipe,
    receipt: ruReceipt,
    recommendation: ruRecommendation,
    analytics: ruAnalytics,
  },
} as const;

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources,
    fallbackLng: 'en',
    supportedLngs: SUPPORTED_LANGUAGES,
    defaultNS: 'common',
    ns: [
      'common',
      'auth',
      'errors',
      'user',
      'food',
      'inventory',
      'categories',
      'nutrition',
      'recipe',
      'receipt',
      'recommendation',
      'analytics',
    ],
    interpolation: { escapeValue: false },
    detection: {
      order: ['localStorage', 'navigator'],
      caches: ['localStorage'],
      lookupLocalStorage: 'nutrition-app-language',
    },
  });

export default i18n;
