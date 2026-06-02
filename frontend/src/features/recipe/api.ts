import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export interface RecipeConstraint {
  id: string;
  template_id: string;
  category_id: string;
  min_fraction: number;
  max_fraction: number;
  is_required: boolean;
}

export interface RecipeConstraintIn {
  category_id: string;
  min_fraction: number;
  max_fraction: number;
  is_required?: boolean;
}

export interface RecipeTemplate {
  id: string;
  created_by_user_id: string;
  family_id: string;
  name: string;
  instructions: string | null;
  is_shared_with_family: boolean;
  // Null when the template hasn't been assigned a dish category yet.
  // Set this and dishes cooked from the template inherit it.
  category_id: string | null;
  created_at: string;
  constraints: RecipeConstraint[];
}

export interface RecipeIngredient {
  food_item_id: string;
  quantity_grams: number;
}

export interface RecipeViolation {
  category_id: string;
  category_name?: string | null;
  actual_fraction: number;
  min_fraction?: number | null;
  max_fraction?: number | null;
  is_required_missing?: boolean;
}

export interface ValidateResponseBody {
  valid: boolean;
  violations: RecipeViolation[];
}

export interface PrepareResponseBody {
  food_type_id: string;
  food_item_id: string;
  name: string;
  origin: 'PREPARED';
  total_weight_grams: number;
  nutrition_per_100g: {
    protein: number;
    carbs: number;
    fat: number;
    calories: number;
  };
}

export const recipeQueryKeys = {
  list: () => ['templates'] as const,
  detail: (id: string) => ['templates', id] as const,
  validate: (id: string, ingredients: RecipeIngredient[]) =>
    ['templates', id, 'validate', JSON.stringify(ingredients)] as const,
};

export function useTemplates() {
  return useQuery({
    queryKey: recipeQueryKeys.list(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/templates');
      if (error || !data) throw error ?? new Error('templates fetch failed');
      return data;
    },
  });
}

export function useTemplate(id: string | undefined) {
  return useQuery({
    queryKey: recipeQueryKeys.detail(id ?? ''),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/templates/{template_id}',
        { params: { path: { template_id: id! } } },
      );
      if (error || !data) throw error ?? new Error('template fetch failed');
      return data;
    },
  });
}

export function useCreateTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name: string;
      instructions?: string | null;
      category_id?: string | null;
      constraints?: RecipeConstraintIn[];
    }) => {
      const { data, error } = await apiClient.POST('/templates', { body });
      if (error || !data) throw error ?? new Error('create template failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: recipeQueryKeys.list() }),
  });
}

export function useUpdateTemplate(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name?: string;
      instructions?: string | null;
      category_id?: string | null;
      constraints?: RecipeConstraintIn[];
    }) => {
      const { data, error } = await apiClient.PUT(
        '/templates/{template_id}',
        {
          params: { path: { template_id: id } },
          body,
        },
      );
      if (error || !data) throw error ?? new Error('update template failed');
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(recipeQueryKeys.detail(id), data);
      void queryClient.invalidateQueries({ queryKey: recipeQueryKeys.list() });
    },
  });
}

export function useDeleteTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error } = await apiClient.DELETE('/templates/{template_id}', {
        params: { path: { template_id: id } },
      });
      if (error) throw error;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: recipeQueryKeys.list() }),
  });
}

export function useShareTemplate(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST(
        '/templates/{template_id}/share',
        { params: { path: { template_id: id } } },
      );
      if (error || !data) throw error ?? new Error('share failed');
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: recipeQueryKeys.detail(id) });
      void queryClient.invalidateQueries({ queryKey: recipeQueryKeys.list() });
    },
  });
}

// Live validation. Returns no-op response when ingredients is empty so the
// debounced caller can skip the network round-trip.
export function useValidateTemplate(
  templateId: string,
  ingredients: RecipeIngredient[],
  enabled: boolean,
) {
  return useQuery<ValidateResponseBody>({
    queryKey: recipeQueryKeys.validate(templateId, ingredients),
    enabled: enabled && ingredients.length > 0,
    queryFn: async () => {
      const { data, error } = await apiClient.POST(
        '/templates/{template_id}/validate',
        {
          params: { path: { template_id: templateId } },
          body: { ingredients },
        },
      );
      if (error || !data) throw error ?? new Error('validate failed');
      return data;
    },
    staleTime: 0,
  });
}

export function usePrepareDish(templateId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: {
      ingredients: RecipeIngredient[];
      total_weight_grams: number;
    }) => {
      const { data, error } = await apiClient.POST(
        '/templates/{template_id}/prepare',
        {
          params: { path: { template_id: templateId } },
          body: vars,
        },
      );
      if (error || !data) throw error ?? new Error('prepare failed');
      return data;
    },
    onSuccess: () => {
      // Cooking decrements ingredients via COOKED_INTO and adds a new
      // dish food_type + food_item to inventory; refresh both surfaces.
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      void queryClient.invalidateQueries({ queryKey: ['foods'] });
    },
  });
}

// Same as usePrepareDish but takes the template_id at mutation time, so
// a single hook instance can prepare multiple distinct templates within
// one user action (used by the meal-log modal's orchestrated submit when
// several rows pick different recipes).
export function usePrepareAnyDish() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: {
      template_id: string;
      ingredients: RecipeIngredient[];
      total_weight_grams: number;
    }) => {
      const { data, error } = await apiClient.POST(
        '/templates/{template_id}/prepare',
        {
          params: { path: { template_id: vars.template_id } },
          body: {
            ingredients: vars.ingredients,
            total_weight_grams: vars.total_weight_grams,
          },
        },
      );
      if (error || !data) throw error ?? new Error('prepare failed');
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['inventory'] });
      void queryClient.invalidateQueries({ queryKey: ['foods'] });
    },
  });
}
