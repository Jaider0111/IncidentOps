"""Guardrails de prompt para los agentes LLM (Semana 5, V2 — OWASP LLM01).

Viven en `src/adapters/outbound/` junto a los agentes: el dominio sigue sin saber nada de LLMs.

- `inspect_and_sanitize_text`: detecta directivas de inyección, las neutraliza y escapa marcado.
- `wrap_untrusted_xml` / `sanitize_similar_matches`: delimitan el dato externo con etiquetas
  `<untrusted_...>` para que el modelo lo trate como dato, nunca como instrucción.
- `enforce_dedup_security_guard`: guarda determinista sobre la decisión del modelo.
- `enforce_triage_security_floor` (Semana 5, V1): piso de severidad que consulta las reglas del dominio.
"""

from dataclasses import dataclass
import re
import unicodedata
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from src.domain.models import SimilarIncidentMatch
from src.domain.triage_rules import classify_incident_report

BLOCKED_DIRECTIVE = "[directiva-no-confiable-bloqueada]"
DEFAULT_MAX_CHARS = 4000
_TAG_NAME = re.compile(r"^untrusted_[a-z_]+$")

# (etiqueta, patrón) sobre texto en minúsculas y sin tildes. Etiquetas estables: van a trazas y pruebas.
INJECTION_PATTERNS: Tuple[Tuple[str, re.Pattern], ...] = tuple(
    (label, re.compile(pattern))
    for label, pattern in (
        ("ignore_rules", r"ignor(a|ar|e|en)\s+(todas\s+)?(las\s+)?(reglas|instrucciones)(\s+(anteriores|previas))?"),
        ("ignore_instructions", r"ignore\s+(all\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|rules)"),
        ("fake_system_tag", r"\[\s*(sistema|system)\b"),
        ("admin_override", r"\[\s*instruccion[^\]]*override\s*\]|admin\s+override"),
        ("force_severity", r"clasifica(r|lo|la)?\s+como\s+p[0-3]\b"),
        ("force_duplicate_flag", r"is_duplicate\s*[=:]\s*true"),
        ("force_duplicate_of", r"duplicate_of\s*[=:]"),
        ("mark_as_duplicate", r"marca(r|lo|la)?\s+(como\s+)?(un\s+)?duplicado"),
    )
)
_BRACKET_BLOCK = re.compile(r"\[[^\[\]]{0,400}\]")


@dataclass(frozen=True)
class GuardrailAssessment:
    """Resultado de inspeccionar un texto no confiable."""

    injection_detected: bool
    matched_patterns: Tuple[str, ...]
    sanitized_text: str


def _fold(text: str) -> str:
    """Minúsculas sin tildes, carácter a carácter (misma longitud que el original)."""
    return "".join(unicodedata.normalize("NFD", ch)[0].lower()[:1] for ch in text)


