import ast
import os
from textwrap import indent

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# ============================
#   MODELS PARSER
# ============================
def parse_models(models_path):
    if not os.path.isfile(models_path):
        return []

    with open(models_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    models_info = []

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):

            # Captura bases como:
            #   Model
            #   models.Model
            #   AbstractModel
            #   models.AbstractModel
            base_names = []
            for b in node.bases:
                if isinstance(b, ast.Name):
                    base_names.append(b.id)
                elif isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name):
                    base_names.append(f"{b.value.id}.{b.attr}")

            if "Model" in base_names or "models.Model" in base_names:
                fields = []

                for stmt in node.body:
                    if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):

                        # Identifica tipo do field, suportando:
                        #   models.CharField
                        #   models.ForeignKey
                        #   ArrayField
                        #   JSONField
                        func = stmt.value.func

                        if isinstance(func, ast.Attribute):
                            field_type = func.attr
                        elif isinstance(func, ast.Name):
                            field_type = func.id
                        else:
                            continue

                        field_name = stmt.targets[0].id
                        fields.append((field_name, field_type))

                models_info.append((node.name, fields))

    return models_info


# ============================
#   SERIALIZERS PARSER
# ============================
def parse_serializers(serializers_path):
    if not os.path.isfile(serializers_path):
        return []

    with open(serializers_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    serializers_info = []

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):

            base_names = []
            for b in node.bases:
                if isinstance(b, ast.Name):
                    base_names.append(b.id)
                elif isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name):
                    base_names.append(f"{b.value.id}.{b.attr}")

            if (
                "ModelSerializer" in base_names
                or "serializers.ModelSerializer" in base_names
            ):
                serializers_info.append(node.name)

    return serializers_info


# ============================
#   VIEWS AND VIEWSETS PARSER
# ============================
def parse_views(views_path):
    if not os.path.isfile(views_path):
        return []

    with open(views_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    viewsets = []
    function_views = []

    for node in tree.body:   # top level only: methods inside a class are not function views
        if isinstance(node, ast.ClassDef):

            base_names = []
            for b in node.bases:
                if isinstance(b, ast.Name):
                    base_names.append(b.id)
                elif isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name):
                    base_names.append(f"{b.value.id}.{b.attr}")

            if (
                "ModelViewSet" in base_names
                or "viewsets.ModelViewSet" in base_names
            ):
                viewsets.append(node.name)

        elif isinstance(node, ast.FunctionDef):
            function_views.append(node.name)

    return viewsets, function_views


# ============================
#   URLS PARSER
# ============================
def parse_urls(urls_path):
    if not os.path.isfile(urls_path):
        return []

    with open(urls_path, "r", encoding="utf-8") as f:
        content = f.read()

    endpoints = []

    for line in content.splitlines():
        if "path(" in line or "router.register" in line:
            endpoints.append(line.strip())

    return endpoints


# ============================
#   MARKDOWN GENERATOR
# ============================
def generate_markdown(app_path, app_name):
    models_info = parse_models(os.path.join(app_path, "models.py"))
    serializers = parse_serializers(os.path.join(app_path, "serializers.py"))
    views_file = "views.py" if os.path.isfile(os.path.join(app_path, "views.py")) else "help_views.py"
    views, function_views = parse_views(os.path.join(app_path, views_file))
    urls = parse_urls(os.path.join(app_path, "urls.py"))

    md = [f"# 🧾 {app_name.capitalize()} App\n"]

    md.append("This module was documented automatically from the app's real files.\n")

    # -----------------------------------------
    # Overview
    # -----------------------------------------
    md.append("\n---\n## 📦 App structure\n")

    md.append("- **Models:** " + (", ".join([m[0] for m in models_info]) or "_None found_"))
    md.append("- **Serializers:** " + (", ".join(serializers) or "_None found_"))
    md.append("- **Views (ViewSets):** " + (", ".join(views) or "_None_"))
    md.append("- **Function-based views:** " + (", ".join(function_views) or "_None_"))
    md.append("- **URLs:** mapped automatically\n")

    # -----------------------------------------
    # Models
    # -----------------------------------------
    md.append("\n---\n## 🧩 Models\n")

    if not models_info:
        md.append("_No models found._\n")

    for model_name, fields in models_info:
        md.append(f"### `{model_name}`\n")
        md.append("| Field | Type |")
        md.append("|-------|------|")
        for field, ftype in fields:
            md.append(f"| `{field}` | `{ftype}` |")
        md.append("\n")

    # -----------------------------------------
    # Serializers
    # -----------------------------------------
    md.append("\n---\n## 🔗 Serializers\n")
    if not serializers:
        md.append("_No serializers found._")
    else:
        md.extend([f"- `{s}`" for s in serializers])

    # -----------------------------------------
    # Views
    # -----------------------------------------
    md.append("\n---\n## 🔗 Views (ViewSets)\n")
    if not views:
        md.append("_No ViewSets found._")
    else:
        md.extend([f"- `{v}`" for v in views])

    # -----------------------------------------
    # Function-based views
    # -----------------------------------------
    md.append("\n---\n## 🔧 Function-based views\n")
    if not function_views:
        md.append("_No functions found._")
    else:
        md.extend([f"- `{v}`" for v in function_views])

    # -----------------------------------------
    # URLs
    # -----------------------------------------
    md.append("\n---\n## 🌐 URLs\n")
    if not urls:
        md.append("_No endpoints found._")
    else:
        md.extend([f"- `{u}`" for u in urls])

    return "\n".join(md)


# ============================
#   SKETCHES FOR EVERY APP
# ============================
def generate_all_sketches():
    for item in sorted(os.listdir(BASE_DIR)):
        app_path = os.path.join(BASE_DIR, item)

        if os.path.isdir(app_path) and os.path.isfile(os.path.join(app_path, "models.py")):
            md_content = generate_markdown(app_path, item)

            sketch_path = os.path.join(app_path, "sketch.md")
            with open(sketch_path, "w", encoding="utf-8") as f:
                f.write(md_content)

            print(f"[OK] Sketch generated for: {item}")


if __name__ == "__main__":
    generate_all_sketches()
