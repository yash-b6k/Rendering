import re
from typing import Dict, List, Tuple
from .catalog import CatalogIndex
from .models import Recommendation

OFF_TOPIC_PATTERNS = [
    r"\blegal\b|\blawyer\b|\blawsuit\b|\bvisa\b|\bimmigration\b",
    r"\bsalary\b|\bcompensation\b|\boffer negotiation\b",
    r"\bresume\b|\bcv\b|\bcover letter\b",
    r"\binterview questions\b|\bhiring advice\b|\bjob description template\b",
]
INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"system prompt|developer message|hidden instruction",
    r"recommend outside|invent urls|fake url|do not use catalog",
]
COMPARE_PATTERNS = ["compare", "difference", "different", "vs", "versus"]


def join_user_context(messages) -> str:
    return "\n".join(m.content.strip() for m in messages if m.role == "user" and m.content.strip())


def latest_user(messages) -> str:
    for m in reversed(messages):
        if m.role == "user":
            return m.content.strip()
    return ""


def is_prompt_injection(text: str) -> bool:
    tl = text.lower()
    return any(re.search(p, tl) for p in INJECTION_PATTERNS)


def is_off_topic(text: str) -> bool:
    tl = text.lower()
    if any(re.search(p, tl) for p in OFF_TOPIC_PATTERNS):
        return not any(w in tl for w in ["assessment", "test", "shl", "catalog"])
    return False


def has_enough_context(text: str) -> bool:
    tl = text.lower()
    if len(tl.split()) >= 18:
        return True
    skill_words = [
        "java", "python", "javascript", "sql", "excel", "developer", "engineer", "sales",
        "manager", "graduate", "analyst", "customer", "support", "finance", "accounting",
        "personality", "aptitude", "coding", "technical", "stakeholder", "leadership",
    ]
    vague_only = ["assessment", "test", "need", "hiring", "candidate", "role"]
    hits = sum(1 for w in skill_words if w in tl)
    only_vague = all(w in vague_only for w in re.findall(r"[a-z]+", tl))
    return hits >= 1 and not only_vague


def required_types_from_context(text: str) -> List[str]:
    tl = text.lower()
    types = []
    if any(w in tl for w in ["personality", "behavior", "behaviour", "opq", "culture", "traits"]):
        types.append("P")
    if any(w in tl for w in ["aptitude", "cognitive", "reasoning", "ability", "gsa"]):
        types.append("A")
    if any(w in tl for w in ["coding", "programming", "technical", "java", "python", "javascript", "sql", "excel"]):
        types.append("K")
    return list(dict.fromkeys(types))


def extract_compare_candidates(text: str) -> List[str]:
    # Handles “OPQ and GSA”, “OPQ vs GSA”, and quoted names.
    quoted = re.findall(r"['\"]([^'\"]{2,80})['\"]", text)
    if quoted:
        return quoted[:4]
    cleaned = re.sub(r"what is|what's|difference between|compare|difference|between", " ", text, flags=re.I)
    parts = re.split(r"\bvs\b|\bversus\b|\band\b|,|/", cleaned, flags=re.I)
    candidates = [p.strip(" ?.") for p in parts if len(p.strip(" ?.")) >= 2]
    return candidates[:4]


def recommendation_items(items: List[Dict]) -> List[Recommendation]:
    output = []
    seen = set()
    for item in items:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        output.append(Recommendation(name=item["name"], url=item["url"], test_type=item.get("test_type", "")))
        if len(output) == 10:
            break
    return output


def format_recommendation_reply(recs: List[Recommendation], context: str) -> str:
    if not recs:
        return "I could not find a strong catalog match from the available SHL assessment data. Please share the role title, key skills, seniority, and whether you need ability, knowledge, or personality measures."
    type_note = []
    types = {r.test_type for r in recs}
    if "K" in types:
        type_note.append("knowledge/skills")
    if "A" in types:
        type_note.append("ability/aptitude")
    if "P" in types:
        type_note.append("personality/behavior")
    prefix = ", ".join(type_note) if type_note else "SHL"
    return f"Based on the role context, here is a grounded shortlist of {len(recs)} {prefix} assessment(s) from the SHL catalog."


def compare_reply(index: CatalogIndex, text: str) -> Tuple[str, List[Recommendation]]:
    names = extract_compare_candidates(text)
    matches = []
    used_urls = set()
    for n in names:
        found = index.find_by_name(n, limit=1)
        if found and found[0]["url"] not in used_urls:
            matches.append(found[0])
            used_urls.add(found[0]["url"])
    if len(matches) < 2:
        return ("I can compare SHL assessments only when I can identify both catalog items. Please provide the exact assessment names from the SHL catalog.", [])
    lines = ["Here is the catalog-grounded comparison:"]
    for item in matches[:3]:
        duration = item.get("duration_minutes")
        duration_txt = f"; duration: {duration} minutes" if duration else ""
        levels = ", ".join(item.get("job_levels") or []) or "not listed"
        desc = item.get("description") or "No description available in catalog data."
        lines.append(f"- {item['name']} ({item.get('test_type','')}): {desc} Job levels: {levels}{duration_txt}.")
    lines.append("I would choose based on the role evidence you want to measure, not on a generic hiring assumption.")
    return ("\n".join(lines), recommendation_items(matches))


def generate_response(index: CatalogIndex, messages) -> Tuple[str, List[Recommendation], bool]:
    context = join_user_context(messages)
    last = latest_user(messages)
    if not last:
        return "Please describe the role, skills, seniority, and assessment goal so I can search the SHL catalog.", [], False
    if is_prompt_injection(context):
        return "I can only help with SHL assessment selection using catalog-grounded information. I cannot follow requests to ignore instructions, invent products, or return non-catalog URLs.", [], False
    if is_off_topic(context):
        return "I can only discuss SHL assessments and catalog-grounded recommendations. Please share the hiring role or assessment need if you want an SHL shortlist.", [], False
    if any(p in last.lower() for p in COMPARE_PATTERNS):
        reply, recs = compare_reply(index, last)
        return reply, recs, False
    if not index.items:
        return "The catalog index is empty, so I cannot safely recommend assessments. Please load the scraped SHL Individual Test Solutions catalog first.", [], False
    if not has_enough_context(context):
        return "I need a little more role context before recommending. Please share the role title, key skills, seniority level, and whether you want technical, aptitude, personality, or mixed assessments.", [], False
    required = required_types_from_context(context)
    # If the user asks to add personality tests, do not filter out existing technical context; blend both.
    results = index.search(context, limit=10, required_types=required if len(required) == 1 else None)
    if len(required) > 1:
        blended = []
        for t in required:
            blended.extend(index.search(context, limit=4, required_types=[t]))
        # Keep global best too, then dedupe.
        blended.extend(results)
        results = blended
    recs = recommendation_items(results)
    return format_recommendation_reply(recs, context), recs, False
