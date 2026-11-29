from django.conf import settings
from rest_framework import routers
from django.urls import include, path, re_path
from . import auth_views, bench_views, views

router = routers.DefaultRouter()
router.register(r'eternal_powers', views.EternalPowerDetail, basename='eternal_powers_detail')
router.register(r'area', views.AreaDetail, basename='area_detail')
router.register(r'room', views.RoomDetail, basename='room_detail')
router.register(r'item', views.ItemDetail, basename='item_detail')
router.register(r'monster', views.MonsterDetail, basename='monster_detail')
router.register(r'monster_attack', views.MonsterAttackDetail, basename='monster_attack_detail')
router.register(r'crafting_components', views.CraftingComponentDetail, basename='crafting_component_detail')
router.register(r'satchel', views.CraftingSatchelDetail, basename='satchel_detail')
router.register(r'characters', views.CharacterDetail, basename='characters')
router.register(r'recipes', bench_views.RecipeViewSet, basename='recipes')

urlpatterns = [
    path('auth/me/', auth_views.Me.as_view()),
    path('auth/login/', auth_views.Login.as_view()),
    path('auth/logout/', auth_views.Logout.as_view()),
    path('bench/<int:pk>/', bench_views.Bench.as_view()),
] + router.urls