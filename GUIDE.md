# Developer guide

How the GenAxis code is organised and the conventions every change should follow. For setup and running the app,
see the [README](README.md). Users read the in-app help center (`/help/`), which is written from `genaxis/helpcenter/seed.py`.

Principles: **keep it simple (KISS), don't repeat yourself (DRY), small single-purpose units (SOLID), and leave code
cleaner than you found it.** When a convention below and the existing code disagree, follow the existing code and
fix this guide.

---

## Contents

1. [Architecture](#1-architecture)
2. [Anatomy of an app](#2-anatomy-of-an-app)
3. [The simulation engine](#3-the-simulation-engine)
4. [Gene panels and data files](#4-gene-panels-and-data-files)
5. [Models and migrations](#5-models-and-migrations)
6. [Views and URLs](#6-views-and-urls)
7. [Templates and frontend](#7-templates-and-frontend)
8. [User-facing text](#8-user-facing-text)
9. [The help center](#9-the-help-center)
10. [REST API and serializers](#10-rest-api-and-serializers)
11. [Tests](#11-tests)
12. [Documentation](#12-documentation)
13. [Security, privacy and ethics](#13-security-privacy-and-ethics)
14. [Checklist for a new feature](#14-checklist-for-a-new-feature)

---

## 1. Architecture

GenAxis is a **Django monolith**: one project (`genaxis/genaxis/`) and one app per area. Apps talk to each other
through models and small helper functions, never through HTTP.

| Layer | Where |
| --- | --- |
| Settings and root URLs | `genaxis/genaxis/` |
| CRISPR simulator, species comparison, avatar, REST API | `genaxis/crispr/` |
| Help center (guides in Markdown) | `genaxis/helpcenter/` |
| UCSC Genome API client (pure fetch/parse, no database) | `genaxis/clients/` |
| Shared page shell, styles | `crispr/templates/crispr/base.html`, `_style.html` |
| Gene sequence data | `crispr/data/*.fasta` |

Rules:

- **Put code in the app that owns the data.** Help-center code stays in `helpcenter`, even though its pages use the
  `crispr` base template.
- **Keep the engine free of Django.** `engine.py`, `structure.py`, `orthologs.py` and `avatar.py` take and return
  plain Python data, so tests call them directly.
- **Avoid circular imports.** Import a model inside the function that needs it when a top-level import would cycle
  (see `CrisprEdit.run_simulation`).
- **Keep the root URLs in `genaxis/genaxis/urls.py` short**: each app owns its own `urls.py`.

---

## 2. Anatomy of an app

```text
crispr/
├── engine.py          CRISPR-Cas9 mechanics: guides, cut, NHEJ/HDR, translation, protein comparison
├── structure.py       schematic 3D backbone from secondary-structure propensities
├── orthologs.py       gene panels, human-vs-animal comparison, swap selection
├── avatar.py          maps a finished edit to avatar traits (region, colour, size, material)
├── viz.py             turns reports into display data (DNA rows, protein rows, charts, 3D, summaries)
├── models.py          Species, Gene, CrisprEdit (runs the engine on save)
├── forms.py           the web form
├── views.py           pages and API views
├── serializers.py     DRF serializers
├── urls.py            `urlpatterns` (/api/) and `web_urlpatterns` (/)
├── templates/crispr/  base.html, _style.html, partials (_protein_cards, _viewer3d, _avatar) and pages
├── data/              FASTA panels
├── migrations/
├── tests.py
└── sketch.md          generated module summary (generate_sketches.py)
```

Split a file when it grows past one responsibility. `helpcenter` (`help_views.py`, `helpmd.py`, `seed.py`) is the
example to follow.

---

## 3. The simulation engine

`engine.simulate(sequence, guide, mode, ...)` is the single entry point for one edit. It returns a JSON-friendly
report that every consumer reuses: the model, the API, the pages and the avatar.

- **Mechanism first.** SpCas9 (`NGG`, 20-nt protospacer, cut 3 bp upstream of the PAM) on both strands. Edge cases
  (reverse strand coordinates, insertions at the cut) are covered in `tests.py`; add a test with every change.
- **Heuristics are labelled.** Guide scores, the NHEJ indel profile and the 3D layout are simple rules of thumb. Never
  describe them as predictions in code, UI or docs.
- **One protein comparison.** `engine.protein_report` is shared by Cas9 edits and species swaps. Gapped alignment is
  only used for in-frame indels; after a frameshift compare position by position.
- **Pure and reproducible.** Randomness takes a `seed`. No network calls, no global state.
- **Cells that are mutated must not be shared.** Build a fresh dict per cell (`viz._gaps`), never `[dict] * n`.

---

## 4. Gene panels and data files

A panel is one gene compared across species (`orthologs.PANELS`). To add one:

1. Fetch the **coding sequence** from NCBI RefSeq and store it in `crispr/data/<panel>.fasta`:
   `>key|GENE|accession|Species name|role` (one header per record, `key` is a short slug such as `dolphin`).
2. **Prefer curated `NM_` records.** `XM_` records are computer-predicted: say so in the `role` text.
3. Every record must start with `ATG`, be a multiple of 3 and end at its stop codon.
4. **Reject ambiguous bases.** `engine.clean_sequence` raises on anything but `ACGT`. Do not patch an `N`; choose another
   record or drop the pair.
5. Add a `Panel(...)` in `orthologs.py` with a `title`, `category`, one-line `blurb`, a `note` (what it can and cannot say)
   built from the matching notice (`VISION_NOTICE`, `MUSCLE_NOTICE`, `HEARING_NOTICE`, `SMELL_NOTICE`) and an `avatar` spec.
6. If the trait comes from **losing** the gene (like myostatin), set `loss_of_function_gain` so a swap never fakes a gain.
7. Update the "Abilities you can compare" guide in `helpcenter/seed.py`. The tests check that every panel is covered.

Fetching uses only gene and organism names. **Never send a user's sequence to an outside service.**

---

## 5. Models and migrations

- Give each model a **docstring** that says what it represents and any non-obvious rule.
- Business entities use **UUID primary keys** (`id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)`).
  Help-center models use the default integer key.
- Add `created_at = auto_now_add` and `updated_at = auto_now` to anything a user creates.
- `CrisprEdit.save()` re-runs the engine so stored results never go stale; invalid input raises `engine.CrisprError`.
- Migrations:
  - Make **one migration per change, with a name**: `python manage.py makemigrations <app> -n short_description`.
  - **Never edit a migration that is already on `main`.** Add a new one.
  - New fields on existing tables must be nullable or have a default.
  - Commit the migration together with the model change.
  - `python manage.py makemigrations --check --dry-run` must report no changes.

---

## 6. Views and URLs

- **Page views** render a template. Catch `engine.CrisprError` and show it as a message; never let bad input raise a 500.
- **API views** return DRF responses; invalid input is a **400** with `{"detail": "..."}`.
- **Validate at the boundary.** Clean sequences with `engine.clean_sequence`, look objects up with `get_object_or_404`,
  and turn malformed numbers into `CrisprError`.
- **Keep views thin.** Business rules live in `engine`, `orthologs` and `avatar`, where tests can call them.
- **URL names** are snake_case or hyphenated like the existing ones (`edit-detail`, `help_article`). The help center owns
  `/help/`.
- External HTTP calls (`requests`) always pass a **timeout**.

---

## 7. Templates and frontend

- Pages extend **`crispr/base.html`** and fill `{% block content %}`, plus `{% block scripts %}` and
  `{% block extra_head %}` when needed. Add new pages to the navbar there.
- There is **no CSS framework and no CDN.** Use the design tokens in `_style.html` (`--ink`, `--accent`, `--changed`,
  `--card`, `--line`…), so light and dark themes both work. Avoid hard-coded colours.
- **JavaScript** is vanilla, wrapped in an IIFE and written to the DOM with `textContent` (or validated values for SVG).
  Reusable viewers live in partials (`_viewer3d.html`, `_avatar.html`).
- **Beginner first.** Lead with a plain sentence; put numbers and jargon behind `<details>` (*More details*, *Advanced*).
- **Accessibility:** icon-only buttons need `aria-label` and `title`, inputs need `<label>`s, canvases and SVGs need an
  `aria-label`, and **colour is never the only signal** (the avatar also lists each change in words).
- Respect `prefers-reduced-motion` for animation.
- Help-center styles live in `helpcenter/static/helpcenter/help.css` and reuse the same tokens.

---

## 8. User-facing text

- Write in **plain English** for someone who has never studied biology. Define a term the first time it appears or link to
  the glossary.
- **Say what is a simulation.** Anything that looks like a prediction (3D picture, avatar, guide quality, species swaps)
  must say it is a sketch, illustration or rule of thumb.
- Keep a sentence in one text node; values go in as template variables, not string concatenation in JavaScript.

---

## 9. The help center

The help center (`/help/`) mirrors the Partners one: **sections** contain **guides** written in Markdown, rendered by the
safe renderer in `helpmd.py` (raw HTML is escaped; links are limited to http(s), mailto, same-site paths and anchors).

- Starter content lives in **`helpcenter/seed.py`** (`SECTIONS`, `GUIDES`). `python manage.py seed_help` only adds what is
  missing and never rewrites a guide that staff edited (matching is by slug), so it is safe after every upgrade.
- Staff edit guides in the **Django admin** (*Help articles*). Drafts (`is_published=False`) are hidden from the public and
  visible to staff; staff reads are not counted in `views`.
- Search (`?q=`) matches every word against title, summary and body.
- Link guides with `/help/a/<slug>/`. A test fails if a seeded guide links to a slug that does not exist.
- Not ported from Partners: blog, changelog and per-version snapshots, comments and reactions, attachments, translations.

---

## 10. REST API and serializers

- Use `ModelSerializer`s for models; stateless endpoints (`/api/simulate/`, `/api/orthologs/`) use plain `Serializer`s.
- A serializer's `validate` dry-runs the engine so bad guides or donors become 400s.
- Document endpoints in `drf-yasg` (`/swagger/`) and in the *Developer API* guide.

---

## 11. Tests

```bash
cd genaxis && python manage.py test
```

- Every change ships with tests. Test the engine directly; use the Django test client for pages and the API.
- **Check invariants, not just examples**: coordinates match the sequence on both strands, rows stay column-aligned,
  every swap really encodes the donor residue, codons spell the protein.
- Test the honest edge cases: no swaps, frameshift, deleted residues, unknown DNA, unknown panel, drafts.
- Assert on a link or element, not on a word that may also appear in a description (see the help-center tests).
- JavaScript is exercised in headless Chrome during development (click, hover, avatar); keep logic in Python where you can.
- Tests never touch `db.sqlite3`; Django builds a throwaway database.

---

## 12. Documentation

| Change | Update |
| --- | --- |
| New feature visible to users | The matching guide in `helpcenter/seed.py` and the README *Features* section |
| New gene panel | `Panel` in `orthologs.py`, the *Abilities* guide, the README table |
| New endpoint | The *Developer API* guide and Swagger |
| New command or script | README *Run* and the *Developer API* guide |
| New code convention | This guide |

`sketch.md` files inside each app are generated by `generate_sketches.py`: regenerate them rather than editing them by
hand. `generate_guide.py` collects them into `project_documentation.pdf`.

---

## 13. Security, privacy and ethics

- **User sequences stay local.** No outside service ever receives them. External calls send only gene names and accessions.
- `SECRET_KEY` and `DEBUG` in `settings.py` are development values; set real ones from the environment before deploying.
- Escape everything: the Markdown renderer escapes raw HTML, and the avatar validates colours before writing SVG.
- GenAxis is a **thought-experiment tool, not a lab protocol.** Do not add wet-lab instructions or delivery methods. Every
  ability panel carries a safety note (germline editing restrictions, gene doping, risks of altering these genes).
- The avatar is an **illustration**. Do not describe it as a forecast of how anyone would look or perform.

---

## 14. Checklist for a new feature

- [ ] Logic is in the engine or helper modules, not in the view.
- [ ] Bad input gives a friendly message or a 400, never a 500.
- [ ] Heuristics and sketches are labelled as such.
- [ ] Beginner sentence first, jargon behind *More details*.
- [ ] Tests added; `python manage.py test` passes; `makemigrations --check --dry-run` is clean.
- [ ] Guide updated in `helpcenter/seed.py`; README and this guide updated if needed.
- [ ] `python generate_sketches.py` re-run.
- [ ] No user sequence leaves the machine; no wet-lab instructions added.
