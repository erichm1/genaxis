"""Help center: guides written in Markdown, grouped in sections.

Anyone can read; staff write them in the Django admin. `seed_help` creates the starter guides and never rewrites
one that was edited (matching is by slug). Same shape as the Partners help center, without blog and releases.
"""
from django.db import models
from django.urls import reverse


class HelpSection(models.Model):
    """A chapter of the help center ("Getting started", "How CRISPR works"…)."""

    title = models.CharField(max_length=120)
    slug = models.SlugField(max_length=80, unique=True)
    description = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=100)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title

    @property
    def url(self):
        return reverse("help_section", args=[self.slug])


class HelpArticle(models.Model):
    """One guide inside a section, written in Markdown (rendered by `helpmd`)."""

    section = models.ForeignKey(HelpSection, null=True, blank=True, on_delete=models.SET_NULL, related_name="articles")
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=100, unique=True)
    summary = models.CharField(max_length=300, blank=True)
    body = models.TextField(blank=True, help_text="Markdown")
    order = models.PositiveIntegerField(default=100)
    is_published = models.BooleanField(default=True)
    views = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title

    @property
    def url(self):
        return reverse("help_article", args=[self.slug])
