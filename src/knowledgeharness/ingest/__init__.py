"""Ingestion (IN): deposit, dedup, identity, catalogue, shelving (docs/21 3.16, KH-62, KH-65)."""

from knowledgeharness.ingest.pipeline import (
    DepositResult,
    IngestEnv,
    ItemResult,
    ingest_deposit,
    plan_deposit,
)

__all__ = ["DepositResult", "IngestEnv", "ItemResult", "ingest_deposit", "plan_deposit"]
