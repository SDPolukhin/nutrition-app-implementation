import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export interface CategoryTreeNode {
  id: string;
  name: string;
  parent_category_id: string | null;
  children: CategoryTreeNode[];
}

export interface SuggestedCategory {
  category_id: string;
  name: string;
  path: string;
  confidence: number;
}

export const categoryQueryKeys = {
  list: () => ['categories'] as const,
  foods: (id: string) => ['categories', id, 'foods'] as const,
  forFood: (foodId: string) => ['foods', foodId, 'category'] as const,
  suggest: (foodName: string) => ['categories', 'suggest', foodName] as const,
};

export function useCategories() {
  return useQuery({
    queryKey: categoryQueryKeys.list(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/categories');
      if (error || !data) throw error ?? new Error('categories fetch failed');
      return data;
    },
  });
}

export function useCreateCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name: string;
      parent_category_id?: string | null;
    }) => {
      const { data, error } = await apiClient.POST('/categories', { body });
      if (error || !data) throw error ?? new Error('create category failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: categoryQueryKeys.list() }),
  });
}

export function useUpdateCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: {
      id: string;
      name?: string;
      parent_category_id?: string | null;
    }) => {
      const { data, error } = await apiClient.PUT('/categories/{category_id}', {
        params: { path: { category_id: vars.id } },
        body: {
          ...(vars.name !== undefined ? { name: vars.name } : {}),
          parent_category_id: vars.parent_category_id ?? null,
        },
      });
      if (error || !data) throw error ?? new Error('update category failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: categoryQueryKeys.list() }),
  });
}

export function useDeleteCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await apiClient.DELETE('/categories/{category_id}', {
        params: { path: { category_id: id } },
      });
      if (error) throw error;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: categoryQueryKeys.list() }),
  });
}

export function useCategoryFoods(id: string | undefined) {
  return useQuery({
    queryKey: categoryQueryKeys.foods(id ?? ''),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/categories/{category_id}/foods',
        { params: { path: { category_id: id! } } },
      );
      if (error || !data) throw error ?? new Error('category foods failed');
      return data;
    },
  });
}

export function useSuggestCategories(foodName: string, enabled: boolean) {
  return useQuery({
    queryKey: categoryQueryKeys.suggest(foodName),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.POST('/categories/suggest', {
        // top_k=5 because the user's mental model is "is the right
        // answer somewhere on this list?" rather than "is the top
        // pick correct?" — and the cross-encoder + tree-aware
        // shortlist produce confident-enough top-5s that the right
        // answer is reliably in there even for cross-lingual edge
        // cases (e.g. Russian "перепел").
        body: { food_name: foodName, top_k: 5 },
      });
      if (error || !data) throw error ?? new Error('suggestion failed');
      return data;
    },
  });
}

export function useFoodCategory(foodId: string | undefined) {
  return useQuery({
    queryKey: categoryQueryKeys.forFood(foodId ?? ''),
    enabled: Boolean(foodId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/foods/{food_type_id}/category',
        { params: { path: { food_type_id: foodId! } } },
      );
      if (error) throw error;
      return data ?? null;
    },
  });
}

export function useAssignFoodToCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: { food_type_id: string; category_id: string }) => {
      const { data, error } = await apiClient.POST('/categories/assign', {
        body: vars,
      });
      if (error || !data) throw error ?? new Error('assign failed');
      return data;
    },
    onSuccess: (_data, vars) => {
      void queryClient.invalidateQueries({
        queryKey: categoryQueryKeys.foods(vars.category_id),
      });
      void queryClient.invalidateQueries({
        queryKey: categoryQueryKeys.forFood(vars.food_type_id),
      });
    },
  });
}

// Flatten the forest into a list of { id, label } entries with depth-aware
// labels — used as Select data for parent pickers.
export function flattenForSelect(
  forest: CategoryTreeNode[],
  excludeId: string | null = null,
): Array<{ value: string; label: string }> {
  const out: Array<{ value: string; label: string }> = [];
  const walk = (nodes: CategoryTreeNode[], depth: number) => {
    for (const n of nodes) {
      if (n.id === excludeId) continue;
      out.push({
        value: n.id,
        label: `${'  '.repeat(depth)}${n.name}`,
      });
      if (n.children.length) walk(n.children, depth + 1);
    }
  };
  walk(forest, 0);
  return out;
}

// Recursively collect every descendant id of a given node, used to prevent
// the parent-picker from offering one of its own descendants as a parent.
export function collectDescendantIds(node: CategoryTreeNode): Set<string> {
  const ids = new Set<string>();
  const walk = (n: CategoryTreeNode) => {
    ids.add(n.id);
    n.children.forEach(walk);
  };
  walk(node);
  return ids;
}
