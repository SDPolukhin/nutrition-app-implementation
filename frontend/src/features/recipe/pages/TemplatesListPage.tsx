import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Center,
  Container,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import { useTemplates, type RecipeTemplate } from '../api';

export function TemplatesListPage() {
  const { t } = useTranslation('recipe');
  const templates = useTemplates();

  return (
    <Container size={960}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('list.title')}</Title>
        <Button component={Link} to="/recipes/new">
          {t('list.create')}
        </Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('list.subtitle')}
      </Text>

      {templates.isLoading ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : templates.isError ? (
        <Alert color="red">{normalizeError(templates.error).message}</Alert>
      ) : (templates.data?.length ?? 0) === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('list.empty')}
        </Text>
      ) : (
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
          {(templates.data ?? []).map((tpl) => (
            <TemplateCard key={tpl.id} template={tpl} />
          ))}
        </SimpleGrid>
      )}
    </Container>
  );
}

function TemplateCard({ template }: { template: RecipeTemplate }) {
  const { t } = useTranslation('recipe');
  return (
    <Card withBorder padding="lg" radius="md">
      <Group justify="space-between" mb="xs">
        <Anchor component={Link} to={`/recipes/${template.id}`} fw={600}>
          {template.name}
        </Anchor>
        <Badge
          color={template.is_shared_with_family ? 'teal' : 'gray'}
          variant="light"
        >
          {template.is_shared_with_family
            ? t('list.shared_badge')
            : t('list.private_badge')}
        </Badge>
      </Group>
      <Stack gap={4}>
        <Text size="sm" c="dimmed">
          {t('list.constraints_count', { count: template.constraints.length })}
        </Text>
      </Stack>
      <Group mt="sm">
        <Anchor component={Link} to={`/recipes/${template.id}/cook`} size="sm">
          {t('detail.cook')} →
        </Anchor>
      </Group>
    </Card>
  );
}
