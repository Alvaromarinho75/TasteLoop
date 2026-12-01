"""Interpret one pt-BR turn using the Phase 4 rules, without IO or session state."""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Literal, TypedDict

from tasteloop.pricing import MAX_CENTS

Filter = Literal["budget", "eta", "area", "vegetarian"]
Question = Literal["budget_or_eta", "budget", "eta", "area", "vegetarian"]
UnsupportedReason = Literal["out_of_scope", "unsupported_constraint", "unrecognized_request"]


class FilterEdits(TypedDict, total=False):
    """Missing keys preserve existing values. None explicitly restores inheritance."""

    max_total_cents: int | None
    max_eta_minutes: int | None
    area_id: str | None
    vegetarian_required: Literal[True] | None


@dataclass(frozen=True)
class TurnIntent:
    edits: FilterEdits = field(default_factory=dict)
    pending: tuple[Question, ...] = ()
    unsupported_reason: UnsupportedReason | None = None

    @property
    def clarification(self) -> Question | None:
        return self.pending[0] if self.pending else None


@dataclass(frozen=True)
class _Clause:
    question: Question
    value: int | str | Literal[True] | None = None
    unresolved: bool = False
    has_unit: bool = False


_PRIORITY: tuple[Question, ...] = ("budget_or_eta", "budget", "eta", "area", "vegetarian")
_AREAS = {
    "centro": "demo-central",
    "centro ficticio": "demo-central",
    "demo-central": "demo-central",
    "norte": "demo-north",
    "norte ficticio": "demo-north",
    "demo-north": "demo-north",
}
_INHERIT: dict[str, Filter] = {
    "usar o orcamento do perfil": "budget",
    "usar o prazo do perfil": "eta",
    "usar a area do perfil": "area",
    "nao precisa ser vegetariano": "vegetarian",
    "nao precisa ser vegetariana": "vegetarian",
    "pode ser nao vegetariano": "vegetarian",
    "pode ser nao vegetariana": "vegetarian",
}
_REQUEST = re.compile(
    r"^(quero uma refeicao|me recomende uma refeicao|recomende uma refeicao|"
    r"uma refeicao|quero)(?=\s|[,;]|$)"
)
_SEPARATOR = re.compile(r"(?:[;\r\n]+|(?<![0-9]),|,(?![0-9]))(?: *[\r\n]+)*(?: *e(?= ))?| +e +")
_MARKER = re.compile(r"^(agora|na verdade|corrigindo para) +")
_OUT_OF_SCOPE = re.compile(
    r"\b(?:compr\w*|encomend\w*|pagamento|cartao|historico|geolocaliz\w*|"
    r"endereco|cep|rua|avenida|bairro|execute|executar|sql|shell|"
    r"outr[ao]s? (?:sess(?:ao|oes)|usuarios?|pessoas?)|"
    r"(?:[2-9][0-9]*|1[0-9]+|duas|dois|tres|varias|varios) "
    r"(?:refeic\w+|pratos?|pessoas?))\b"
)
_UNSUPPORTED = re.compile(
    r"\b(?:alerg\w*|intoleran\w*|vegan\w*|variedade|novidade|"
    r"sem (?:carne +(?!e\b|por favor\b)\w+|(?!carne\b)\w+)|"
    r"frete gratis|entrega gratis|so o preco do prato|"
    r"(?:so|com) carne|carne obrigatoria|pizza|sushi|hamburguer|"
    r"italian[ao]|japones[ae]?|cozinha)\b|(?:us\$|€|£)"
)
_NUMBER = r"[+-]?[0-9][0-9.,:]*"
_AMOUNT = rf"{_NUMBER}(?:(?: *[-–] *| +(?:a|ate|ou) +){_NUMBER})?"
_MONEY = re.compile(
    rf"^(?:(?:ate|orcamento de) +)?(?:(r\$) *)?({_AMOUNT})(?: +(reais|real))?"
    r"(?: +(com entrega|com frete|incluindo entrega|incluindo frete|no total))?$"
)
_ETA = re.compile(
    rf"^(?:(?:em|ate|em ate|entrega em|entrega em ate|prazo de|prazo de ate) +)?"
    rf"({_AMOUNT}) *(minutos?|min|horas?|h|segundos?|dias?)$"
)
_BARE = re.compile(rf"^(?:ate +)?({_AMOUNT})$")
_MONEY_VALUE = re.compile(r"([0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,([0-9]{1,2}))?")
_INVALID_BUDGET = re.compile(r"(?:(?:ate|orcamento de) +)?r\$ *[0-9]+[a-z][0-9a-z]*")
_INVALID_ETA = re.compile(
    r"(?:(?:entrega|prazo) +)?(?:as|para as|em|de) +[0-9]{1,2}h(?:[0-9]{2})?"
    r"|(?:entrega +)?(?:em|em ate) +(?:poucos|alguns|varios) +minutos"
)


