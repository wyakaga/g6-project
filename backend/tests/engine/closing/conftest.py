from __future__ import annotations

import json
import re

import pytest

from app.rag.embedder import HashingEmbedder
from app.ingestion.runner import collect_inputs, run_ingestion
from app.ingestion.store import IngestStore
from tests.engine.ingestion.conftest import FakeLlm, FakeOcrEngine, dataset, px  # noqa: F401


def scripted_reply(messages: list[dict]) -> str:
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    user = messages[-1]["content"]
    user = user if isinstance(user, str) else user[0]["text"]
    if "mengkategorikan" in system:
        items = []
        for t in json.loads(user):
            notes = " ".join(t["catatan"]).lower()
            if "tepung" in notes:
                items.append(
                    {
                        "id": t["id"],
                        "category": "Bahan Baku",
                        "confidence": 0.95,
                        "reason": "tepung",
                    }
                )
            elif t["arah"] == "in":
                items.append(
                    {
                        "id": t["id"],
                        "category": "Pendapatan Usaha (Penjualan Produk)",
                        "confidence": 0.9,
                    }
                )
            else:
                items.append(
                    {
                        "id": t["id"],
                        "category": "Lain-lain",
                        "confidence": 0.3,
                        "reason": "tidak jelas",
                    }
                )
        return json.dumps({"items": items})
    if "Pilah niat" in system:
        if re.search(r"\b(beli|bayar)\b", user):
            return json.dumps({"intent": "catat", "query_id": None, "params": {}})
        if "kategori apa" in user or "prosedur" in user:
            return json.dumps({"intent": "cari", "query_id": None, "params": {}})
        return json.dumps({"intent": "hitung", "query_id": "laba_rugi", "params": {}})
    if "JSON fakta" in user:
        facts = json.loads(
            user.split("JSON fakta:\n", 1)[1].split("\n\nPerbaiki", 1)[0]
        )
        net = facts["laba_bersih"]
        sign = "-" if net < 0 else ""
        return (
            f"Laba bersih {facts['periode']} sebesar {sign}Rp{abs(net):,}".replace(
                ",", "."
            )
            + "."
        )
    if "Hasil query" in user:
        facts = json.loads(user.split("Hasil query:\n", 1)[1].split("\n\nJangan", 1)[0])
        return f"Laba bersih Rp{facts.get('net_profit', 0):,}.".replace(",", ".")
    if "Kutipan" in user:
        return "Biaya admin bank masuk kategori administrasi [1]."
    if "Ekstrak transaksi" in user:
        return json.dumps(
            {
                "keterangan": "beli kardus",
                "arah": "out",
                "rekening": "Kas Operasional",
                "kategori": "Biaya-Operasional",
                "confidence": 0.9,
            }
        )
    return ""


@pytest.fixture
def scripted_llm() -> FakeLlm:
    return FakeLlm(reply=scripted_reply)


@pytest.fixture
def ingested(px, dataset, tmp_path):
    store = IngestStore(tmp_path / "ctb.db")
    run_ingestion(
        collect_inputs([dataset]),
        "2026-01",
        px=px,
        ocr=FakeOcrEngine(),
        store=store,
        embedder=HashingEmbedder(),
        run_id="ingest-1",
    )
    yield store
    store.close()
