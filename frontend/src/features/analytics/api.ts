import { useQuery } from '@tanstack/react-query';

import { apiClient } from '../../api/client';

export type TrendMetric = 'total_cost' | 'total_calories' | 'meal_count';

export interface CostByCategoryEntry {
  // null on the synthetic "Uncategorized" row. Marked optional to match
  // the generated OpenAPI type; the backend always emits the field.
  category_id?: string | null;
  // null on root categories and on Uncategorized.
  parent_category_id?: string | null;
  name: string;
  total_cost: number;
  percentage: number;
}

export interface CostByCategory {
  total_cost: number;
  categories: CostByCategoryEntry[];
}

export interface NutritionByCategoryEntry {
  category_id?: string | null;
  parent_category_id?: string | null;
  name: string;
  protein: number;
  carbs: number;
  fat: number;
  calories: number;
}

export interface NutritionByCategory {
  categories: NutritionByCategoryEntry[];
}

export interface WasteRate {
  overall_waste_rate: number;
  by_category: Array<{ category: string; waste_rate: number }>;
}

export interface CostEfficiency {
  cost_per_calorie: number;
  cost_per_gram_protein: number;
  by_food: Array<{ food: string; cost_per_gram_protein: number }>;
}

export interface WeeklyTrend {
  metric: string;
  weeks: Array<{ week_start: string; value: number }>;
}

export interface CategoryFoodEntry {
  food_type_id: string;
  food_name: string;
  total_cost: number;
  total_protein: number;
  total_carbs: number;
  total_fat: number;
  total_calories: number;
  meal_count: number;
}

export interface CategoryFoods {
  foods: CategoryFoodEntry[];
}

export type BreakdownMode = 'recipes' | 'ingredients';

export const analyticsQueryKeys = {
  costByCategory: (start: string, end: string, mode: BreakdownMode) =>
    ['analytics', 'cost-by-category', start, end, mode] as const,
  nutritionByCategory: (start: string, end: string, mode: BreakdownMode) =>
    ['analytics', 'nutrition-by-category', start, end, mode] as const,
  wasteRate: (start: string, end: string) =>
    ['analytics', 'waste-rate', start, end] as const,
  costEfficiency: (start: string, end: string) =>
    ['analytics', 'cost-efficiency', start, end] as const,
  weeklyTrend: (metric: TrendMetric, weeks: number) =>
    ['analytics', 'weekly-trend', metric, weeks] as const,
  categoryFoods: (
    categoryId: string | null,
    start: string,
    end: string,
    mode: BreakdownMode,
  ) =>
    [
      'analytics',
      'category-foods',
      categoryId ?? 'uncategorized',
      start,
      end,
      mode,
    ] as const,
};

export function useCategoryFoods(
  categoryId: string | null,
  start: string,
  end: string,
  enabled: boolean,
  breakdownMode: BreakdownMode = 'recipes',
) {
  return useQuery<CategoryFoods>({
    queryKey: analyticsQueryKeys.categoryFoods(categoryId, start, end, breakdownMode),
    enabled,
    queryFn: async () => {
      const query: {
        start_date: string;
        end_date: string;
        breakdown_mode: BreakdownMode;
        category_id?: string;
      } = {
        start_date: start,
        end_date: end,
        breakdown_mode: breakdownMode,
      };
      if (categoryId) query.category_id = categoryId;
      const { data, error } = await apiClient.GET('/dashboards/category-foods', {
        params: { query },
      });
      if (error || !data) throw error ?? new Error('category-foods failed');
      return data as CategoryFoods;
    },
  });
}

export function useCostByCategory(
  start: string,
  end: string,
  enabled: boolean,
  breakdownMode: BreakdownMode = 'recipes',
) {
  return useQuery({
    queryKey: analyticsQueryKeys.costByCategory(start, end, breakdownMode),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/dashboards/cost-by-category',
        {
          params: {
            query: {
              start_date: start,
              end_date: end,
              breakdown_mode: breakdownMode,
            },
          },
        },
      );
      if (error || !data) throw error ?? new Error('cost-by-category failed');
      return data;
    },
  });
}

export function useNutritionByCategory(
  start: string,
  end: string,
  enabled: boolean,
  breakdownMode: BreakdownMode = 'recipes',
) {
  return useQuery({
    queryKey: analyticsQueryKeys.nutritionByCategory(start, end, breakdownMode),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.GET(
        '/dashboards/nutrition-by-category',
        {
          params: {
            query: {
              start_date: start,
              end_date: end,
              breakdown_mode: breakdownMode,
            },
          },
        },
      );
      if (error || !data)
        throw error ?? new Error('nutrition-by-category failed');
      return data;
    },
  });
}

export function useWasteRate(start: string, end: string, enabled: boolean) {
  return useQuery({
    queryKey: analyticsQueryKeys.wasteRate(start, end),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/statistics/waste-rate', {
        params: { query: { start_date: start, end_date: end } },
      });
      if (error || !data) throw error ?? new Error('waste-rate failed');
      return data;
    },
  });
}

export function useCostEfficiency(start: string, end: string, enabled: boolean) {
  return useQuery({
    queryKey: analyticsQueryKeys.costEfficiency(start, end),
    enabled,
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/statistics/cost-efficiency', {
        params: { query: { start_date: start, end_date: end } },
      });
      if (error || !data) throw error ?? new Error('cost-efficiency failed');
      return data;
    },
  });
}

export function useWeeklyTrend(metric: TrendMetric, weeks: number) {
  return useQuery({
    queryKey: analyticsQueryKeys.weeklyTrend(metric, weeks),
    queryFn: async () => {
      const { data, error } = await apiClient.GET('/trends/weekly', {
        params: { query: { metric, weeks } },
      });
      if (error || !data) throw error ?? new Error('weekly-trend failed');
      return data;
    },
  });
}
