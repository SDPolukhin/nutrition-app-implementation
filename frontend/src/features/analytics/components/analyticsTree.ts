/**
 * Shared tree-building and slice-computing utilities for the category
 * analytics donuts. Pure (no React, no Mantine) so the same logic can be
 * unit-tested and reused across the cost / protein / carbs / fat charts
 * without duplication.
 */
import type { CategoryTreeNode } from '../../category/api';

export type MetricKey = 'cost' | 'protein' | 'carbs' | 'fat';

export const UNCATEGORIZED_ID = '__uncategorized__';
export const DIRECT_SUFFIX = '__direct__';

export type MetricValues = Record<MetricKey, number>;

export interface AnalyticsNode {
  id: string;
  name: string;
  parent_id: string | null;
  direct: MetricValues;
  subtree: MetricValues;
  children: AnalyticsNode[];
}

export interface VisibleSlice {
  id: string;
  label: string;
  value: number;
  // Index of the root ancestor — drives the color palette so a subtree
  // reads as one coherent band on every donut.
  rootIndex: number;
  depth: number;
  // The category id this slice represents (real id, UNCATEGORIZED_ID,
  // or null for the "Parent (other)" pseudo-slice).
  clickableId: string | null;
  canExpand: boolean;
}

interface RawRow {
  category_id?: string | null;
  parent_category_id?: string | null;
  name: string;
  values: MetricValues;
}

function zeros(): MetricValues {
  return { cost: 0, protein: 0, carbs: 0, fat: 0 };
}

function add(a: MetricValues, b: MetricValues): MetricValues {
  return {
    cost: a.cost + b.cost,
    protein: a.protein + b.protein,
    carbs: a.carbs + b.carbs,
    fat: a.fat + b.fat,
  };
}

function any(v: MetricValues): boolean {
  return v.cost > 0 || v.protein > 0 || v.carbs > 0 || v.fat > 0;
}

/**
 * Combine cost rows and nutrition rows into a single per-category map
 * before tree-building. Each row contributes its own metric subset; we
 * fill the others with zero so the unified ``MetricValues`` shape holds.
 */
export function combineRows(
  cost: { category_id?: string | null; name: string; total_cost: number }[],
  nutrition: {
    category_id?: string | null;
    name: string;
    protein: number;
    carbs: number;
    fat: number;
  }[],
): { categorized: Map<string, RawRow>; uncategorized: MetricValues; nameById: Map<string, string> } {
  const categorized = new Map<string, RawRow>();
  const nameById = new Map<string, string>();
  const uncategorized: MetricValues = zeros();

  for (const r of cost) {
    if (r.category_id == null) {
      uncategorized.cost += r.total_cost;
    } else {
      const existing = categorized.get(r.category_id);
      if (existing) existing.values.cost += r.total_cost;
      else {
        categorized.set(r.category_id, {
          category_id: r.category_id,
          name: r.name,
          values: { ...zeros(), cost: r.total_cost },
        });
      }
      nameById.set(r.category_id, r.name);
    }
  }
  for (const r of nutrition) {
    if (r.category_id == null) {
      uncategorized.protein += r.protein;
      uncategorized.carbs += r.carbs;
      uncategorized.fat += r.fat;
    } else {
      const existing = categorized.get(r.category_id);
      if (existing) {
        existing.values.protein += r.protein;
        existing.values.carbs += r.carbs;
        existing.values.fat += r.fat;
      } else {
        categorized.set(r.category_id, {
          category_id: r.category_id,
          name: r.name,
          values: {
            cost: 0,
            protein: r.protein,
            carbs: r.carbs,
            fat: r.fat,
          },
        });
      }
      nameById.set(r.category_id, r.name);
    }
  }

  return { categorized, uncategorized, nameById };
}

/**
 * Build a forest of AnalyticsNodes by walking the family's category
 * tree and attaching per-node direct values from the combined cost +
 * nutrition rows. Subtree values are computed by post-order summation.
 * Rows referencing categories absent from the tree become synthetic
 * roots so no data silently disappears.
 */
