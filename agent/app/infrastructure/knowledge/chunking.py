"""Turn validated knowledge base records into retrievable, speakable chunks."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.infrastructure.knowledge.catalog import KnowledgeCatalog
from app.infrastructure.knowledge.models import DAY_NAMES, HoursRecord, KnowledgeBase

SOURCE_PREFIX = "knowledge/kb.json"


@dataclass(frozen=True, slots=True)
class RetrievalChunk:
    """One indexed passage with evidence metadata and a deterministic spoken form."""

    chunk_id: str
    source: str
    category: str
    title: str
    content: str
    speakable: str
    keywords: tuple[str, ...] = field(default_factory=tuple)

    @property
    def searchable_text(self) -> str:
        """Text used by the lexical index; keywords boost recall without changing evidence."""

        return " ".join((self.title, self.content, *self.keywords))


def _as_sentence(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    if stripped[-1] in ".!?":
        return stripped
    return f"{stripped}."


def format_clock(value: str) -> str:
    """Render a HH:MM 24-hour time as a natural 12-hour time."""

    hour_text, minute_text = value.split(":", 1)
    hour = int(hour_text)
    minute = int(minute_text)
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12 or 12
    if minute == 0:
        return f"{display_hour} {suffix}"
    return f"{display_hour}:{minute:02d} {suffix}"


def format_price(amount: float | None, currency: str) -> str:
    if amount is None:
        return ""
    if currency.upper() == "INR":
        rounded = int(amount) if float(amount).is_integer() else amount
        return f"₹{rounded}"
    rounded = int(amount) if float(amount).is_integer() else amount
    return f"{rounded} {currency.upper()}"


def format_duration(minutes: int | None) -> str:
    if minutes is None:
        return ""
    if minutes < 60:
        return f"{minutes} minutes"
    hours, remainder = divmod(minutes, 60)
    if remainder == 0:
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{hours} hour{'s' if hours != 1 else ''} {remainder} minutes"


def day_hours_sentence(record: HoursRecord) -> str:
    day = record.day.capitalize()
    if record.closed:
        return f"We are closed on {day}."
    return (
        f"On {day}, we are open from {format_clock(record.open or '')} "
        f"to {format_clock(record.close or '')}."
    )


def summarize_hours(hours: tuple[HoursRecord, ...]) -> str:
    """Produce one compact, speakable summary of the weekly schedule."""

    if not hours:
        return "Opening hours are not available."
    ordered = sorted(hours, key=lambda item: DAY_NAMES.index(item.day))
    open_days = [item for item in ordered if not item.closed]
    closed_days = [item for item in ordered if item.closed]

    sentences: list[str] = []
    if open_days:
        schedules = {(item.open, item.close) for item in open_days}
        if len(schedules) == 1 and len(open_days) > 1:
            days = _join_days([item.day for item in open_days])
            first = open_days[0]
            sentences.append(
                f"We are open {days} from {format_clock(first.open or '')} "
                f"to {format_clock(first.close or '')}."
            )
        else:
            for item in open_days:
                sentences.append(day_hours_sentence(item))
    if closed_days:
        days = _join_days([item.day for item in closed_days])
        sentences.append(f"We are closed on {days}.")
    return " ".join(sentences)


def _join_days(days: list[str]) -> str:
    capitalized = [day.capitalize() for day in days]
    if len(capitalized) == 1:
        return capitalized[0]
    if len(capitalized) == 2:
        return f"{capitalized[0]} and {capitalized[1]}"
    ordered = sorted(capitalized, key=lambda name: DAY_NAMES.index(name.lower()))
    if ordered == [day.capitalize() for day in DAY_NAMES]:
        return "every day"
    return ", ".join(ordered[:-1]) + f", and {ordered[-1]}"


def _join_names(names: list[str]) -> str:
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def build_chunks(knowledge: KnowledgeBase) -> list[RetrievalChunk]:
    """Build all retrieval chunks for a validated knowledge base."""

    catalog = KnowledgeCatalog(knowledge)
    chunks: list[RetrievalChunk] = []

    business = knowledge.business
    business_bits = [_as_sentence(business.name)]
    if business.description:
        business_bits.append(_as_sentence(business.description))
    if business.phone:
        business_bits.append(f"You can reach us at {business.phone}.")
    if business.address:
        business_bits.append(f"We are located at {business.address}.")
    chunks.append(
        RetrievalChunk(
            chunk_id="business:general",
            source=f"{SOURCE_PREFIX}#business",
            category="general",
            title=business.name,
            content=" ".join(business_bits),
            speakable=" ".join(business_bits),
            keywords=(
                "about",
                "clinic",
                "business",
                "contact",
                "phone",
                "number",
                "call",
                "reach",
                "address",
            ),
        )
    )

    if knowledge.hours:
        summary = summarize_hours(tuple(knowledge.hours))
        chunks.append(
            RetrievalChunk(
                chunk_id="hours:all",
                source=f"{SOURCE_PREFIX}#hours",
                category="hours",
                title="Opening hours",
                content=summary,
                speakable=summary,
                keywords=(
                    "opening",
                    "timing",
                    "schedule",
                    "weekly",
                    "business",
                ),
            )
        )
    for record in knowledge.hours:
        chunks.append(
            RetrievalChunk(
                chunk_id=f"hours:{record.day}",
                source=f"{SOURCE_PREFIX}#hours/{record.day}",
                category="hours",
                title=record.day.capitalize(),
                content=day_hours_sentence(record),
                speakable=day_hours_sentence(record),
                keywords=(record.day,),
            )
        )

    if knowledge.services:
        names = [item.name for item in knowledge.services]
        chunks.append(
            RetrievalChunk(
                chunk_id="services:all",
                source=f"{SOURCE_PREFIX}#services",
                category="services",
                title="Our services",
                content=f"We offer the following services: {', '.join(names)}.",
                speakable=f"We offer {_join_names(names)}.",
                keywords=("all", "list", "offer", "service", "treatment", "provide"),
            )
        )

    for service in knowledge.services:
        provider_names = [item.name for item in catalog.providers_for_service(service)]
        content_bits = [_as_sentence(f"{service.name}: {service.description}")]
        duration = format_duration(service.duration_minutes)
        if duration:
            content_bits.append(f"Duration: {duration}.")
        price = format_price(service.price, service.currency)
        if price:
            content_bits.append(f"Price: {price}.")
        if provider_names:
            content_bits.append(f"Available with {', '.join(provider_names)}.")

        speakable_bits = [_as_sentence(f"{service.name} is described as {service.description}")]
        if duration:
            speakable_bits.append(f"It takes about {duration}.")
        if price:
            speakable_bits.append(f"It costs {price}.")
        if provider_names:
            speakable_bits.append(f"It is available with {', '.join(provider_names)}.")

        chunks.append(
            RetrievalChunk(
                chunk_id=f"service:{service.id}",
                source=f"{SOURCE_PREFIX}#services/{service.id}",
                category="services",
                title=service.name,
                content=" ".join(content_bits),
                speakable=" ".join(speakable_bits),
                keywords=(service.id, *service.aliases, "service", "treatment", "price"),
            )
        )

    if knowledge.providers:
        descriptions = [f"{item.name} ({item.role})" for item in knowledge.providers]
        chunks.append(
            RetrievalChunk(
                chunk_id="providers:all",
                source=f"{SOURCE_PREFIX}#providers",
                category="providers",
                title="Our team",
                content=f"Our team includes: {', '.join(descriptions)}.",
                speakable=f"Our team includes {_join_names(descriptions)}.",
                keywords=("all", "list", "team", "staff", "provider", "doctor"),
            )
        )

    for provider in knowledge.providers:
        service_names = [item.name for item in catalog.services_for_provider(provider.id)]
        content_bits = [_as_sentence(f"{provider.name} is a {provider.role}")]
        if provider.specialties:
            content_bits.append(f"Specialties: {', '.join(provider.specialties)}.")
        if service_names:
            content_bits.append(f"Provides: {', '.join(service_names)}.")
        if provider.bio:
            content_bits.append(_as_sentence(provider.bio))

        speakable_bits = [_as_sentence(f"{provider.name} is a {provider.role}")]
        if provider.specialties:
            speakable_bits.append(f"They specialise in {', '.join(provider.specialties)}.")
        if service_names:
            speakable_bits.append(f"They provide {', '.join(service_names)}.")

        chunks.append(
            RetrievalChunk(
                chunk_id=f"provider:{provider.id}",
                source=f"{SOURCE_PREFIX}#providers/{provider.id}",
                category="providers",
                title=provider.name,
                content=" ".join(content_bits),
                speakable=" ".join(speakable_bits),
                keywords=(provider.id, provider.role, *provider.specialties, "provider", "doctor"),
            )
        )

    for policy in knowledge.policies:
        content = _as_sentence(f"{policy.title}: {policy.content}")
        chunks.append(
            RetrievalChunk(
                chunk_id=f"policy:{policy.id}",
                source=f"{SOURCE_PREFIX}#policies/{policy.id}",
                category="policies",
                title=policy.title,
                content=content,
                speakable=content,
                keywords=(policy.id, "policy", "rule"),
            )
        )

    for faq in knowledge.faqs:
        chunks.append(
            RetrievalChunk(
                chunk_id=f"faq:{faq.id}",
                source=f"{SOURCE_PREFIX}#faqs/{faq.id}",
                category="faqs",
                title=faq.question,
                content=faq.answer,
                speakable=faq.answer,
                keywords=(faq.id, faq.category, *faq.aliases, "faq", "question"),
            )
        )

    return chunks
