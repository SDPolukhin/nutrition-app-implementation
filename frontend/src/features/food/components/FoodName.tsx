import { Link } from 'react-router-dom';
import { Anchor, Skeleton } from '@mantine/core';

import { useFood } from '../api';

// Inline lookup for "I have a food_type_id, render its name" case.
// React Query dedups identical IDs, so a list of N rows that share food
// types issues exactly one fetch per unique type.
export function FoodName({
  foodTypeId,
  asLink = false,
}: {
  foodTypeId: string;
  asLink?: boolean;
}) {
  const food = useFood(foodTypeId);

  if (food.isLoading) return <Skeleton height={16} width={120} />;
  if (food.isError || !food.data) return <span>—</span>;

  if (asLink) {
    return (
      <Anchor component={Link} to={`/foods/${food.data.id}`}>
        {food.data.name}
      </Anchor>
    );
  }
  return <>{food.data.name}</>;
}
