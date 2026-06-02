import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ActionIcon,
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Center,
  Group,
  Loader,
  ScrollArea,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from '@mantine/core';

import { normalizeError } from '../../../lib/errors';
import { useCategories } from '../../category/api';
import { round1, round2 } from '../../../lib/format';
import type { BreakdownMode, CostByCategory, NutritionByCategory } from '../api';
import {
  buildAnalyticsTree,
  colorFor,
  computeSlices,
  UNCATEGORIZED_ID,
  type AnalyticsNode,
  type MetricKey,
} from './analyticsTree';
import { CategoryFoodsModal } from './CategoryFoodsModal';
import { MetricDonut } from './MetricDonut';

interface CategoryBreakdownCardProps {
  cost: CostByCategory | undefined;
  nutrition: NutritionByCategory | undefined;
  isLoading: boolean;
  error: unknown;
  // The same window the donuts visualize — passed through to the
  // "info" modal so the foods it lists match the donut totals.
  start: string;
  end: string;
  // Owned by AnalyticsPage so the donuts, the info modal, and any
  // other component on the page (future) can stay in lock-step.
  breakdownMode: BreakdownMode;
  onBreakdownModeChange: (mode: BreakdownMode) => void;
}

// Drives the cost / protein / carbs / fat donuts as one card. The
// four charts share expand / hide state and a single legend, so
// drilling into "Meat" propagates to every donut at once.
export function CategoryBreakdownCard({
  cost,
  nutrition,
  isLoading,
  error,
  start,
  end,
  breakdownMode,
  onBreakdownModeChange,
}: CategoryBreakdownCardProps) {
  const { t } = useTranslation('analytics');
  const categories = useCategories();
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [hidden, setHidden] = useState<Set<string>>(() => new Set());
  // null id is encoded into the modal as the "Uncategorized" bucket;
  // we keep both the id and the name in state so the modal title can
  // render before the data fetch resolves.
  const [infoTarget, setInfoTarget] = useState<
    { id: string | null; name: string } | null
  >(null);

  const otherLabel = t('category_breakdown.other_slice');
  const uncategorizedLabel = t('category_breakdown.uncategorized');

  const tree = useMemo(
    () =>
      buildAnalyticsTree(
        categories.data,
        cost?.categories ?? [],
        nutrition?.categories ?? [],
      ),
    [categories.data, cost, nutrition],
  );

  const slicesByMetric = useMemo(() => {
    const make = (m: MetricKey) =>
      computeSlices(tree, m, expanded, hidden, otherLabel, uncategorizedLabel);
    return {
      cost: make('cost'),
      protein: make('protein'),
      carbs: make('carbs'),
      fat: make('fat'),
    };
  }, [tree, expanded, hidden, otherLabel, uncategorizedLabel]);

  // Breadcrumb chips, sorted so the user reads them root-to-leaf.
  const breadcrumb = useMemo(() => {
    const depthByid = new Map<string, { depth: number; name: string }>();
    function walk(n: AnalyticsNode, depth: number) {
      depthByid.set(n.id, { depth, name: n.name });
      for (const c of n.children) walk(c, depth + 1);
    }
    tree.forEach((r) => walk(r, 0));
    return Array.from(expanded)
      .map((id) => {
        const meta = depthByid.get(id) ?? { depth: 0, name: id };
        const localized =
          id === UNCATEGORIZED_ID ? uncategorizedLabel : meta.name;
        return { id, depth: meta.depth, name: localized };
      })
      .sort((a, b) => a.depth - b.depth);
  }, [expanded, tree, uncategorizedLabel]);

  const collapseInclusive = (id: string) => {
    // Collapsing a parent also discards expanded descendants — otherwise
    // we'd leave orphaned expansion state hidden beneath a collapsed root.
    setExpanded((prev) => {
      const next = new Set(prev);
      const stack: AnalyticsNode[] = [];
      function find(roots: AnalyticsNode[]) {
        for (const r of roots) {
          if (r.id === id) {
            stack.push(r);
            return;
          }
          find(r.children);
        }
      }
      find(tree);
      while (stack.length) {
        const cur = stack.pop()!;
        next.delete(cur.id);
        stack.push(...cur.children);
      }
      return next;
    });
  };

  const expand = (id: string) => setExpanded((prev) => new Set(prev).add(id));

  const toggleExpand = (id: string) => {
    if (expanded.has(id)) collapseInclusive(id);
    else expand(id);
  };

  const toggleHidden = (id: string) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const reset = () => {
    setExpanded(new Set());
    setHidden(new Set());
  };

  const isClean = expanded.size === 0 && hidden.size === 0;
  const empty =
    (cost?.categories.length ?? 0) === 0 &&
    (nutrition?.categories.length ?? 0) === 0;

  return (
    <Card withBorder padding="lg" radius="md">
      <Group justify="space-between" mb="sm" wrap="nowrap">
        <Title order={4}>{t('category_breakdown.title')}</Title>
        <Group gap="xs">
          <SegmentedControl
            size="xs"
            value={breakdownMode}
            onChange={(v) => onBreakdownModeChange(v as BreakdownMode)}
            data={[
              { value: 'recipes', label: t('category_breakdown.toggle.recipes') },
              {
                value: 'ingredients',
                label: t('category_breakdown.toggle.ingredients'),
              },
            ]}
          />
          <Button
            size="compact-xs"
            variant="subtle"
            onClick={reset}
            disabled={isClean}
          >
            {t('category_breakdown.reset')}
          </Button>
        </Group>
      </Group>
      <Text c="dimmed" size="sm" mb="md">
        {t(`category_breakdown.subtitle_${breakdownMode}`)}
      </Text>

      {isLoading ? (
        <Center mih={200}>
          <Loader size="sm" />
        </Center>
      ) : error ? (
        <Alert color="red">{normalizeError(error).message}</Alert>
      ) : empty ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('category_breakdown.empty')}
        </Text>
      ) : (
        <Stack>
          {breadcrumb.length > 0 && (
            <Group gap={6}>
              <Text size="xs" c="dimmed">
                {t('category_breakdown.expanded_label')}:
              </Text>
              {breadcrumb.map((b) => (
                <Badge
                  key={b.id}
                  variant="light"
                  rightSection={
                    <ActionIcon
                      size="xs"
                      variant="transparent"
                      onClick={() => collapseInclusive(b.id)}
                      aria-label={t('category_breakdown.collapse', { name: b.name })}
                    >
                      ×
                    </ActionIcon>
                  }
                >
                  {b.name}
                </Badge>
              ))}
            </Group>
          )}

          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} spacing="md">
            <MetricDonut
              title={t('category_breakdown.metrics.cost')}
              unit={t('category_breakdown.units.currency')}
              slices={slicesByMetric.cost}
              onSliceClick={(id) => expand(id)}
            />
            <MetricDonut
              title={t('category_breakdown.metrics.protein')}
              unit={t('category_breakdown.units.grams')}
              slices={slicesByMetric.protein}
              onSliceClick={(id) => expand(id)}
            />
            <MetricDonut
              title={t('category_breakdown.metrics.carbs')}
              unit={t('category_breakdown.units.grams')}
              slices={slicesByMetric.carbs}
              onSliceClick={(id) => expand(id)}
            />
            <MetricDonut
              title={t('category_breakdown.metrics.fat')}
              unit={t('category_breakdown.units.grams')}
              slices={slicesByMetric.fat}
              onSliceClick={(id) => expand(id)}
            />
          </SimpleGrid>

          <SharedLegend
            tree={tree}
            expanded={expanded}
            hidden={hidden}
            onToggleExpanded={toggleExpand}
            onToggleHidden={toggleHidden}
            onShowInfo={(id, name) => setInfoTarget({ id, name })}
          />
        </Stack>
      )}
      <CategoryFoodsModal
        opened={infoTarget !== null}
        onClose={() => setInfoTarget(null)}
        categoryId={infoTarget?.id ?? null}
        categoryName={infoTarget?.name ?? ''}
        start={start}
        end={end}
        breakdownMode={breakdownMode}
      />
    </Card>
  );
}

