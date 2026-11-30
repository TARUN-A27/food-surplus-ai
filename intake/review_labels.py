"""Write a page for checking the photo labels by eye (plan.md, Phase 6).

    uv run python -m intake.review_labels [data/photos/labels.csv]

It writes review.html next to labels.csv. Open it in a browser, change any category or diet that
is wrong, then press the button: it saves a corrected labels.csv to put back. The page and the
photos stay on this computer.
"""

import html
import sys
from pathlib import Path
from urllib.parse import quote

from intake.measure_photos import DEFAULT_LABELS, Photo, load_labels
from intake.photo_classifier import CATEGORY_PHRASES, DIET_PHRASES

PAGE = """<!doctype html>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Check the photo labels</title>
<style>
:root{color-scheme:light}
body{font:16px/1.4 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:16px;color:#14202b;background:#fff}
header{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ccd}
button{font:inherit;padding:8px 14px;margin-left:12px;cursor:pointer}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px;margin-top:14px}
figure{margin:0;border:1px solid #ccd;border-radius:8px;padding:8px}
figure.changed{border-color:#b45309;background:#fffbeb}
img{width:100%;height:190px;object-fit:contain;background:#f3f5f7}
figcaption{font-size:13px;word-break:break-all}
select{font:inherit;width:100%;margin-top:6px}
</style>
<header>
<b>Check each label against its photo.</b> Change what is wrong, then
<button id="save">Download corrected labels.csv</button>
<span><span id="n">0</span> changed of __COUNT__</span>
</header>
<main>
__ROWS__
</main>
<script>
const rows = [...document.querySelectorAll('figure')];
const quote = s => /[",\\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
document.addEventListener('change', () => {
  rows.forEach(r => r.classList.toggle('changed',
    [...r.querySelectorAll('select')].some(s => s.value !== s.dataset.was)));
  document.getElementById('n').textContent = document.querySelectorAll('.changed').length;
});
document.getElementById('save').onclick = () => {
  const lines = ['file,category,diet,kg', ...rows.map(r => [r.dataset.file,
    ...[...r.querySelectorAll('select')].map(s => s.value), r.dataset.kg].map(quote).join(','))];
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([lines.join('\\n') + '\\n'], {type: 'text/csv'}));
  link.download = 'labels.csv';
  link.click();
};
</script>
"""


def _select(options, chosen):
    items = "".join(
        f'<option value="{value}"{" selected" if value == chosen else ""}>{value.replace("_", " ")}</option>'
        for value in options
    )
    return f'<select data-was="{chosen}">{items}</select>'


def build(photos: list[Photo], folder: Path) -> str:
    cards = []
    for photo in photos:
        relative = photo.file.relative_to(folder).as_posix()
        kg = f"{photo.kg:g}" if photo.kg is not None else ""
        cards.append(
            f'<figure data-file="{html.escape(relative)}" data-kg="{kg}">'
            f'<img src="{quote(relative)}" alt="" loading="lazy">'
            f"<figcaption>{html.escape(photo.file.name)}"
            f"{_select(CATEGORY_PHRASES, photo.category)}{_select(DIET_PHRASES, photo.diet)}"
            "</figcaption></figure>"
        )
    return PAGE.replace("__COUNT__", str(len(photos))).replace("__ROWS__", "\n".join(cards))


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0] if args else DEFAULT_LABELS)
    try:
        photos = load_labels(path)
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    page = path.parent / "review.html"
    page.write_text(build(photos, path.parent), encoding="utf-8")
    print(f"Wrote {page}\nOpen it in a browser, fix what is wrong, and save the corrected labels.csv.")


if __name__ == "__main__":
    main()
