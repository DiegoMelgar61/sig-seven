from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views
from .capabilities import CapabilitiesView

router = DefaultRouter()
router.register('sedes', views.CampusViewSet, basename='sede')
router.register('zonas', views.ZoneViewSet, basename='zona')
router.register('categorias', views.CategoryViewSet, basename='categoria')
router.register('elementos', views.ElementViewSet, basename='elemento')
router.register('unidades', views.UnitViewSet, basename='unidad')
router.register('servicios', views.ServiceViewSet, basename='servicio')
router.register('senderos', views.PathViewSet, basename='sendero')

urlpatterns = [
    path('rutas/calcular/', views.RouteView.as_view(), name='ruta-calcular'),
    path('capacidades/', CapabilitiesView.as_view(), name='capacidades'),
] + router.urls