interface SharedLegendProps {
  tree: AnalyticsNode[];
  expanded: Set<string>;
  hidden: Set<string>;
  onToggleExpanded: (id: string) => void;
  onToggleHidden: (id: string) => void;
  // Real category id for normal rows; null when the row is the
  // synthetic Uncategorized bucket (backend treats missing param == None).
  onShowInfo: (id: string | null, displayName: string) => void;
}

function SharedLegend({
  tree,
  expanded,
  hidden,
  onToggleExpanded,
  onToggleHidden,
  onShowInfo,
}: SharedLegendProps) {
  const { t } = useTranslation('analytics');

  function renderNode(
    node: AnalyticsNode,
    rootIndex: number,
    depth: number,
  ): React.ReactNode {
    const hasChildren = node.children.length > 0;
    const isExpanded = expanded.has(node.id);
    const isHidden = hidden.has(node.id);
    const color = colorFor(rootIndex, depth);
    const displayName =
      node.id === UNCATEGORIZED_ID
        ? t('category_breakdown.uncategorized')
        : node.name;

    return (
      <Box key={node.id}>
        <Group
          gap="xs"
          wrap="nowrap"
          py={2}
          style={{
            paddingLeft: depth * 16,
            opacity: isHidden ? 0.45 : 1,
            textDecoration: isHidden ? 'line-through' : undefined,
          }}
        >
          {hasChildren ? (
            <ActionIcon
              size="xs"
              variant="subtle"
              onClick={() => onToggleExpanded(node.id)}
              aria-label={
                isExpanded
                  ? t('category_breakdown.collapse', { name: displayName })
                  : t('category_breakdown.expand', { name: displayName })
              }
            >
              {isExpanded ? '▾' : '▸'}
            </ActionIcon>
          ) : (
            <Box w={20} />
          )}
          <Box
            w={10}
            h={10}
            style={{ background: color, borderRadius: 2, flexShrink: 0 }}
          />
          <Text size="sm" style={{ flex: 1, minWidth: 120 }}>
            {displayName}
          </Text>
          <Text size="xs" c="dimmed" w={70} ta="right">
            {round2(node.subtree.cost)}
          </Text>
          <Text size="xs" c="dimmed" w={60} ta="right">
            {round1(node.subtree.protein)} g
          </Text>
          <Text size="xs" c="dimmed" w={60} ta="right">
            {round1(node.subtree.carbs)} g
          </Text>
          <Text size="xs" c="dimmed" w={60} ta="right">
            {round1(node.subtree.fat)} g
          </Text>
          <ActionIcon
            size="xs"
            variant="subtle"
            onClick={() =>
              onShowInfo(
                node.id === UNCATEGORIZED_ID ? null : node.id,
                displayName,
              )
            }
            aria-label={t('category_breakdown.info_button', { name: displayName })}
          >
            ⓘ
          </ActionIcon>
          <ActionIcon
            size="xs"
            variant="subtle"
            color={isHidden ? 'teal' : 'red'}
            onClick={() => onToggleHidden(node.id)}
            aria-label={
              isHidden
                ? t('category_breakdown.show', { name: displayName })
                : t('category_breakdown.hide', { name: displayName })
            }
          >
            {isHidden ? '+' : '×'}
          </ActionIcon>
        </Group>
        {/* Only render children when this node is explicitly expanded —
            keeps the legend short when the user is looking at the top
            level (matches the donuts' own drill-in behavior). */}
        {isExpanded &&
          node.children.map((c) => renderNode(c, rootIndex, depth + 1))}
      </Box>
    );
  }

  return (
    <Stack gap={4}>
      {/* Column headers — only shown on the legend, donuts have their own titles. */}
      <Group gap="xs" wrap="nowrap" py={2} pl={20 + 16}>
        <Text size="xs" fw={600} c="dimmed" style={{ flex: 1, minWidth: 120 }}>
          {t('category_breakdown.legend.category')}
        </Text>
        <Text size="xs" fw={600} c="dimmed" w={70} ta="right">
          {t('category_breakdown.legend.cost')}
        </Text>
        <Text size="xs" fw={600} c="dimmed" w={60} ta="right">
          {t('category_breakdown.legend.protein')}
        </Text>
        <Text size="xs" fw={600} c="dimmed" w={60} ta="right">
          {t('category_breakdown.legend.carbs')}
        </Text>
        <Text size="xs" fw={600} c="dimmed" w={60} ta="right">
          {t('category_breakdown.legend.fat')}
        </Text>
        {/* Two trailing 28px gutters: one for the info button, one for hide/show. */}
        <Box w={28} />
        <Box w={28} />
      </Group>
      <ScrollArea.Autosize mah={260}>
        <Stack gap={0}>
          {tree.map((root, idx) => renderNode(root, idx, 0))}
        </Stack>
      </ScrollArea.Autosize>
    </Stack>
  );
}
