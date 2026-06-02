import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Stack,
  Title,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { usePrepareDish, useTemplate, useValidateTemplate } from '../api';
import { useDebouncedValue } from '@mantine/hooks';
import {
  DishPreparationForm,
  emptyDishPreparationDraft,
  isDishPreparationReady,
  validIngredientsFromDraft,
  type DishPreparationDraft,
} from '../components/DishPreparationForm';

export function CookingPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('recipe');
  const navigate = useNavigate();
  const template = useTemplate(id);
  const prepare = usePrepareDish(id);

  const [draft, setDraft] = useState<DishPreparationDraft>(() =>
    emptyDishPreparationDraft(),
  );
  const [submitting, setSubmitting] = useState(false);

  // Re-read validation here just for the submit-button colour cue (the
  // DishPreparationForm renders its own ValidationPanel inline).
  const validIngredients = validIngredientsFromDraft(draft);
  const [debouncedIngredients] = useDebouncedValue(validIngredients, 400);
  const validation = useValidateTemplate(
    id,
    debouncedIngredients,
    debouncedIngredients.length > 0,
  );

  if (template.isLoading) {
    return (
      <Center mih="40vh">
        <Loader />
      </Center>
    );
  }
  if (template.isError || !template.data) {
    return (
      <Container size={720}>
        <Alert color="red">{normalizeError(template.error).message}</Alert>
      </Container>
    );
  }
  const tpl = template.data;

  const canSubmit = isDishPreparationReady(draft);
  const submitColor =
    validation.data == null
      ? undefined
      : validation.data.valid
        ? 'teal'
        : 'orange';

  const onSubmit = async () => {
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      const result = await prepare.mutateAsync({
        ingredients: validIngredients,
        total_weight_grams: Number(draft.total_weight_grams),
      });
      showSuccessToast(t('cook.prepared'));
      navigate(`/foods/${result.food_type_id}`);
    } catch (err) {
      showErrorToast(err);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Container size={960}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to={`/recipes/${id}`}>
          ← {t('cook.back')}
        </Button>
        <Title order={2}>{t('cook.title', { name: tpl.name })}</Title>
      </Group>

      <Stack>
        <DishPreparationForm
          templateId={id}
          value={draft}
          onChange={setDraft}
          layout="grid"
        />
        <Group justify="flex-end">
          <Button
            loading={submitting}
            disabled={!canSubmit}
            color={submitColor}
            onClick={() => void onSubmit()}
          >
            {t('cook.prepare')}
          </Button>
        </Group>
      </Stack>
    </Container>
  );
}
