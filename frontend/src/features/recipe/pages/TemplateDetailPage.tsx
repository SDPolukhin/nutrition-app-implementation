import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Badge,
  Button,
  Card,
  Center,
  Container,
  Divider,
  Group,
  Loader,
  Paper,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import { useCategories } from '../../category/api';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useDeleteTemplate,
  useShareTemplate,
  useTemplate,
} from '../api';

export function TemplateDetailPage() {
  const { id = '' } = useParams<{ id: string }>();
  const { t } = useTranslation('recipe');
  const navigate = useNavigate();
  const template = useTemplate(id);
  const remove = useDeleteTemplate();
  const share = useShareTemplate(id);
  const categories = useCategories();

  const nameOf = (categoryId: string): string => {
    const find = (forest: { id: string; name: string; children: typeof forest }[]): string | null => {
      for (const node of forest) {
        if (node.id === categoryId) return node.name;
        const inner = find(node.children);
        if (inner) return inner;
      }
      return null;
    };
    return find(categories.data ?? []) ?? categoryId.slice(0, 8);
  };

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

  const onDelete = async () => {
    if (!window.confirm(t('detail.delete_confirm', { name: tpl.name }))) return;
    try {
      await remove.mutateAsync(id);
      showSuccessToast(t('detail.deleted'));
      navigate('/recipes');
    } catch (err) {
      showErrorToast(err);
    }
  };

  const onShare = async () => {
    try {
      await share.mutateAsync();
      showSuccessToast(t('detail.shared_now'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md">
        <Group>
          <Button variant="subtle" component={Link} to="/recipes">
            ← {t('detail.back')}
          </Button>
          <Title order={2}>{tpl.name}</Title>
          {tpl.category_id && (
            <Badge
              variant="light"
              component={Link}
              to={`/categories/${tpl.category_id}`}
              style={{ cursor: 'pointer' }}
            >
              {nameOf(tpl.category_id)}
            </Badge>
          )}
          {tpl.is_shared_with_family && (
            <Badge color="teal" variant="light">
              {t('detail.shared')}
            </Badge>
          )}
        </Group>
        <Group>
          <Button
            variant="default"
            component={Link}
            to={`/recipes/${id}/edit`}
          >
            {t('detail.edit')}
          </Button>
          {!tpl.is_shared_with_family && (
            <Button variant="default" onClick={() => void onShare()}>
              {t('detail.share')}
            </Button>
          )}
          <Button color="red" variant="subtle" onClick={() => void onDelete()}>
            {t('detail.delete')}
          </Button>
          <Button component={Link} to={`/recipes/${id}/cook`}>
            {t('detail.cook')}
          </Button>
        </Group>
      </Group>

      <Title order={4} mt="lg" mb="sm">
        {t('detail.instructions_section')}
      </Title>
      <Paper withBorder p="md" radius="md" mb="lg">
        <Text style={{ whiteSpace: 'pre-wrap' }}>
          {tpl.instructions || (
            <Text component="span" c="dimmed">
              {t('detail.no_instructions')}
            </Text>
          )}
        </Text>
      </Paper>

      <Divider my="lg" />

      <Title order={4} mb="sm">
        {t('detail.constraints_section')}
      </Title>
      {tpl.constraints.length === 0 ? (
        <Text c="dimmed">{t('detail.no_constraints')}</Text>
      ) : (
        <Stack gap="xs">
          {tpl.constraints.map((c) => (
            <Card key={c.id} withBorder padding="sm" radius="md">
              <Group justify="space-between">
                <Group gap="xs">
                  <Text fw={500}>{nameOf(c.category_id)}</Text>
                  {c.is_required && (
                    <Badge size="xs" variant="outline">
                      {t('constraint.required_short')}
                    </Badge>
                  )}
                </Group>
                <Text size="sm" c="dimmed">
                  {t('constraint.min_max', {
                    min: Math.round(c.min_fraction * 100),
                    max: Math.round(c.max_fraction * 100),
                  })}
                </Text>
              </Group>
            </Card>
          ))}
        </Stack>
      )}
    </Container>
  );
}
