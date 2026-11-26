from django.contrib import admin

from .models import CrisprEdit, Gene, Species


@admin.register(Species)
class SpeciesAdmin(admin.ModelAdmin):
    search_fields = ("name",)


@admin.register(Gene)
class GeneAdmin(admin.ModelAdmin):
    list_display = ("name", "species", "chrom", "strand")
    list_filter = ("species",)
    search_fields = ("name",)


@admin.register(CrisprEdit)
class CrisprEditAdmin(admin.ModelAdmin):
    list_display = ("gene", "mode", "target_sequence", "effect", "created_at")
    list_filter = ("mode", "effect")
    readonly_fields = ("edited_sequence", "strand", "cut_position", "effect",
                       "original_protein", "edited_protein", "report")
