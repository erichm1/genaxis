from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (CrisprEditViewSet, GeneViewSet, SimulateView, SpeciesViewSet,
                    edit_detail, ortholog_page, simulator, OrthologSimulateView)

router = DefaultRouter()
router.register(r'species', SpeciesViewSet)
router.register(r'genes', GeneViewSet)
router.register(r'edits', CrisprEditViewSet)

# Mounted at /api/
urlpatterns = [
    path('simulate/', SimulateView.as_view(), name='simulate'),
    path('orthologs/', OrthologSimulateView.as_view(), name='api-orthologs'),
    path('', include(router.urls)),
]

# Mounted at / (web UI)
web_urlpatterns = [
    path('', simulator, name='simulator'),
    path('orthologs/', ortholog_page, name='orthologs'),
    path('edits/<uuid:pk>/view/', edit_detail, name='edit-detail'),
]