def _normalize(message: str) -> str:
    letters = []
    previous_is_letter = False
    for char in unicodedata.normalize("NFD", message.lower()):
        if unicodedata.category(char).startswith("M"):
            if not previous_is_letter:
                letters.append(char)
        else:
            letters.append(char)
            previous_is_letter = char.isalpha()
    return re.sub(r"[^\S\r\n]+", " ", "".join(letters)).strip()


def _quantity(question: Literal["budget", "eta"], number: str, *, unit: bool) -> _Clause:
    value = None
    if question == "budget":
        match = _MONEY_VALUE.fullmatch(number)
        if match:
            whole, fraction = match.groups()
            value = int(whole.replace(".", "")) * 100 + int((fraction or "").ljust(2, "0"))
    elif re.fullmatch(r"[0-9]+", number):
        value = int(number)
        if value == 0:
            value = None
    if value is not None and value <= MAX_CENTS:
        return _Clause(question, value, has_unit=unit)
    return _Clause(question, unresolved=True)


def _parse_clause(clause: str, asked: Question | None) -> _Clause | None:
    if clause in _INHERIT:
        return _Clause(_INHERIT[clause])
    if re.fullmatch(r"(?:(?:so|preciso que seja) +)?vegetarian[ao]", clause):
        return _Clause("vegetarian", True)
    if re.fullmatch(r"nao vegetarian[ao]|sem carne", clause):
        return _Clause("vegetarian", unresolved=True)

    area = re.sub(r"^(?:na area|area|no) +", "", clause)
    if area in _AREAS:
        return _Clause("area", _AREAS[area])
    has_area_marker = clause.startswith(("na area ", "area "))
    if (
        area == "aqui"
        or (area != clause and re.fullmatch(r"[a-z][a-z0-9-]*", area))
        or (has_area_marker and re.fullmatch(r"[a-z]+(?: [a-z]+){1,2}", area))
    ):
        return _Clause("area", unresolved=True)

    negated = clause.startswith("nao ")
    numeric = clause.removeprefix("nao ")
    money = _MONEY.fullmatch(numeric)
    if money:
        currency, number, reais, suffix = money.groups()
        has_unit = bool(currency or reais)
        named_budget = numeric.startswith("orcamento de ")
        if has_unit or named_budget or suffix:
            if not has_unit and not named_budget and asked != "budget":
                return _Clause("budget_or_eta", unresolved=True)
            if negated or (not has_unit and asked != "budget"):
                return _Clause("budget", unresolved=True)
            return _quantity("budget", number, unit=has_unit)
    if _INVALID_BUDGET.fullmatch(numeric):
        return _Clause("budget", unresolved=True)
    eta = _ETA.fullmatch(numeric)
    if eta:
        number, unit = eta.groups()
        if negated or unit not in {"min", "minuto", "minutos"}:
            return _Clause("eta", unresolved=True)
        return _quantity("eta", number, unit=True)
    bare = _BARE.fullmatch(numeric)
    if bare and (not negated or numeric.startswith("ate ")):
        if ":" in bare[1]:
            return _Clause("eta", unresolved=True)
        if asked in ("budget", "eta") and not negated:
            return _quantity(asked, bare[1], unit=False)
        return _Clause("budget_or_eta", unresolved=True)
    if _INVALID_ETA.fullmatch(numeric) or re.fullmatch(
        rf"(?:em|entrega em|prazo de)(?: ate)? +{_AMOUNT}", numeric
    ):
        return _Clause("eta", unresolved=True)
    return None


