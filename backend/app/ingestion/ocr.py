from __future__ import annotations

import contextvars
import hashlib
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

import pymupdf


@dataclass(frozen=True)
class OcrWord:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass(frozen=True)
class OcrPage:
    width: int
    height: int
    words: list[OcrWord]


class OcrEngine(Protocol):
    def read(self, image: bytes) -> OcrPage: ...


class RapidOcrEngine:
    def __init__(self) -> None:
        from rapidocr import RapidOCR

        self._engine = RapidOCR()

    def read(self, image: bytes) -> OcrPage:
        import cv2
        import numpy as np

        pixels = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_COLOR)
        height, width = pixels.shape[:2]
        result = self._engine(pixels)

        words: list[OcrWord] = []
        if result.boxes is not None and result.txts is not None:
            for box, text in zip(result.boxes, result.txts):
                xs = [float(point[0]) for point in box]
                ys = [float(point[1]) for point in box]
                words.append(
                    OcrWord(
                        " ".join(str(text).split()), min(xs), min(ys), max(xs), max(ys)
                    )
                )
        return OcrPage(width=width, height=height, words=words)


class OcrCache(Protocol):
    def load_ocr(self, image_hash: str) -> OcrPage | None: ...

    def save_ocr(self, image_hash: str, page: OcrPage) -> None: ...


class CachedOcrEngine:
    def __init__(
        self,
        engine_factory: Callable[[], OcrEngine],
        cache: OcrCache,
        namespace: str = "",
        workers: int = 1,
    ) -> None:
        self._engine_factory = engine_factory
        self._engine: OcrEngine | None = None
        self._cache = cache
        self._lock = threading.Lock()
        self.namespace = namespace
        self.workers = workers
        self.hits = 0
        self.misses = 0

    def _get_engine(self) -> OcrEngine:
        with self._lock:
            if self._engine is None:
                self._engine = self._engine_factory()
            return self._engine

    def read(self, image: bytes) -> OcrPage:
        key = hashlib.sha256(image).hexdigest()
        if self.namespace:
            key = f"{self.namespace}:{key}"
        cached = self._cache.load_ocr(key)
        if cached is not None:
            self.hits += 1
            return cached
        page = self._get_engine().read(image)
        self._cache.save_ocr(key, page)
        self.misses += 1
        return page


def parallel_map(fn: Callable, items: list, workers: int = 1) -> list:
    def guarded(item):
        try:
            return fn(item)
        except Exception as error:
            return error

    workers = max(1, int(workers or 1))
    if workers == 1 or len(items) < 2:
        return [guarded(item) for item in items]
    with ThreadPoolExecutor(max_workers=min(workers, len(items))) as pool:
        futures = [
            pool.submit(contextvars.copy_context().run, guarded, item) for item in items
        ]
        return [future.result() for future in futures]


def ocr_workers(ocr: OcrEngine) -> int:
    return int(getattr(ocr, "workers", 1) or 1)


def read_all(ocr: OcrEngine, images: list[bytes]) -> list[OcrPage | Exception]:
    return parallel_map(ocr.read, images, ocr_workers(ocr))


def render_pdf_pages(path: str, dpi: int = 200) -> list[bytes]:
    with pymupdf.open(path) as pdf:
        return [page.get_pixmap(dpi=dpi).tobytes("png") for page in pdf]


def group_lines(page: OcrPage) -> list[str]:
    lines: list[list[OcrWord]] = []
    for word in sorted(page.words, key=lambda w: w.cy):
        if lines:
            anchor = lines[-1][0]
            if abs(word.cy - anchor.cy) < 0.5 * max(word.height, anchor.height):
                lines[-1].append(word)
                continue
        lines.append([word])
    return [
        " ".join(w.text for w in sorted(line, key=lambda w: w.x0)) for line in lines
    ]
