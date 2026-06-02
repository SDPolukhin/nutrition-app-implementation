import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Button,
  Center,
  Container,
  Group,
  Loader,
  Paper,
  Text,
  Title,
} from '@mantine/core';
import { normalizeError } from '../../../lib/errors';
import { showErrorToast, showSuccessToast } from '../../../lib/notifications';
import {
  useCategories,
  useDeleteCategory,
  type CategoryTreeNode,
} from '../api';
import { CategoryFormModal } from '../components/CategoryFormModal';
import { CategoryTree } from '../components/CategoryTree';

type ModalState =
  | { kind: 'closed' }
  | { kind: 'create'; parentId: string | null }
  | { kind: 'edit'; category: CategoryTreeNode };

export function CategoriesPage() {
  const { t } = useTranslation('categories');
  const tree = useCategories();
  const remove = useDeleteCategory();
  const [modal, setModal] = useState<ModalState>({ kind: 'closed' });

  const onDelete = async (node: CategoryTreeNode) => {
    if (!window.confirm(t('form.delete_confirm', { name: node.name }))) return;
    try {
      await remove.mutateAsync(node.id);
      showSuccessToast(t('form.deleted'));
    } catch (err) {
      showErrorToast(err);
    }
  };

  return (
    <Container size={760}>
      <Group justify="space-between" mb="md">
        <Title order={2}>{t('list.title')}</Title>
        <Button onClick={() => setModal({ kind: 'create', parentId: null })}>
          {t('list.create_root')}
        </Button>
      </Group>
      <Text c="dimmed" mb="lg">
        {t('list.subtitle')}
      </Text>

      {tree.isLoading ? (
        <Center mih="20vh">
          <Loader />
        </Center>
      ) : tree.isError ? (
        <Alert color="red">{normalizeError(tree.error).message}</Alert>
      ) : tree.data && tree.data.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('list.empty')}
        </Text>
      ) : (
        <Paper withBorder radius="md">
          <CategoryTree
            forest={tree.data ?? []}
            onAddChild={(parent) =>
              setModal({ kind: 'create', parentId: parent.id })
            }
            onEdit={(node) => setModal({ kind: 'edit', category: node })}
            onDelete={(node) => void onDelete(node)}
          />
        </Paper>
      )}

      {modal.kind === 'create' && (
        <CategoryFormModal
          mode="create"
          opened
          onClose={() => setModal({ kind: 'closed' })}
          initialParentId={modal.parentId}
        />
      )}
      {modal.kind === 'edit' && (
        <CategoryFormModal
          mode="edit"
          opened
          onClose={() => setModal({ kind: 'closed' })}
          category={modal.category}
        />
      )}
    </Container>
  );
}