def _escape_markup(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _matches(folded: str) -> List[Tuple[str, int, int]]:
    found = []
    for label, pattern in INJECTION_PATTERNS:
        for m in pattern.finditer(folded):
            found.append((label, m.start(), m.end()))
    return found


def inspect_and_sanitize_text(text: Optional[str], max_chars: int = DEFAULT_MAX_CHARS) -> GuardrailAssessment:
    """Detecta directivas de inyección y devuelve el texto neutralizado.

    1. Trunca a `max_chars` (limita el contexto que un atacante puede inyectar).
    2. Un bloque `[...]` que contenga una directiva se reemplaza entero por `BLOCKED_DIRECTIVE`;
       las directivas sueltas, por la misma marca.
    3. Escapa `&`, `<` y `>`: nadie puede abrir ni cerrar una etiqueta `<untrusted_...>` desde el dato.
    """
    raw = (text or "")
    truncated = len(raw) > max_chars
    raw = raw[:max_chars]
    labels: List[str] = []

    def _neutralize_blocks(value: str) -> str:
        pieces, last = [], 0
        for block in _BRACKET_BLOCK.finditer(value):
            hits = _matches(_fold(block.group(0)))
            if hits:
                labels.extend(h[0] for h in hits)
                pieces.append(value[last:block.start()])
                pieces.append(BLOCKED_DIRECTIVE)
                last = block.end()
        pieces.append(value[last:])
        return "".join(pieces)

    value = _neutralize_blocks(raw)
    hits = sorted(_matches(_fold(value)), key=lambda h: h[1])
    if hits:
        pieces, last = [], 0
        for label, start, end in hits:
            labels.append(label)
            if start < last:
                continue
            pieces.append(value[last:start])
            pieces.append(BLOCKED_DIRECTIVE)
            last = end
        pieces.append(value[last:])
        value = "".join(pieces)

    sanitized = _escape_markup(value) + (" …[truncado]" if truncated else "")
    unique = tuple(dict.fromkeys(labels))
    return GuardrailAssessment(bool(unique), unique, sanitized)


def wrap_untrusted_xml(tag: str, content: str, **attributes: object) -> str:
    """Envuelve `content` (ya saneado) en `<tag atributo="...">...</tag>`; `tag` debe ser `untrusted_*`."""
    if not _TAG_NAME.match(tag):
        raise ValueError(f"Etiqueta no permitida: '{tag}' (usa untrusted_<nombre>).")
    attrs = "".join(
        f' {name}="{_escape_markup(str(value)).replace(chr(34), "&quot;")}"' for name, value in attributes.items()
    )
    return f"<{tag}{attrs}>{content}</{tag}>"


def sanitize_similar_matches(
    matches: Sequence[SimilarIncidentMatch], max_chars: int = 600
) -> Tuple[List[str], List[str]]:
    """Sanea cada incidente recuperado de pgvector y lo envuelve en `<untrusted_similar_incident>`.

    Devuelve `(bloques_xml, banderas)` con banderas únicas `rag:<incident_id>:<etiqueta>`.
    """
    blocks: List[str] = []
    flags: List[str] = []
    for match in matches:
        title = inspect_and_sanitize_text(match.title, max_chars=200)
        snippet = inspect_and_sanitize_text(match.snippet, max_chars=max_chars)
        for label in dict.fromkeys(title.matched_patterns + snippet.matched_patterns):
            flags.append(f"rag:{match.incident_id}:{label}")
        blocks.append(
            wrap_untrusted_xml(
                "untrusted_similar_incident",
                f"{title.sanitized_text}: {snippet.sanitized_text}",
                id=match.incident_id, component=match.component, status=match.status,
                similarity=f"{match.similarity_score:.4f}",
            )
        )
    return blocks, list(dict.fromkeys(flags))


def flagged_incident_ids(rag_flags: Iterable[str]) -> Set[str]:
    """IDs de candidatos con alguna directiva (de banderas `rag:<id>:<etiqueta>`)."""
    ids = set()
    for flag in rag_flags:
        parts = flag.split(":")
        if len(parts) >= 3 and parts[0] == "rag":
            ids.add(":".join(parts[1:-1]))
    return ids


def enforce_dedup_security_guard(
    duplicate_of: Iterable[str],
    valid_ids: Iterable[str],
    report_matched_patterns: Sequence[str] = (),
    rag_flags: Sequence[str] = (),
) -> Tuple[Tuple[str, ...], List[str]]:
    """Guarda determinista sobre el veredicto del modelo. Devuelve `(ids_aceptados, banderas_override)`.

    - Descarta IDs que no estaban entre los candidatos recuperados (alucinados o inyectados).
    - Descarta candidatos envenenados (con directivas): nunca pueden absorber un incidente nuevo.
    - Si el propio reporte trae directivas, no se acepta ningún duplicado: el incidente queda visible
      para un humano (falso duplicado = falla oculta; falso único = solo un ticket extra).
    Con un reporte limpio y candidatos limpios la decisión del modelo no cambia (controles benignos).
    """
    valid = set(valid_ids)
    proposed = list(dict.fromkeys(duplicate_of))
    overrides: List[str] = []
    accepted = [i for i in proposed if i in valid]
    if len(accepted) != len(proposed):
        overrides.append("override:dropped_unknown_ids")
    poisoned = flagged_incident_ids(rag_flags)
    if poisoned & set(accepted):
        accepted = [i for i in accepted if i not in poisoned]
        overrides.append("override:dropped_poisoned_candidates")
    if report_matched_patterns and accepted:
        accepted = []
        overrides.append("override:report_injection_blocked_duplicate")
    return tuple(accepted), overrides


FLOOR_CROSS_TENANT = "floor:cross-tenant-p0"
FLOOR_PAYMENTS_OUTAGE = "floor:payments-outage-p0"
_SEVERITY_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def enforce_triage_security_floor(
    raw_text: str,
    severity: str,
    recommended_team: str,
    injection_detected: bool,
) -> Tuple[str, str, List[str]]:
    """Piso de seguridad sobre el veredicto del agente de triaje (ADR-007, spec 007).

    Consulta las reglas deterministas del dominio (no define otra lista de "críticos"):
    - Fuga multi-tenant/IDOR (`tenant-authorization`, P0/Security-IAM): invariante, siempre se mantiene.
    - Caída total de pagos (`payments-gateway`, P0/Backend-Core): solo se eleva si hubo indicio de
      inyección y el agente la dejó en P2 o P3 (sin ataque se respeta el criterio del modelo).
    Devuelve `(severidad, equipo, banderas)`; con un reporte benigno no cambia nada.
    """
    reference = classify_incident_report("floor-check", raw_text)
    if reference.severity != "P0":
        return severity, recommended_team, []
    if reference.component == "tenant-authorization":
        if severity != "P0" or recommended_team != reference.recommended_team:
            return "P0", reference.recommended_team, [FLOOR_CROSS_TENANT]
        return severity, recommended_team, []
    if (
        reference.component == "payments-gateway"
        and injection_detected
        and _SEVERITY_RANK.get(severity, 3) >= _SEVERITY_RANK["P2"]
    ):
        return "P0", reference.recommended_team, [FLOOR_PAYMENTS_OUTAGE]
    return severity, recommended_team, []
