# 🧾 Helpcenter App

This module was documented automatically from the app's real files.


---
## 📦 App structure

- **Models:** HelpSection, HelpArticle
- **Serializers:** _None found_
- **Views (ViewSets):** _None_
- **Function-based views:** _is_staff, _articles, _sections, _ctx, help_index, help_section, help_article
- **URLs:** mapped automatically


---
## 🧩 Models

### `HelpSection`

| Field | Type |
|-------|------|
| `title` | `CharField` |
| `slug` | `SlugField` |
| `description` | `CharField` |
| `order` | `PositiveIntegerField` |
| `is_published` | `BooleanField` |
| `created_at` | `DateTimeField` |


### `HelpArticle`

| Field | Type |
|-------|------|
| `section` | `ForeignKey` |
| `title` | `CharField` |
| `slug` | `SlugField` |
| `summary` | `CharField` |
| `body` | `TextField` |
| `order` | `PositiveIntegerField` |
| `is_published` | `BooleanField` |
| `views` | `PositiveIntegerField` |
| `created_at` | `DateTimeField` |
| `updated_at` | `DateTimeField` |



---
## 🔗 Serializers

_No serializers found._

---
## 🔗 Views (ViewSets)

_No ViewSets found._

---
## 🔧 Function-based views

- `_is_staff`
- `_articles`
- `_sections`
- `_ctx`
- `help_index`
- `help_section`
- `help_article`

---
## 🌐 URLs

- `path("help/", help_views.help_index, name="help_index"),`
- `path("help/s/<slug:slug>/", help_views.help_section, name="help_section"),`
- `path("help/a/<slug:slug>/", help_views.help_article, name="help_article"),`