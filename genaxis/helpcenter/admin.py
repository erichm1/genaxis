from django.contrib import admin

from .models import HelpArticle, HelpSection


@admin.register(HelpSection)
class HelpSectionAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "order", "is_published")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(HelpArticle)
class HelpArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "section", "order", "is_published", "views", "updated_at")
    list_filter = ("section", "is_published")
    search_fields = ("title", "summary", "body")
    prepopulated_fields = {"slug": ("title",)}
