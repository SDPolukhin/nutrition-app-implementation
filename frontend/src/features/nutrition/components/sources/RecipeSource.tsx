import { useTranslation } from 'react-i18next';
import { Stack, Text } from '@mantine/core';

import { TemplateSelect } from '../../../recipe/components/TemplateSelect';
import {
  DishPreparationForm,
  emptyDishPreparationDraft,
  type DishPreparationDraft,
} from '../../../recipe/components/DishPreparationForm';

export interface RecipeDraft {
  template_id: string;
  preparation: DishPreparationDraft;
}

export function emptyRecipeDraft(): RecipeDraft {
  return { template_id: '', preparation: emptyDishPreparationDraft() };
}

export function isRecipeDraftReady(d: RecipeDraft): boolean {
  if (!d.template_id) return false;
  const valid = d.preparation.ingredients.filter(
    (i) => i.food_item_id && i.quantity_grams > 0,
  );
  return (
    valid.length > 0 &&
    typeof d.preparation.total_weight_grams === 'number' &&
    d.preparation.total_weight_grams > 0
  );
}

interface RecipeSourceProps {
  value: RecipeDraft;
  onChange: (next: RecipeDraft) => void;
}

// Recipe-preparation flow inline in the meal-log modal. Reuses
// TemplateSelect (new) + DishPreparationForm (extracted from CookingPage)
// so we keep one place for ingredient-row UX. The actual /prepare POST is
// fired on meal-log submit by LogMealModal, not here.
export function RecipeSource({ value, onChange }: RecipeSourceProps) {
  const { t } = useTranslation('nutrition');

  return (
    <Stack gap="xs">
      <TemplateSelect
        label={t('log.recipe.template')}
        required
        value={value.template_id || null}
        onChange={(templateId) =>
          onChange({ ...value, template_id: templateId ?? '' })
        }
      />
      <Text size="xs" c="dimmed">
        {t('log.recipe.help')}
      </Text>
      {value.template_id && (
        <DishPreparationForm
          templateId={value.template_id}
          value={value.preparation}
          onChange={(prep) => onChange({ ...value, preparation: prep })}
          layout="stacked"
        />
      )}
    </Stack>
  );
}
