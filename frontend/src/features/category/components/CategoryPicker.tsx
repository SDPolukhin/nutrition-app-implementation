import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Alert,
  Badge,
  Box,
  Button,
  Divider,
  Group,
  Loader,
  Popover,
  ScrollArea,
  Stack,
  Text,
  UnstyledButton,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import {
  type CategoryTreeNode,
  useCategories,
  useSuggestCategories,
} from '../api';

export interface CategoryPickerProps {
  // Used to query the backend suggester for the top matches. Pass the
  // food's display name from the parent form/page.
  foodName: string;
  value: string | null;
  onChange: (id: string | null) => void;
  placeholder?: string;
  // Visible label rendered above the target button. Optional so the
  // picker can be embedded inside a parent that already labels it.
  label?: string;
}

// Popup category picker. The target button shows the current selection;
// clicking opens a Popover with:
//   - Suggested rows (top matches from the backend's two-stage ranker)
//   - A collapsible hierarchical tree of every family category
//
// The tree starts collapsed (only top-level roots visible), so a deep
// taxonomy doesn't dump every leaf into the user's face at once. Each
// row is two click targets: the chevron toggles expand/collapse, the
// label commits the selection and closes the popup.
export function CategoryPicker({
  foodName,
  value,
  onChange,
  placeholder,
  label,
}: CategoryPickerProps) {
  const { t: tCategories } = useTranslation('categories');
  const categories = useCategories();
  const trimmedName = foodName.trim();
  const suggestionsQuery = useSuggestCategories(
    trimmedName,
    trimmedName.length >= 3,
  );
  const [opened, setOpened] = useState(false);

  const nameById = useMemo(
    () => buildNameIndex(categories.data ?? []),
    [categories.data],
  );

  if (categories.isLoading) {
    return <Loader size="sm" />;
  }
  if (categories.isError) {
    return (
      <Alert color="red">{normalizeError(categories.error).message}</Alert>
    );
  }

  const suggestions = suggestionsQuery.data?.suggestions ?? [];
  const selectedLabel = value
    ? (nameById.get(value) ?? value)
    : (placeholder ?? tCategories('list.title'));

  const pick = (id: string) => {
    onChange(id);
    setOpened(false);
  };

  return (
    <Stack gap={4}>
      {label && (
        <Text size="sm" fw={500}>
          {label}
        </Text>
      )}
      <Popover
        opened={opened}
        onChange={setOpened}
        position="bottom-start"
        withinPortal
        width="target"
        trapFocus
      >
        <Popover.Target>
          <Button
            variant="default"
            justify="space-between"
            fullWidth
            rightSection={<Text size="xs">▾</Text>}
            onClick={() => setOpened((o) => !o)}
            color={value ? undefined : 'gray'}
            styles={{ label: { fontWeight: 400, color: value ? undefined : 'var(--mantine-color-placeholder)' } }}
          >
            {selectedLabel}
          </Button>
        </Popover.Target>
        <Popover.Dropdown p={0}>
          <ScrollArea.Autosize mah={420}>
            <Stack gap={4} p="sm">
              {suggestions.length > 0 && (
                <>
                  <Text size="xs" c="dimmed" fw={600} tt="uppercase">
                    {tCategories('suggest.group_suggested')}
                  </Text>
                  {suggestions.map((s) => (
                    <UnstyledButton
                      key={s.category_id}
                      onClick={() => pick(s.category_id)}
                      px="xs"
                      py={6}
                      style={{
                        borderRadius: 4,
                        background:
                          s.category_id === value
                            ? 'var(--mantine-color-default-hover)'
                            : undefined,
                      }}
                    >
                      <Group justify="space-between" wrap="nowrap">
                        <Text size="sm">{s.path}</Text>
                        <Badge size="xs" variant="light">
                          {Math.round(s.confidence * 100)}%
                        </Badge>
                      </Group>
                    </UnstyledButton>
                  ))}
                  <Divider my={4} />
                </>
              )}
              <Text size="xs" c="dimmed" fw={600} tt="uppercase">
                {tCategories('suggest.group_all')}
              </Text>
              {(categories.data ?? []).length === 0 ? (
                <Text size="sm" c="dimmed">
                  {tCategories('list.empty')}
                </Text>
              ) : (
                (categories.data ?? []).map((node) => (
                  <TreeRow
                    key={node.id}
                    node={node}
                    depth={0}
                    selectedId={value}
                    onPick={pick}
                  />
                ))
              )}
            </Stack>
          </ScrollArea.Autosize>
        </Popover.Dropdown>
      </Popover>
    </Stack>
  );
}

// Recursive tree row. Each row has two interactive targets:
//   - chevron (left): toggles expand/collapse; no selection side-effect
//   - label area : commits selection (calls ``onPick``)
// Starts collapsed by default; the user expands only the branches they
// care about. Matches the look-and-feel of CategoryTree.tsx on the
// admin page so the two stay visually consistent.
function TreeRow({
  node,
  depth,
  selectedId,
  onPick,
}: {
  node: CategoryTreeNode;
  depth: number;
  selectedId: string | null;
  onPick: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const hasChildren = node.children.length > 0;
  const isSelected = node.id === selectedId;

  return (
    <Box>
      <Group
        wrap="nowrap"
        gap={4}
        style={{ paddingLeft: 4 + depth * 16 }}
      >
        <UnstyledButton
          aria-hidden={!hasChildren}
          onClick={() => hasChildren && setExpanded((e) => !e)}
          style={{
            width: 18,
            visibility: hasChildren ? 'visible' : 'hidden',
            textAlign: 'center',
            cursor: hasChildren ? 'pointer' : 'default',
          }}
        >
          <Text size="xs">{expanded ? '▾' : '▸'}</Text>
        </UnstyledButton>
        <UnstyledButton
          onClick={() => onPick(node.id)}
          px="xs"
          py={4}
          style={{
            flex: 1,
            borderRadius: 4,
            background: isSelected
              ? 'var(--mantine-color-default-hover)'
              : undefined,
          }}
        >
          <Text size="sm" fw={isSelected ? 500 : 400}>
            {node.name}
          </Text>
        </UnstyledButton>
      </Group>
      {hasChildren && expanded && (
        <Box>
          {node.children.map((child) => (
            <TreeRow
              key={child.id}
              node={child}
              depth={depth + 1}
              selectedId={selectedId}
              onPick={onPick}
            />
          ))}
        </Box>
      )}
    </Box>
  );
}

function buildNameIndex(forest: CategoryTreeNode[]): Map<string, string> {
  const out = new Map<string, string>();
  const walk = (nodes: CategoryTreeNode[]) => {
    for (const n of nodes) {
      out.set(n.id, n.name);
      if (n.children.length) walk(n.children);
    }
  };
  walk(forest);
  return out;
}
