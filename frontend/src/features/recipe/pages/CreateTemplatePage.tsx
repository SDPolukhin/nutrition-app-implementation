import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button, Container, Group, Title } from '@mantine/core';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import { useCreateTemplate } from '../api';
import { TemplateForm } from '../components/TemplateForm';

export function CreateTemplatePage() {
  const { t } = useTranslation('recipe');
  const navigate = useNavigate();
  const create = useCreateTemplate();
  const [submitting, setSubmitting] = useState(false);

  return (
    <Container size={760}>
      <Group mb="md">
        <Button variant="subtle" component={Link} to="/recipes">
          ← {t('detail.back')}
        </Button>
        <Title order={2}>{t('form.create_title')}</Title>
      </Group>
      <TemplateForm
        mode="create"
        submitting={submitting}
        onSubmit={async (body) => {
          setSubmitting(true);
          try {
            const created = await create.mutateAsync(body);
            showSuccessToast(t('form.created'));
            navigate(`/recipes/${created.id}`);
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
