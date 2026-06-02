import { createBrowserRouter } from 'react-router-dom';

import { LoginPage } from '../auth/pages/Login';
import { RegisterPage } from '../auth/pages/Register';
import { RequireAuth, RequireInstanceAdmin } from '../auth/guards';
import { GoalsPage } from '../features/nutrition/pages/GoalsPage';
import { MealsPage } from '../features/nutrition/pages/MealsPage';
import { CategoriesPage } from '../features/category/pages/CategoriesPage';
import { CategoryDetailPage } from '../features/category/pages/CategoryDetailPage';
import { CookingPage } from '../features/recipe/pages/CookingPage';
import { CreateTemplatePage } from '../features/recipe/pages/CreateTemplatePage';
import { EditTemplatePage } from '../features/recipe/pages/EditTemplatePage';
import { TemplateDetailPage } from '../features/recipe/pages/TemplateDetailPage';
import { TemplatesListPage } from '../features/recipe/pages/TemplatesListPage';
import { ReceiptParsingPage } from '../features/receipt/pages/ReceiptParsingPage';
import { PreferencesPage } from '../features/recommendation/pages/PreferencesPage';
import { RecommendPage } from '../features/recommendation/pages/RecommendPage';
import { AnalyticsPage } from '../features/analytics/pages/AnalyticsPage';
import { TrendsPage } from '../features/analytics/pages/TrendsPage';
import { BarcodeLookupPage } from '../features/food/pages/BarcodeLookupPage';
import { CreateFoodPage } from '../features/food/pages/CreateFoodPage';
import { FoodDetailPage } from '../features/food/pages/FoodDetailPage';
import { FoodSearchPage } from '../features/food/pages/FoodSearchPage';
import { InventoryItemHistoryPage } from '../features/inventory/pages/InventoryItemHistoryPage';
import { InventoryListPage } from '../features/inventory/pages/InventoryListPage';
import { AdminInvitesPage } from '../features/user/pages/AdminInvitesPage';
import { FamiliesListPage } from '../features/user/pages/FamiliesListPage';
import { FamilyDetailPage } from '../features/user/pages/FamilyDetailPage';
import { ProfilePage } from '../features/user/pages/ProfilePage';
import { MainLayout } from './Layout';

export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <MainLayout />,
        children: [
          { index: true, element: <MealsPage /> },
          { path: 'profile', element: <ProfilePage /> },
          { path: 'families', element: <FamiliesListPage /> },
          { path: 'families/:id', element: <FamilyDetailPage /> },
          { path: 'foods', element: <FoodSearchPage /> },
          { path: 'foods/new', element: <CreateFoodPage /> },
          { path: 'foods/barcode', element: <BarcodeLookupPage /> },
          { path: 'foods/:id', element: <FoodDetailPage /> },
          { path: 'inventory', element: <InventoryListPage /> },
          { path: 'inventory/:id', element: <InventoryItemHistoryPage /> },
          { path: 'goals', element: <GoalsPage /> },
          { path: 'recipes', element: <TemplatesListPage /> },
          { path: 'recipes/new', element: <CreateTemplatePage /> },
          { path: 'recipes/:id', element: <TemplateDetailPage /> },
          { path: 'recipes/:id/edit', element: <EditTemplatePage /> },
          { path: 'recipes/:id/cook', element: <CookingPage /> },
          { path: 'categories', element: <CategoriesPage /> },
          { path: 'categories/:id', element: <CategoryDetailPage /> },
          { path: 'receipts', element: <ReceiptParsingPage /> },
          { path: 'recommendations', element: <RecommendPage /> },
          { path: 'recommendations/preferences', element: <PreferencesPage /> },
          { path: 'analytics', element: <AnalyticsPage /> },
          { path: 'analytics/trends', element: <TrendsPage /> },
          {
            element: <RequireInstanceAdmin />,
            children: [{ path: 'admin', element: <AdminInvitesPage /> }],
          },
        ],
      },
    ],
  },
]);
