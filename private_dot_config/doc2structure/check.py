"""The self-check of one result against the PDF's own text layer: every run of digits in the output for a page
must stand in that page's text layer and the other way round, a page with text in the file must have output, and
every element needs a page and a box. It guards against a page or a table dropped without a word, digits
reordered or invented, and text that cannot be traced to a page and a box. Files that are not a PDF with a text
layer are not checked; the result says why."""
import collections
import re
import subprocess

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
SHOWN = 20


def is_pdf(path):
    with open(path, "rb") as handle:
        return b"%PDF-" in handle.read(1024)


def layer_pages(path, pages):
    """The text layer per page number, from pdftotext -layout; PAGES is (first, last) or None."""
    command = ["pdftotext", "-layout", "-enc", "UTF-8"]
    first = 1
    if pages:
        first = pages[0]
        command += ["-f", str(pages[0]), "-l", str(pages[1])]
    run = subprocess.run(command + [str(path), "-"], capture_output=True, text=True)
    if run.returncode != 0:
        raise RuntimeError(f"pdftotext ended with code {run.returncode}: {run.stderr.strip()[-300:]}")
    texts = run.stdout.split("\f")
    if texts and not texts[-1].strip():
        texts = texts[:-1]
    return {first + index: text for index, text in enumerate(texts)}


def output_pages(doc):
    """Per page: the numbers of the output and its count of characters; page headers and footers count on every
    page they stand on."""
    numbers = collections.defaultdict(collections.Counter)
    chars = collections.Counter()

    def add(page, text):
        numbers[page].update(NUMBER.findall(text))
        chars[page] += len(text)

    for element in doc["elements"]:
        if element["type"] != "table" and element["page"] is not None:
            add(element["page"], element["text"])
    for table in doc["tables"]:
        for cell in table["cells"]:
            if cell["page"] is not None:
                add(cell["page"], cell["text"])
    for entry in doc["page_headers_footers"]:
        for page in entry["pages"]:
            add(page, entry["text"])
    return numbers, chars


def run(doc, path, pages):
    """The check's result for meta.json; its "findings" lists every finding as one line of text."""
    if not is_pdf(path):
        return {"status": "skipped", "reason": "not a PDF", "findings": []}
    try:
        layer = layer_pages(path, pages)
    except RuntimeError as error:
        return {"status": "failed", "reason": str(error),
                "findings": [f"the text layer could not be read for the check: {error}"]}
    if len("".join(layer.values()).strip()) < 20:
        return {"status": "skipped", "reason": "the PDF has no text layer", "findings": []}

    in_output, chars = output_pages(doc)
    findings = []
    total_layer = total_out = n_invented = n_dropped = 0
    empty = []
    for number in sorted(set(layer) | set(in_output)):
        have = collections.Counter(NUMBER.findall(layer.get(number, "")))
        got = in_output.get(number, collections.Counter())
        total_layer += sum(have.values())
        total_out += sum(got.values())
        for token, count in sorted((got - have).items()):
            n_invented += count
            findings.append(f"page {number}: the number {token} (x{count}) is not in the page's text layer")
        for token, count in sorted((have - got).items()):
            n_dropped += count
            findings.append(f"page {number}: the number {token} (x{count}) of the page's text layer is not in the output")
        if len(layer.get(number, "").strip()) >= 20 and chars[number] == 0:
            empty.append(number)
            findings.append(f"page {number}: the file has text there and the output has nothing")

    unplaced = 0
    for element in doc["elements"]:
        missing = [k for k in ("page", "bbox") if element[k] is None]
        if missing:
            unplaced += 1
            findings.append(f"{element['id']} ({element['type']}): no {' and no '.join(missing)}")
    for entry in doc["page_headers_footers"]:
        if not entry["pages"] or entry["bbox"] is None:
            unplaced += 1
            findings.append(f"{entry['type']} {entry['text'][:40]!r}: no page or no box")

    return {
        "status": "done",
        "numbers_in_text_layer": total_layer,
        "numbers_in_output": total_out,
        "numbers_not_in_text_layer": n_invented,
        "numbers_missing_from_output": n_dropped,
        "pages_without_output": empty,
        "elements_without_page_or_box": unplaced,
        "findings": findings,
    }


def summary(result):
    """One line for stderr."""
    if result["status"] != "done":
        return f"self-check {result['status']}: {result.get('reason')}"
    return (
        f"self-check: numbers not in the text layer: {result['numbers_not_in_text_layer']}; "
        f"numbers of the text layer missing from the output: {result['numbers_missing_from_output']}; "
        f"pages with text and no output: {result['pages_without_output']}; "
        f"elements without page or box: {result['elements_without_page_or_box']}"
    )
