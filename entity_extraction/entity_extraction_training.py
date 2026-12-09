from pathlib import Path
import random
import re
import spacy
from spacy.training import Example
from spacy.util import filter_spans, minibatch

DATA_FILE = Path(r"D:\PythonApplication\expense_AI\EXP_AI\training_data_10000.txt")
MODEL_OUT = Path("expense_custom_model")

nlp = spacy.load("en_core_web_sm")
ner = nlp.get_pipe("ner")

training_data: list[tuple[str, list[tuple[str, str]]]] = []

with DATA_FILE.open("r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line or "||" not in line:
            continue
        text, raw_ents = line.split("||", 1)
        text = text.strip()
        entities: list[tuple[str, str]] = []
        for item in raw_ents.split(";"):
            item = item.strip()
            if ":" in item:
                phrase, label = item.rsplit(":", 1)
                phrase, label = phrase.strip(), label.strip()
                if phrase and label:
                    entities.append((phrase, label))
                    ner.add_label(label)
        if text and entities:
            training_data.append((text, entities))

examples: list[Example] = []
for text, entities in training_data:
    doc = nlp.make_doc(text)
    spans = []
    used_ranges: list[tuple[int, int]] = []

    for phrase, label in entities:
        pattern = r"(?<!\w)" + re.escape(phrase) + r"(?!\w)"
        matched = None
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            start, end = m.start(), m.end()
            if not any(start < u_end and end > u_start for u_start, u_end in used_ranges):
                matched = (start, end)
                used_ranges.append(matched)
                break

        if matched is not None:
            start, end = matched
            span = doc.char_span(start, end, label=label, alignment_mode="contract")
            if span is not None:
                spans.append(span)

    doc.ents = filter_spans(spans)
    examples.append(
        Example.from_dict(
            doc,
            {"entities": [(e.start_char, e.end_char, e.label_) for e in doc.ents]},
        )
    )

optimizer = nlp.resume_training()
other_pipes = [p for p in nlp.pipe_names if p != "ner"]

with nlp.disable_pipes(*other_pipes):
    for epoch in range(15):
        random.shuffle(examples)
        losses: dict[str, float] = {}
        for batch in minibatch(examples, size=32):
            nlp.update(batch, drop=0.2, sgd=optimizer, losses=losses)
        print(f"Epoch {epoch + 1:02d}/15: {losses}")

MODEL_OUT.mkdir(parents=True, exist_ok=True)
nlp.to_disk(MODEL_OUT)
print(f"Saved model to '{MODEL_OUT}'")