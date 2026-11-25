from __future__ import annotations

from app.llm.client import LlmClient, LlmError, image_part, parse_json, traced_complete

from .ocr import OcrPage, OcrWord

PAGE_WIDTH = 1000
LINE_HEIGHT = 10
LINE_STEP = 20

PROMPT = """You are an OCR engine. Transcribe every piece of text in this image exactly as printed.
Return JSON only: {"lines": [[cell, cell, ...], ...]}.
- One entry per visual line, top to bottom.
- A line with several separated blocks or table columns becomes several cells, left to right.
- In a table, give one entry per table row with exactly one cell per column, in column order. Use "" for an
  empty cell. Text stacked inside one cell (for example a date with the time under it) goes in the same cell,
  separated by a newline.
- A row of labels with their values printed underneath stays as two entries with the same number of cells.
- Copy numbers, signs, dots, commas, dates and names character for character. Do not translate, fix,
  summarize, compute or add anything."""


def cell_lines(value) -> list[str]:
    return [
        " ".join(part.split()) for part in str(value or "").splitlines() if part.strip()
    ]


def layout(lines: list) -> OcrPage:
    words: list[OcrWord] = []
    top = 0
    for line in lines:
        cells = line if isinstance(line, list) else [line]
        if not cells:
            continue
        width = PAGE_WIDTH / len(cells)
        depth = 1
        for index, cell in enumerate(cells):
            parts = cell_lines(cell)
            depth = max(depth, len(parts))
            for row, text in enumerate(parts):
                y0 = top + row * LINE_STEP
                words.append(
                    OcrWord(
                        text,
                        index * width + 0.1 * width,
                        y0,
                        (index + 1) * width - 0.1 * width,
                        y0 + LINE_HEIGHT,
                    )
                )
        top += depth * LINE_STEP
    return OcrPage(width=PAGE_WIDTH, height=max(top, LINE_STEP), words=words)


class VisionOcrEngine:
    def __init__(
        self, llm: LlmClient, px=None, max_tokens: int = 16000, workers: int = 8
    ) -> None:
        self.llm = llm
        self.px = px
        self.max_tokens = max_tokens
        self.model = llm.model
        self.workers = workers
        self.name = f"vision:{llm.model}"

    def read(self, image: bytes) -> OcrPage:
        mime = "image/jpeg" if image[:3] == b"\xff\xd8\xff" else "image/png"
        messages = [
            {
                "role": "user",
                "content": [{"type": "text", "text": PROMPT}, image_part(image, mime)],
            }
        ]
        if self.px is not None:
            result = traced_complete(
                self.px,
                "vision_ocr",
                self.llm,
                messages,
                max_tokens=self.max_tokens,
                json_mode=True,
            )
        else:
            result = self.llm.complete(
                messages, max_tokens=self.max_tokens, json_mode=True
            )
        if result.truncated:
            raise LlmError("vision OCR answer was cut off")
        data = parse_json(result.text)
        lines = data.get("lines") if isinstance(data, dict) else data
        if not isinstance(lines, list):
            raise LlmError("vision OCR answer has no lines")
        return layout(lines)
