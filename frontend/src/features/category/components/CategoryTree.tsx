import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ActionIcon, Anchor, Box, Group, Stack, Text } from '@mantine/core';

import type { CategoryTreeNode } from '../api';

interface CategoryTreeProps {
  forest: CategoryTreeNode[];
  onAddChild: (parent: CategoryTreeNode) => void;
  onEdit: (node: CategoryTreeNode) => void;
  onDelete: (node: CategoryTreeNode) => void;
}

export function CategoryTree({
  forest,
  onAddChild,
  onEdit,
  onDelete,
}: CategoryTreeProps) {
  return (
    <Stack gap={0}>
      {forest.map((node) => (
        <CategoryRow
          key={node.id}
          node={node}
          depth={0}
          onAddChild={onAddChild}
          onEdit={onEdit}
          onDelete={onDelete}
        />
      ))}
    </Stack>
  );
}

function CategoryRow({
  node,
  depth,
  onAddChild,
  onEdit,
  onDelete,
}: {
  node: CategoryTreeNode;
  depth: number;
} & Omit<CategoryTreeProps, 'forest'>) {
  const { t } = useTranslation('categories');
  const [expanded, setExpanded] = useState(true);
  const hasChildren = node.children.length > 0;

  return (
    <>
      <Group
        wrap="nowrap"
        gap="sm"
        py={6}
        style={{
          paddingLeft: 8 + depth * 24,
          borderBottom: '1px solid var(--mantine-color-default-border)',
        }}
      >
        <ActionIcon
          variant="subtle"
          size="sm"
          aria-label={
            hasChildren ? (expanded ? t('tree.collapse') : t('tree.expand')) : ''
          }
          onClick={() => hasChildren && setExpanded((e) => !e)}
          style={{ visibility: hasChildren ? 'visible' : 'hidden' }}
        >
          {expanded ? '▾' : '▸'}
        </ActionIcon>
        <Box style={{ flex: 1 }}>
          <Text fw={500}>{node.name}</Text>
        </Box>
        <Anchor component={Link} to={`/categories/${node.id}`} size="sm">
          {t('tree.view_foods')}
        </Anchor>
        <ActionIcon
          variant="subtle"
          size="sm"
          aria-label={t('tree.add_child')}
          onClick={() => onAddChild(node)}
        >
          +
        </ActionIcon>
        <ActionIcon
          variant="subtle"
          size="sm"
          aria-label={t('tree.edit')}
          onClick={() => onEdit(node)}
        >
          ✎
        </ActionIcon>
        <ActionIcon
          variant="subtle"
          size="sm"
          color="red"
          aria-label={t('tree.delete')}
          onClick={() => onDelete(node)}
        >
          ×
        </ActionIcon>
      </Group>
      {hasChildren && expanded && (
        <Stack gap={0}>
          {node.children.map((child) => (
            <CategoryRow
              key={child.id}
              node={child}
              depth={depth + 1}
              onAddChild={onAddChild}
              onEdit={onEdit}
              onDelete={onDelete}
            />
          ))}
        </Stack>
      )}
    </>
  );
}
