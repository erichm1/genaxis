from django.urls import path

from . import help_views

urlpatterns = [
    path("help/", help_views.help_index, name="help_index"),
    path("help/s/<slug:slug>/", help_views.help_section, name="help_section"),
    path("help/a/<slug:slug>/", help_views.help_article, name="help_article"),
]
