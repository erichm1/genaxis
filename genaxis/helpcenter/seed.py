"""Starter help center. `seed()` only creates what is missing: edited or deleted-on-purpose articles are never
rewritten (matching is by slug), so it is safe to run again after an upgrade.

When a feature visible to users changes, update the matching guide here (see GUIDE.md, "Documentation")."""
from .models import HelpArticle, HelpSection

SECTIONS = [
    # slug, title, description
    ("getting-started", "Getting started", "What GenAxis is, and your first edit in two minutes."),
    ("how-crispr-works", "How CRISPR works", "Plain-words explanations. No biology degree needed."),
    ("using-genaxis", "Using GenAxis", "Each screen, step by step, and how to read the results."),
    ("reference", "Reference", "Glossary, limits and ethics, and the developer API."),
]

GUIDES = [
    # section, slug, title, summary, body
    ("getting-started", "welcome", "Welcome to GenAxis",
     "What GenAxis is for and where to start.",
     """GenAxis lets you **simulate gene editing with CRISPR** on a computer, and see what an edit would do to the protein a gene makes.

## What you can do

- **Edit a gene.** Paste a gene, choose where to cut, and see the DNA, the protein and a 3D sketch before and after.
- **Compare species.** Take a human gene and borrow the "upgrades" of an animal with a special ability: UV vision, muscle,
  stamina at altitude, echolocation-grade hearing or a keen nose.
- **See your avatar.** Every finished edit shows up on a simple person: its colour, size and material.

## Where things are

The top bar has **Edit a gene**, **Compare species** and **Help & guides** (this help center). Developers also get an **API** link.

> GenAxis is a **learning and exploring tool**. It follows the textbook mechanism but cannot predict how a real edit would
> work. Read [Limits and ethics](/help/a/limits-and-ethics/) before drawing conclusions.
"""),
    ("getting-started", "quickstart", "2-minute quickstart",
     "Your first simulated edit, step by step.",
     """1. Open [Edit a gene](/). A sample gene is already filled in.
2. Press **Find cutting spots**. You get a ranked list of places where CRISPR could cut.
3. Leave the top one selected and press **Simulate the edit**.
4. Read the **big sentence** at the top. It tells you what happened to the protein in plain English.
5. Scroll down to *see* it: the DNA at the cut, the protein before and after, and a rotatable 3D sketch.

## Switch a gene off

Under **More options** set *Letters added (+) or removed (−)* to **-1** and simulate again. One missing letter shifts the
reading frame and usually breaks the protein. [Why?](/help/a/one-missing-letter/)

## Try borrowing from an animal

Open [Compare species](/orthologs/), pick an ability, keep the default choices and press **Simulate**. Then look at your
avatar. [How it works](/help/a/compare-species/)
"""),

    ("how-crispr-works", "crispr-in-plain-words", "CRISPR in plain words",
     "Genes, proteins, and the find-and-cut idea.",
     """Your DNA is a very long text written in four letters: **A, C, G, T**. A **gene** is one "recipe" in that text. The cell
reads it in three-letter words called **codons**, and each word picks one **amino acid**. A chain of amino acids folds into a
**protein**: the machines that do the work in your body.

CRISPR-Cas9 is a way to edit that text. Think of it as **find-and-cut**.

| Part | What it is |
|------|------------|
| **Cas9** | The scissors. It cuts both strands of DNA. |
| **Guide RNA** | The GPS address: a 20-letter match for the spot you want to cut. |
| **PAM** | A short "docking tag" (`NGG`) that must sit right next to the spot. No tag, no cut. |

Cas9 cuts about 3 letters before the PAM. Then the cell repairs the break by itself. [How?](/help/a/repair-nhej-hdr/)
"""),
    ("how-crispr-works", "repair-nhej-hdr", "How the cell repairs the cut",
     "Sloppy glue (NHEJ) versus copying a template (HDR).",
     """After the cut, the cell repairs the DNA in one of two ways. GenAxis lets you choose which to simulate.

## Sloppy glue (NHEJ)

The cell joins the ends and often **adds or deletes a few letters by accident**. This is how genes get *switched off*.
In GenAxis this is **Cut and let the cell repair it**. Leave *Letters added or removed* empty for a typical random outcome,
or type a number to choose it.

## Copy from a template (HDR)

If you supply a DNA piece, the cell can **copy it in**. This is how you make a *precise* change. It is much less common and
much harder in real life. In GenAxis this is **Cut and paste in my own DNA piece**: give the piece, and how many original
letters it replaces.

## Which should I use?

| Goal | Use |
|------|-----|
| See a gene broken | Sloppy glue, with -1 or +1 |
| Make one exact change | Copy from a template |
| Just explore | Sloppy glue, default |
"""),
    ("how-crispr-works", "one-missing-letter", "Why one missing letter is a big deal",
     "Reading frames, frameshifts and early stops.",
     """Because the cell reads in three-letter words, deleting one letter shifts every word after it:

```text
before:  ATG GCT AGC AAA GGA GAA GAA CTT
         M   A   S   K   G   E   E   L

after :  ATG GCT AGC AAG GAG AAG AAC TT      (the first A of AAA was deleted)
         M   A   S   K   E   K   N   ...     <- everything after the edit changes
```

That is called a **frameshift**. It usually scrambles the protein or ends it early (a new "stop" word appears by chance), which
is why one tiny cut can switch a gene off.

Edits that add or remove a **multiple of three** letters (3, 6, 9…) are **in-frame**: a few amino acids are added or removed,
but the rest stays in order, so the protein may still work.
"""),

    ("using-genaxis", "edit-a-gene", "Edit a gene",
     "The three steps of the main screen.",
     """## 1. Your DNA

Paste a gene's DNA (A, C, G, T; FASTA is fine) or keep the sample. Choose the kind of edit.

## 2. Pick where to cut

Press **Find cutting spots**. Each spot needs a 20-letter *guide*. Guides are ranked **Good / OK / Poor** (a rough rule of thumb:
balanced letters, no long repeats); the top one is **recommended**.

## 3. See the result

You get a one-sentence verdict, then pictures of the DNA, the protein and a 3D sketch. [How to read them](/help/a/reading-results/)

## More options

| Option | What it does |
|--------|--------------|
| Letters added (+) or removed (−) | Choose the exact size of the random repair |
| DNA piece to paste in | The template for the *paste in* edit |
| Letters it replaces | How many original letters the pasted piece replaces |
| Repeatable-random number | Makes a random outcome the same every time |
| PAM | Leave as `NGG` unless you know you need another |

After a result, the input form folds into **Change the DNA or the edit and try again**.
"""),
    ("using-genaxis", "reading-results", "Reading the results",
     "Verdicts, the DNA picture and the protein picture.",
     """## The verdict

The coloured label above the big sentence is a quick guide:

| Label | Meaning |
|-------|---------|
| **Little or no effect** | **Silent**: the DNA changed but the protein is identical. |
| **Possible effect** | **Missense**: some amino acids swapped. **In-frame indel**: a few added or removed, the rest intact. The protein *might* still work. |
| **Likely breaks the protein** | **Frameshift**: everything after the edit is scrambled. **Nonsense**: a new "stop" ends the protein early. **Start-loss**: the protein can't start. |

## The DNA picture

Top line is the original, bottom line is after the edit. **Yellow** is the guide's target, **orange** the PAM, the **red line** the cut,
**green** letters added and **pink** letters removed.

## The protein picture

Each letter is one amino acid. A blue bar means unchanged, red means changed. Under *Advanced* you can open the
water-loving versus water-avoiding plot (hydropathy), and a list of look-alike spots the guide might also cut. That list only
searches the DNA you pasted, not a whole genome.
"""),
    ("using-genaxis", "three-d-picture", "The 3D picture",
     "Turn it, hover it and click it to see what an edit did.",
     """The 3D picture is a **sketch** of the protein chain before and after the edit. Each dot is one amino acid.

| Do this | To get this |
|---------|-------------|
| **Drag** | Turn both views together |
| **Scroll** | Zoom |
| **Hover** a dot | Its amino acid and number |
| **Click anywhere on the chain** | A card with the amino acid before and after, the DNA letters behind it, its structure, and how far the nearest edit is |
| **Esc** or **×** | Close the card |

**Colours:** blue is a spiral, teal a flat strand, grey a loose loop, red a changed amino acid. A ring on the *before* chain marks what
gets replaced. Use **Pause spinning**, **Hide dots** and **Reset view** under the picture.

> It is **not** the real folded shape. It is drawn from a simple prediction of which parts form spirals, strands and loops, so it shows
> *where* the edits land, not how the protein really folds.
"""),
    ("using-genaxis", "compare-species", "Compare species",
     "Borrow the upgrades of an animal with a special ability.",
     """Many animals have a special ability because of small differences in a gene we also have. **Compare species** lines up the human
protein with the animal's, lists every difference, and works out the smallest DNA change that would copy each one, and whether CRISPR
could even reach it.

## Steps

1. Pick an **ability** (see [Abilities you can compare](/help/a/abilities/)).
2. Pick the **animal** to borrow from and **how much to copy**.
3. Read the verdict. Look at your [avatar](/help/a/avatar/) and the protein pictures.
4. Under **Advanced** you can tick individual swaps and see the guides you would need.

## How much to copy

| Choice | Means |
|--------|-------|
| A small, realistic set (one guide) | The most swaps one cut can reach. Best place to start. |
| Only gentle swaps | Similar amino acids only |
| Only one-letter DNA changes | The easiest edits |
| Everything a cut can reach | Every swap within 20 letters of a cut |
| Everything | Unrealistic: needs many guides |

## Good to know

- It does **not** know which differences cause the ability. Many do nothing.
- Some abilities come from *losing* a gene (extra muscle from myostatin), not copying one. The page tells you when that applies.
- It is a thought experiment about DNA text, not a plan.
"""),
    ("using-genaxis", "abilities", "Abilities you can compare",
     "The genes and animals available, and what to expect.",
     """Sequences are NCBI RefSeq records. Entries marked *predicted* come from computer-annotated genomes.

| Ability | Gene | Compared with | What to know |
|---------|------|---------------|--------------|
| UV / violet vision | SWS1 opsin (OPN1SW) | zebrafish, chicken | Colour sensitivity depends on a few key positions; GenAxis does not know which |
| Muscle mass | MSTN (myostatin) | cattle, dog | Double muscling comes from **losing** the gene, so use *Edit a gene* to knock it out |
| High-altitude oxygen use | EPAS1 (HIF-2α) | yak, dog | Altitude adaptation involves many genes; yak and dog are predicted records |
| Oxygen carrying | HBB (hemoglobin β) | bar-headed goose | The goose flies over the Himalaya; its advantage comes from few substitutions |
| Echolocation-grade hearing | Prestin (SLC26A5) | horseshoe bat, little brown bat, dolphin | Bats and dolphins changed many genes; prestin is only one |
| Smell signal | CNGA2 | dog, elephant | Nearly identical across mammals, so few differences |
| One odour receptor | OR5AN1 (musk) | dog | One of roughly 400 receptors in people; dogs have well over 800 |

Each page has a short safety note, with more under **Why this matters**.
"""),
    ("using-genaxis", "avatar", "Your avatar",
     "How a finished edit shows up on a person.",
     """After a result you see **Your avatar**: a friendly 3D character that picks up your edits. Use **Male** or **Female** under the picture to
choose which one you see. It is an **illustration to help you picture the idea, not a prediction**. Real people would not look like this.

## What the avatar shows

| Part | Body region | What you see |
|------|-------------|--------------|
| Eyes | UV / violet vision | a coloured, glassy glow in the eyes |
| Ears | Hearing | larger ears with fine ridges, and sound waves when large |
| Nose | Smell | a larger, moist, glossy nose, with scent drifting in when large |
| Muscle | Muscle mass | broader shoulders and striped muscle fibre on the arms |
| Chest | Oxygen use at altitude | lungs with branching blood vessels |
| Blood | Oxygen carrying | blood vessels on the neck and arms, with a soft pulse |

- **Colour** tells you which animal it came from (for example a violet glow for zebrafish UV, blue for dolphin ears).
- **Size** shows how much of the human-to-animal gap your edit closed. Copying everything gives the full effect; a few swaps give a small one.
- **Material** is the kind of tissue.

## Rules worth knowing

- **Muscle only grows when the gene is switched off.** Copying cattle's normal MSTN does nothing to the avatar; knocking out the human MSTN gene
  in *Edit a gene* gives the "double-muscled" look.
- **Breaking a gene shows as loss.** If you break the hearing gene, the ears turn grey and fade, not grow.
- **Small in-frame changes** are marked but keep their size, because we cannot tell if the ability gets better or worse.
- **Unknown DNA** (a gene we have no trait for) leaves the avatar as it is.

Edits from other pages are **kept in this browser** and added to the same person, so you can combine eyes, ears, nose and muscle. Your Male or Female
choice is remembered too. Press **Reset avatar** to start again. Nothing is sent to a server.
"""),

    ("reference", "glossary", "Glossary",
     "Short definitions of every term used in GenAxis.",
     """| Term | Meaning |
|------|---------|
| **Gene** | A stretch of DNA that holds the recipe for one protein |
| **Codon** | A three-letter DNA word that picks one amino acid |
| **Amino acid** | A building block of proteins. There are 20 kinds, written as single letters (M, A, K…) |
| **Protein** | A chain of amino acids that folds up and does a job in the cell |
| **Cas9** | The protein that cuts DNA: the "scissors" |
| **Guide (gRNA)** | A 20-letter address that tells Cas9 where to cut |
| **PAM** | A short tag next to the target (`NGG` for the usual Cas9) that Cas9 needs in order to cut |
| **NHEJ** | "Sloppy glue" repair: joins the ends and often adds or removes letters |
| **HDR** | Repair that copies a DNA template you supply, for precise changes |
| **Indel** | An *in*sertion or *del*etion of DNA letters |
| **Frameshift** | An indel that is not a multiple of three letters, scrambling everything after it |
| **Missense / Nonsense / Silent** | An amino acid swapped / an early stop signal / no change to the protein |
| **Off-target** | A look-alike spot elsewhere in the DNA that the guide might cut by mistake |
| **Ortholog** | The same gene in a different species |
| **Opsin** | A light-sensing protein in the eye. Different opsins see different colours |
| **Myostatin (MSTN)** | A protein that puts the brake on muscle growth |
| **Prestin** | The ear's amplifier protein, in the outer hair cells |
| **Hydropathy** | How much parts of a protein like or avoid water |
"""),
    ("reference", "limits-and-ethics", "Limits and ethics",
     "What GenAxis cannot do, and why it is a thought experiment.",
     """## What it cannot do

- It is a **simulation for learning and exploring**. It follows the textbook mechanism but cannot predict how well a real edit would work.
- Guide "quality" and the random repair outcomes are **simple rules of thumb**, not trained predictions.
- The look-alike spot check only searches the DNA you paste in, not a whole genome.
- The 3D picture is a **schematic**, not a predicted fold.
- It does not know which differences between species cause an ability, or whether an edit would be safe.
- The avatar is an illustration, not a forecast of how anyone would look or perform.

## Ethics and the law

- GenAxis is **not a lab protocol**.
- Editing human embryos or the germline is banned or tightly restricted in most countries.
- Using gene editing to boost sports performance is banned as **gene doping**.
- Changing muscle, oxygen-sensing, hearing or smell genes can cause real harm (for example heart and blood effects, or pain from everyday sound).
- Vision gene therapies that exist are **somatic** (they treat one person) and run as clinical trials.

Your sequences stay on your own machine. GenAxis does not send them to any outside service.
"""),
    ("reference", "developer-api", "Developer API",
     "REST endpoints and the commands that keep the docs in sync.",
     """Interactive docs are at [/swagger/](/swagger/) and [/redoc/](/redoc/).

| Endpoint | What it does |
|----------|--------------|
| `POST /api/simulate/` | Stateless simulation. Without `guide` it lists candidate guides |
| `GET /api/genes/{id}/guides/` | Candidate guides for a stored gene |
| `POST /api/edits/` | Store an edit; the response has a `view_url` for the visual page |
| `GET /api/orthologs/` | List the gene panels; add `?panel=prestin` for its sequences |
| `POST /api/orthologs/` | Run a cross-species swap (`panel`, `donor`, `preset` or `positions`) |

## Commands

```text
python manage.py migrate
python manage.py seed_help        # create the starter help center (never rewrites edited guides)
python manage.py test             # run the tests
python generate_sketches.py       # regenerate each app's sketch.md
```

Guides are edited in the Django admin (**Help articles**). See `GUIDE.md` for the code conventions.
"""),
]


def seed():
    """Create the missing sections and guides. Returns (sections_created, guides_created)."""
    sections = guides = 0
    by_slug = {}
    for order, (slug, title, description) in enumerate(SECTIONS, start=1):
        section, created = HelpSection.objects.get_or_create(
            slug=slug, defaults={"title": title, "description": description, "order": order * 10})
        sections += created
        by_slug[slug] = section
    for order, (section_slug, slug, title, summary, body) in enumerate(GUIDES, start=1):
        _, created = HelpArticle.objects.get_or_create(
            slug=slug, defaults={"section": by_slug[section_slug], "title": title, "summary": summary,
                                 "body": body, "order": order * 10})
        guides += created
    return sections, guides