export function buildAnalyticsTree(
  forest: CategoryTreeNode[] | undefined,
  cost: { category_id?: string | null; name: string; total_cost: number }[],
  nutrition: {
    category_id?: string | null;
    name: string;
    protein: number;
    carbs: number;
    fat: number;
  }[],
): AnalyticsNode[] {
  const { categorized, uncategorized } = combineRows(cost, nutrition);

  function convert(node: CategoryTreeNode): AnalyticsNode {
    const children = node.children.map(convert);
    const raw = categorized.get(node.id);
    const direct = raw ? raw.values : zeros();
    let subtree = { ...direct };
    for (const c of children) subtree = add(subtree, c.subtree);
    return {
      id: node.id,
      name: node.name,
      parent_id: node.parent_category_id,
      direct,
      subtree,
      children,
    };
  }

  const roots = (forest ?? []).map(convert);

  // Collect every category id present anywhere in the tree we built so
  // we can append rows that reference categories the family tree didn't
  // include (likely a cache lag between /categories and the metric fetch).
  const knownIds = new Set<string>();
  function visit(n: AnalyticsNode): void {
    knownIds.add(n.id);
    n.children.forEach(visit);
  }
  roots.forEach(visit);
  for (const [id, raw] of categorized) {
    if (!knownIds.has(id)) {
      roots.push({
        id,
        name: raw.name,
        parent_id: null,
        direct: { ...raw.values },
        subtree: { ...raw.values },
        children: [],
      });
    }
  }

  if (any(uncategorized)) {
    roots.push({
      id: UNCATEGORIZED_ID,
      name: UNCATEGORIZED_ID, // resolved to localized string in the renderer
      parent_id: null,
      direct: { ...uncategorized },
      subtree: { ...uncategorized },
      children: [],
    });
  }

  // Stable order: largest cost first at every level. (Cost is the most
  // user-facing metric and the legend uses the same order across donuts,
  // so a single sort key keeps everything aligned.)
  sortBy(roots, 'cost');
  return roots;
}

function sortBy(nodes: AnalyticsNode[], key: MetricKey): void {
  nodes.sort((a, b) => b.subtree[key] - a.subtree[key]);
  for (const n of nodes) sortBy(n.children, key);
}

/**
 * Walk the forest with the user's expand/hide state and a metric key
 * to produce the slice list for one donut. Pseudo-slices ("Parent
 * (other)") are emitted when an expanded parent also has direct value
 * of its own, so the parent's own contribution doesn't disappear into
 * the children's slices.
 */
export function computeSlices(
  roots: AnalyticsNode[],
  metric: MetricKey,
  expanded: Set<string>,
  hidden: Set<string>,
  otherLabel: string,
  uncategorizedLabel: string,
): VisibleSlice[] {
  const slices: VisibleSlice[] = [];

  roots.forEach((root, rootIndex) => {
    if (hidden.has(root.id)) return;
    walk(root, rootIndex, 0);
  });

  function walk(node: AnalyticsNode, rootIndex: number, depth: number): void {
    if (hidden.has(node.id)) return;
    if (node.subtree[metric] <= 0) return;

    const displayName =
      node.id === UNCATEGORIZED_ID ? uncategorizedLabel : node.name;

    const visibleChildren = node.children.filter(
      (c) => c.subtree[metric] > 0 && !hidden.has(c.id),
    );

    if (!expanded.has(node.id) || visibleChildren.length === 0) {
      slices.push({
        id: node.id,
        label: displayName,
        value: node.subtree[metric],
        rootIndex,
        depth,
        clickableId: node.id,
        canExpand:
          node.children.some((c) => c.subtree[metric] > 0) &&
          !expanded.has(node.id),
      });
      return;
    }

    for (const child of visibleChildren) {
      walk(child, rootIndex, depth + 1);
    }
    if (node.direct[metric] > 0) {
      slices.push({
        id: `${node.id}${DIRECT_SUFFIX}`,
        label: `${displayName} (${otherLabel})`,
        value: node.direct[metric],
        rootIndex,
        depth: depth + 1,
        clickableId: null,
        canExpand: false,
      });
    }
  }

  return slices;
}

const ROOT_HUES = [
  '#26a69a',
  '#42a5f5',
  '#ff7043',
  '#ab47bc',
  '#9ccc65',
  '#26c6da',
  '#ec407a',
  '#fdd835',
  '#5c6bc0',
  '#ef5350',
];

/**
 * Returns a stable color for a slice. Depth 0 uses the root hue;
 * deeper nodes use lighter tints so a subtree shares a coherent hue
 * band on every donut.
 */
export function colorFor(rootIndex: number, depth: number): string {
  const base = ROOT_HUES[rootIndex % ROOT_HUES.length];
  if (depth === 0) return base;
  const pct = Math.min(0.55, depth * 0.18);
  return mixWithWhite(base, pct);
}

function mixWithWhite(hex: string, pct: number): string {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  const mix = (c: number) => Math.round(c + (255 - c) * pct);
  return `#${[mix(r), mix(g), mix(b)]
    .map((n) => n.toString(16).padStart(2, '0'))
    .join('')}`;
}
