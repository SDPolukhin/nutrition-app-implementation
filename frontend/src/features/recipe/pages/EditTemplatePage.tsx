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
  Title,
} from '@mantine/core';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useTemplate, useUpdateTemplate } from '../api';
import { TemplateForm } from '../components/TemplateForm';

export function EditTemplatePage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('recipe');
  const navigate = useNavigate();
  const template = useTemplate(id);
  const update = useUpdateTemplate(id);
  const [submitting, setSubmitting] = useState(false);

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

  return (
    <Container size={760}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to={`/recipes/${id}`}>
          ← {t('detail.back')}
        </Button>
        <Title order={2}>{t('form.edit_title')}</Title>
      </Group>
      <TemplateForm
        mode="edit"
        initial={template.data}
        submitting={submitting}
        onSubmit={async (body) => {
          setSubmitting(true);
          try {
            await update.mutateAsync(body);
            showSuccessToast(t('form.saved'));
            navigate(`/recipes/${id}`);
          } catch (err) {
            showErrorToast(err);
          } finally {
            setSubmitting(false);
          }
        }}
      />
    </Container>
  );
}
