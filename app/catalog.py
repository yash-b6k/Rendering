import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

TOKEN_RE = re.compile(r"[a-z0-9+#.]+")
CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "catalog.json"
BOOTSTRAP_PATH = Path(__file__).resolve().parents[1] / "data" / "catalog_bootstrap.json"


def tokenize(text: str) -> List[str]:
    return TOKEN_RE.findall((text or "").lower())


class CatalogIndex:
    def __init__(self, items: List[Dict[str, Any]]):
        self.items = [self._normalize_item(x) for x in items if x.get("name") and x.get("url")]
        self._build_index()

    @staticmethod
    def _normalize_item(item: Dict[str, Any]) -> Dict[str, Any]:
        test_type = (item.get("test_type") or "").strip().upper()
        return {
            "name": str(item.get("name", "")).strip(),
            "url": str(item.get("url", "")).strip(),
            "test_type": test_type[:1] if test_type else "",
            "description": str(item.get("description", "")).strip(),
            "job_levels": item.get("job_levels") or [],
            "languages": item.get("languages") or [],
            "duration_minutes": item.get("duration_minutes"),
            "raw": item,
        }

    def _doc_text(self, item: Dict[str, Any]) -> str:
        return " ".join([
            item["name"], item["name"], item["name"],
            item["description"], item["description"],
            " ".join(item.get("job_levels") or []),
            " ".join(item.get("languages") or []),
            item.get("test_type") or "",
        ])

    def _build_index(self) -> None:
        docs = [tokenize(self._doc_text(item)) for item in self.items]
        df: Dict[str, int] = {}
        for toks in docs:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        n = max(1, len(docs))
        self.idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}
        self.doc_vecs: List[Dict[str, float]] = []
        self.doc_norms: List[float] = []
        for toks in docs:
            tf: Dict[str, int] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            vec = {t: (1 + math.log(c)) * self.idf.get(t, 1.0) for t, c in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.doc_vecs.append(vec)
            self.doc_norms.append(norm)

    def _query_vec(self, text: str) -> Tuple[Dict[str, float], float]:
        toks = expand_query_tokens(tokenize(text))
        tf: Dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        vec = {t: (1 + math.log(c)) * self.idf.get(t, 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return vec, norm

    def search(self, query: str, limit: int = 10, required_types: List[str] | None = None) -> List[Dict[str, Any]]:
        qvec, qnorm = self._query_vec(query)
        scored = []
        required = {x.upper()[:1] for x in (required_types or []) if x}
        query_l = query.lower()
        for idx, item in enumerate(self.items):
            if required and item.get("test_type") not in required:
                continue
            dvec = self.doc_vecs[idx]
            dot = sum(qvec.get(t, 0.0) * dvec.get(t, 0.0) for t in qvec)
            score = dot / (qnorm * self.doc_norms[idx])
            name_l = item["name"].lower()
            desc_l = item["description"].lower()
            if any(term in name_l for term in ["java", "python", "javascript", "sql", "excel"] if term in query_l):
                score += 0.28
            if "stakeholder" in query_l and item.get("test_type") in {"P", "S", "B", "C"}:
                score += 0.10
            if any(w in query_l for w in ["personality", "behavior", "behaviour", "culture"]):
                score += 0.25 if item.get("test_type") == "P" else -0.05
            if any(w in query_l for w in ["coding", "developer", "programmer", "technical", "skills"]):
                score += 0.12 if item.get("test_type") == "K" else 0
            if any(w in desc_l for w in tokenize(query_l)):
                score += 0.03
            scored.append((score, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [x for s, x in scored[:limit] if s > 0.01]

    def find_by_name(self, fragment: str, limit: int = 5) -> List[Dict[str, Any]]:
        frag_tokens = set(tokenize(fragment))
        if not frag_tokens:
            return []
        scored = []
        for item in self.items:
            name_tokens = set(tokenize(item["name"]))
            desc_tokens = set(tokenize(item["description"]))
            overlap = len(frag_tokens & name_tokens) * 3 + len(frag_tokens & desc_tokens)
            if fragment.lower() in item["name"].lower():
                overlap += 10
            if overlap:
                scored.append((overlap, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [x for _, x in scored[:limit]]


def expand_query_tokens(tokens: List[str]) -> List[str]:
    synonyms = {
        "developer": ["programming", "coding", "software", "technical"],
        "engineer": ["programming", "coding", "technical"],
        "java": ["programming", "developer", "coding"],
        "python": ["programming", "developer", "coding"],
        "javascript": ["programming", "developer", "coding"],
        "stakeholder": ["communication", "collaboration", "interpersonal", "situational"],
        "manager": ["leadership", "management", "personality", "judgement"],
        "graduate": ["entry", "junior"],
        "personality": ["behavior", "behaviour", "opq", "motivation"],
        "aptitude": ["ability", "cognitive", "reasoning"],
    }
    out = list(tokens)
    for t in tokens:
        out.extend(synonyms.get(t, []))
    return out


def load_catalog() -> CatalogIndex:
    path = CATALOG_PATH if CATALOG_PATH.exists() else BOOTSTRAP_PATH
    if not path.exists():
        return CatalogIndex([])
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = data.get("items", [])
    return CatalogIndex(data)
