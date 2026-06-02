import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export type ServingLabel = 'cup' | 'tablespoon' | 'teaspoon' | 'serving';
export type FoodSource = 'openfoodfacts' | 'user_created' | 'prepared_dish' | 'seed';

export interface FoodType {
  id: string;
  name: string;
  // Locale-keyed translations carried alongside the canonical English
  // name (e.g. {"en": "Apple", "ru": "Яблоко"}). Optional on the wire.
  name_translations?: { [key: string]: string } | null;
  protein_per_100g: number;
  carbs_per_100g: number;
  fat_per_100g: number;
  calories_per_100g: number;
  source: FoodSource;
  external_id: string | null;
  barcode: string | null;
  created_by_family_id: string | null;
  recipe_template_id: string | null;
  created_at: string;
}

export interface Serving {
  id: string;
  food_type_id: string;
  label: ServingLabel;
  grams: number;
  is_default: boolean;
  source: string;
}

export const foodQueryKeys = {
  search: (q: string) => ['foods', 'search', q] as const,
  detail: (id: string) => ['foods', id] as const,
  servings: (id: string) => ['foods', id, 'servings'] as const,
  nutrition: (id: string, serving?: ServingLabel) =>
    ['foods', id, 'nutrition', serving ?? 'per_100g'] as const,
  barcode: (barcode: string) => ['foods', 'barcode', barcode] as const,
};

export function useSearchFoods(query: string, enabled: boolean) {
  return useQuery({
    queryKey: foodQueryKeys.search(query),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/foods', {
        params: { query: { q: query, limit: 30 } },
      });
      if (error || !data) throw error ?? new Error('search failed');
      return data;
    },
  });
}

export function useFood(id: string | undefined) {
  return useQuery({
    queryKey: foodQueryKeys.detail(id ?? ''),
    enabled: Boolean(id),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/foods/{food_id}', {
        params: { path: { food_id: id! } },
      });
      if (error || !data) throw error ?? new Error('food fetch failed');
      return data;
    },
  });
}

export function useForkFood() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (foodId: string) => {
      const { data, error } = await apiClient.POST('/foods/{food_id}/fork', {
        params: { path: { food_id: foodId } },
      });
      if (error || !data) throw error ?? new Error('fork food failed');
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['foods', 'search'] });
    },
  });
}

export function useUpdateFood(foodId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name?: string;
      protein_per_100g?: number;
      carbs_per_100g?: number;
      fat_per_100g?: number;
      calories_per_100g?: number;
      barcode?: string | null;
    }) => {
      const { data, error } = await apiClient.PATCH('/foods/{food_id}', {
        params: { path: { food_id: foodId } },
        body,
      });
      if (error || !data) throw error ?? new Error('update food failed');
      return data;
    },
    onSuccess: (data) => {
      queryClient.setQueryData(foodQueryKeys.detail(foodId), data);
      void queryClient.invalidateQueries({ queryKey: ['foods', 'search'] });
      void queryClient.invalidateQueries({
        queryKey: foodQueryKeys.nutrition(foodId),
      });
    },
  });
}

export function useCreateFood() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name: string;
      protein_per_100g: number;
      carbs_per_100g: number;
      fat_per_100g: number;
      calories_per_100g: number;
      barcode?: string | null;
    }) => {
      const { data, error } = await apiClient.POST('/foods', { body });
      if (error || !data) throw error ?? new Error('create food failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ['foods', 'search'] }),
  });
}

export interface BarcodeLookupResult {
  status: 'found' | 'not_found';
  food: FoodType | null;
}

export function useBarcodeLookup() {
  return useMutation<BarcodeLookupResult, Error, string>({
    mutationFn: async (barcode: string): Promise<BarcodeLookupResult> => {
      const { data, error, response } = await apiClient.GET(
        '/foods/barcode/{barcode}',
        { params: { path: { barcode } } },
      );
      if (response.status === 404) return { status: 'not_found', food: null };
      if (error || !data) throw error ?? new Error('barcode lookup failed');
      return { status: 'found', food: data };
    },
  });
}

export function useServings(foodId: string | undefined) {
  return useQuery({
    queryKey: foodQueryKeys.servings(foodId ?? ''),
    enabled: Boolean(foodId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/foods/{food_id}/servings', {
        params: { path: { food_id: foodId! } },
      });
      if (error || !data) throw error ?? new Error('servings fetch failed');
      return data;
    },
  });
}

export function useAddServing(foodId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      label: ServingLabel;
      grams: number;
      is_default?: boolean;
    }) => {
      const { data, error } = await apiClient.POST('/foods/{food_id}/servings', {
        params: { path: { food_id: foodId } },
        body,
      });
      if (error || !data) throw error ?? new Error('add serving failed');
      return data;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: foodQueryKeys.servings(foodId) }),
  });
}

export function useDeleteServing(foodId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (servingId: string) => {
      const { error } = await apiClient.DELETE(
        '/foods/{food_id}/servings/{serving_id}',
        { params: { path: { food_id: foodId, serving_id: servingId } } },
      );
      if (error) throw error;
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: foodQueryKeys.servings(foodId) }),
  });
}

export function useNutrition(foodId: string | undefined, serving?: ServingLabel) {
  return useQuery({
    queryKey: foodQueryKeys.nutrition(foodId ?? '', serving),
    enabled: Boolean(foodId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/foods/{food_id}/nutrition',
        {
          params: {
            path: { food_id: foodId! },
            query: serving ? { serving } : {},
          },
        },
      );
      if (error || !data) throw error ?? new Error('nutrition fetch failed');
      return data;
    },
  });
}
