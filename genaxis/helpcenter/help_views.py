"""Public help center: index with search, section pages and guides with a table of contents."""
from django.db.models import F, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render

from . import helpmd
from .models import HelpArticle, HelpSection


def _is_staff(request):
    user = getattr(request, "user", None)
    return bool(user and user.is_authenticated and user.is_staff)


def _articles(request):
    """Guides the visitor may read: published ones in published sections (staff also see drafts)."""
    qs = HelpArticle.objects.select_related("section")
    if _is_staff(request):
        return qs
    return qs.filter(is_published=True).filter(Q(section__isnull=True) | Q(section__is_published=True))


def _sections(request):
    """Sections with their (visible) guides attached as `.guides`; empty sections are hidden from the public."""
    sections = HelpSection.objects.all() if _is_staff(request) else HelpSection.objects.filter(is_published=True)
    sections = sections.prefetch_related(Prefetch("articles", queryset=_articles(request), to_attr="guides"))
    return [s for s in sections if s.guides or _is_staff(request)]


def _ctx(request, **extra):
    return {"help_sections": _sections(request), "is_staff": _is_staff(request), **extra}


def help_index(request):
    q = request.GET.get("q", "").strip()[:100]
    ctx = _ctx(request, q=q)
    if q:
        qs = _articles(request)
        for word in q.split():
            qs = qs.filter(Q(title__icontains=word) | Q(summary__icontains=word) | Q(body__icontains=word))
        ctx["results"] = [(a, helpmd.plain_text(a.summary or a.body)) for a in qs.order_by("-views", "title")[:50]]
    else:
        ctx["popular"] = _articles(request).filter(views__gt=0).order_by("-views")[:5]
    return render(request, "helpcenter/help_index.html", ctx)


def help_section(request, slug):
    section = get_object_or_404(HelpSection, slug=slug)
    if not section.is_published and not _is_staff(request):
        raise Http404
    guides = _articles(request).filter(section=section)
    return render(request, "helpcenter/help_section.html", _ctx(request, section=section, guides=guides))


def help_article(request, slug):
    article = get_object_or_404(_articles(request), slug=slug)
    if not _is_staff(request):
        HelpArticle.objects.filter(pk=article.pk).update(views=F("views") + 1)
    body, toc = helpmd.render(article.body)
    siblings = list(_articles(request).filter(section=article.section)) if article.section_id else []
    idx = next((i for i, a in enumerate(siblings) if a.pk == article.pk), None)
    return render(request, "helpcenter/help_article.html", _ctx(
        request, article=article, body=body, toc=toc, section=article.section,
        prev_article=siblings[idx - 1] if idx else None,
        next_article=siblings[idx + 1] if idx is not None and idx + 1 < len(siblings) else None))