def _edits(values: dict[Question, _Clause]) -> FilterEdits:
    edits: FilterEdits = {}
    if "budget" in values:
        value = values["budget"].value
        assert value is None or type(value) is int
        edits["max_total_cents"] = value
    if "eta" in values:
        value = values["eta"].value
        assert value is None or type(value) is int
        edits["max_eta_minutes"] = value
    if "area" in values:
        value = values["area"].value
        assert value is None or isinstance(value, str)
        edits["area_id"] = value
    if "vegetarian" in values:
        value = values["vegetarian"].value
        assert value is None or value is True
        edits["vegetarian_required"] = value
    return edits


def interpret_turn(message: str, *, pending: tuple[Question, ...] = ()) -> TurnIntent:
    """Return a turn proposal. An unsupported result leaves all caller state intact."""
    if not message.strip() or len(message) > 500:
        return TurnIntent(unsupported_reason="unrecognized_request")
    normalized = _normalize(message).removesuffix("!").removesuffix("?").strip()
    normalized = re.sub(r"^por favor\b[ ,\r\n]*|[ ,\r\n]+por favor\.?$", "", normalized)
    if _OUT_OF_SCOPE.search(normalized):
        return TurnIntent(unsupported_reason="out_of_scope")
    if _UNSUPPORTED.search(normalized):
        return TurnIntent(unsupported_reason="unsupported_constraint")

    prefix = _REQUEST.match(normalized.removesuffix("."))
    if prefix:
        remaining = normalized[prefix.end() :].lstrip()
        if remaining in {"", "."} and prefix[1] != "quero":
            return TurnIntent(pending=tuple(q for q in _PRIORITY if q in pending))
        normalized = re.sub(r"^,? *", "", remaining, count=1)

    asked = next((q for q in _PRIORITY if q in pending), None)
    parsed: list[_Clause] = []
    clauses = _SEPARATOR.split(normalized)
    for index, raw in enumerate(clauses):
        clause = raw.strip()
        marker = _MARKER.match(clause)
        if marker:
            clause = clause[marker.end() :]
        meaning = _parse_clause(clause, asked)
        if index == len(clauses) - 1 and clause.endswith("."):
            meaning = _parse_clause(clause[:-1].rstrip(), asked) or meaning
        if meaning is None:
            if clause.removesuffix(".") in {"sim", "nao"} and len(clauses) == 1 and asked:
                return TurnIntent(pending=tuple(q for q in _PRIORITY if q in pending))
            return TurnIntent(unsupported_reason="unrecognized_request")
        if marker and marker[1] != "agora" and parsed:
            if meaning.question == parsed[-1].question:
                parsed.pop()
            elif meaning.question == "budget_or_eta" and parsed[-1].question in {"budget", "eta"}:
                meaning = _Clause(parsed[-1].question, unresolved=True)
        parsed.append(meaning)

    pending_questions = set(pending)
    values: dict[Question, _Clause] = {}
    for question in _PRIORITY:
        matches = [clause for clause in parsed if clause.question == question]
        if not matches:
            continue
        if any(clause.unresolved or clause.value != matches[0].value for clause in matches):
            pending_questions.add(question)
            continue
        pending_questions.discard(question)
        values[question] = matches[0]
    if not any(clause.question == "budget_or_eta" for clause in parsed) and any(
        clause.question in values and clause.has_unit for clause in parsed
    ):
        pending_questions.discard("budget_or_eta")
    return TurnIntent(_edits(values), tuple(q for q in _PRIORITY if q in pending_questions))
