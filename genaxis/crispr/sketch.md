# 🧾 Crispr App

This module was documented automatically from the app's real files.


---
## 📦 App structure

- **Models:** Species, Gene, CrisprEdit
- **Serializers:** SpeciesSerializer, GeneSerializer, CrisprEditSerializer
- **Views (ViewSets):** SpeciesViewSet, GeneViewSet, CrisprEditViewSet
- **Function-based views:** simulator, edit_detail, _positions, ortholog_page
- **URLs:** mapped automatically


---
## 🧩 Models

### `Species`

| Field | Type |
|-------|------|
| `id` | `UUIDField` |
| `name` | `CharField` |
| `scientific_name` | `CharField` |
| `common_name` | `CharField` |
| `created_at` | `DateTimeField` |
| `updated_at` | `DateTimeField` |


### `Gene`

| Field | Type |
|-------|------|
| `id` | `UUIDField` |
| `species` | `ForeignKey` |
| `name` | `CharField` |
| `sequence` | `TextField` |
| `bin` | `PositiveSmallIntegerField` |
| `chrom` | `CharField` |
| `strand` | `CharField` |
| `txStart` | `PositiveIntegerField` |
| `txEnd` | `PositiveIntegerField` |
| `cdsStart` | `PositiveIntegerField` |
| `cdsEnd` | `PositiveIntegerField` |
| `exonCount` | `PositiveIntegerField` |
| `exonStarts` | `TextField` |
| `exonEnds` | `TextField` |
| `score` | `IntegerField` |
| `exonFrames` | `TextField` |
| `created_at` | `DateTimeField` |
| `updated_at` | `DateTimeField` |


### `CrisprEdit`

| Field | Type |
|-------|------|
| `id` | `UUIDField` |
| `gene` | `ForeignKey` |
| `target_sequence` | `CharField` |
| `replacement_sequence` | `CharField` |
| `mode` | `CharField` |
| `pam` | `CharField` |
| `indel` | `IntegerField` |
| `hdr_delete` | `PositiveIntegerField` |
| `seed` | `IntegerField` |
| `edited_sequence` | `TextField` |
| `strand` | `CharField` |
| `cut_position` | `PositiveIntegerField` |
| `effect` | `CharField` |
| `original_protein` | `TextField` |
| `edited_protein` | `TextField` |
| `report` | `JSONField` |
| `created_at` | `DateTimeField` |
| `updated_at` | `DateTimeField` |



---
## 🔗 Serializers

- `SpeciesSerializer`
- `GeneSerializer`
- `CrisprEditSerializer`

---
## 🔗 Views (ViewSets)

- `SpeciesViewSet`
- `GeneViewSet`
- `CrisprEditViewSet`

---
## 🔧 Function-based views

- `simulator`
- `edit_detail`
- `_positions`
- `ortholog_page`

---
## 🌐 URLs

- `router.register(r'species', SpeciesViewSet)`
- `router.register(r'genes', GeneViewSet)`
- `router.register(r'edits', CrisprEditViewSet)`
- `path('simulate/', SimulateView.as_view(), name='simulate'),`
- `path('orthologs/', OrthologSimulateView.as_view(), name='api-orthologs'),`
- `path('', include(router.urls)),`
- `path('', simulator, name='simulator'),`
- `path('orthologs/', ortholog_page, name='orthologs'),`
- `path('edits/<uuid:pk>/view/', edit_detail, name='edit-detail'),`