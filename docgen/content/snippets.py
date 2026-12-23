"""Snippet library used by the rule-based provider.

A snippet set is a small corpus of sentence fragments for one topic.
The rule provider composes them into paragraphs by filling into
section skeletons. Nothing here is "intelligent" — it's a lookup
table with light templating. Honest about what it is.

Adding a topic: pick a stable keyword, add an entry to `SNIPPETS`.
No code change elsewhere; the provider finds it by substring match
against the user's topic.

If no snippet set matches, the provider falls back to the generic
one, which uses `{topic}` substitution in otherwise topic-agnostic
sentences.
"""

from __future__ import annotations

from typing import Dict, List

# Each snippet set carries sentences for a standard set of section
# roles. The rule provider picks which roles a given document type
# includes via SECTION_SKELETONS below.
SnippetSet = Dict[str, List[str]]


_GENERIC: SnippetSet = {
    "introduction": [
        "{topic} has become a defining theme in recent years, shaping how organisations plan and execute.",
        "The field of {topic} sits at the intersection of technology, strategy and operations.",
        "Understanding {topic} begins with a clear sense of its moving parts and where they interact.",
    ],
    "background": [
        "Early work on {topic} focused on fundamentals: what the problem is, and where the constraints lie.",
        "Interest in {topic} grew as its applications began to show real impact outside their original domain.",
        "A short history is useful because the vocabulary of {topic} carries its origins into every modern conversation.",
    ],
    "concepts": [
        "At its core, {topic} rests on a small number of ideas that recombine across use cases.",
        "The vocabulary around {topic} can mislead the casual reader; the concepts behind it are simpler than the jargon.",
        "Treating {topic} as one concept hides the useful distinctions between its layers.",
    ],
    "applications": [
        "Teams adopting {topic} usually start with a narrow use case, measure the impact, and expand if the numbers hold.",
        "Mature uses of {topic} span internal tooling, customer-facing products, and operational analytics.",
        "The best way to see what {topic} enables is to look at what adoption changes about day-to-day work.",
    ],
    "challenges": [
        "Nothing about {topic} is free; the trade-offs show up in cost, complexity, and the time teams spend maintaining it.",
        "Common failure modes around {topic} are organisational more than technical.",
        "Scaling {topic} past a proof of concept exposes gaps that a pilot never surfaces.",
    ],
    "outlook": [
        "The next few years of {topic} look like consolidation more than reinvention.",
        "Expect {topic} to become less visible as it becomes a default rather than a feature to announce.",
        "Progress in {topic} will be judged by what it makes routine, not by what it makes possible.",
    ],
    "conclusion": [
        "{topic}, taken seriously, is less a destination and more a continuous investment.",
        "Done well, {topic} shifts how a team thinks before it shifts what the team ships.",
        "The teams that get the most out of {topic} are the ones that stay sceptical of the hype around it.",
    ],
}


_AI: SnippetSet = {
    "introduction": [
        "Artificial intelligence has moved from laboratory curiosity to a line item in nearly every roadmap.",
        "AI combines statistical learning, large data sets, and increasingly cheap compute to approximate tasks that once required a person.",
    ],
    "background": [
        "Modern AI stands on decades of work in statistics, optimisation, and neural network research dating back to the 1950s.",
        "The current wave began with the transformer architecture in 2017 and the commercial deployment of large language models from 2022 onwards.",
    ],
    "concepts": [
        "An AI model is a function trained on data; its usefulness is bounded by what that data represents and how the training rewards were set.",
        "Three concepts carry most of the weight in modern AI: representation, training, and evaluation.",
    ],
    "applications": [
        "AI is now standard in search, recommendations, fraud detection, and translation; the newer applications are in code generation, content drafting, and operations automation.",
        "The most reliable deployments pair a model with a narrow scope and a human-in-the-loop fallback.",
    ],
    "challenges": [
        "AI systems are only as reliable as their training data, and mistakes often surface as confident, plausible-sounding errors.",
        "Cost, latency, and governance determine whether an AI feature survives contact with production.",
    ],
    "outlook": [
        "The frontier is less about bigger models and more about tool-use, agents, and integration with existing systems.",
        "Regulation and provenance are catching up with capability and will shape where AI can be used in the next few years.",
    ],
    "conclusion": [
        "Deploying AI well requires the same discipline as any other engineering investment: scope, measure, and iterate.",
    ],
}


_QUANTUM: SnippetSet = {
    "introduction": [
        "Quantum computing uses the mechanics of subatomic systems to perform operations that are intractable for classical hardware.",
        "The field is still young: usable quantum processors exist, but their outputs require careful interpretation.",
    ],
    "concepts": [
        "The basic unit of quantum computing is the qubit, which can hold a superposition of 0 and 1 until measurement.",
        "Entanglement, interference, and superposition are the three primitives every quantum algorithm composes.",
    ],
    "applications": [
        "The clearest near-term applications are in chemistry simulation, materials design, and certain optimisation problems.",
        "Factoring large integers remains the headline case but is years away from practical deployment.",
    ],
    "challenges": [
        "Qubits decohere easily; error correction consumes orders of magnitude more physical qubits than logical ones.",
        "Writing quantum software is hard because classical intuition about control flow does not transfer.",
    ],
    "outlook": [
        "Hybrid classical-quantum workflows are the realistic path to value in the next five to ten years.",
        "Hardware roadmaps aim at thousands of logical qubits, but the gap to that target is the gap to usefulness.",
    ],
}


_RENEWABLE: SnippetSet = {
    "introduction": [
        "Renewable energy refers to sources that regenerate at human timescales: sunlight, wind, water, geothermal heat, and biomass.",
    ],
    "concepts": [
        "The core engineering trade-off in renewables is between the intermittency of the source and the dispatchability of demand.",
    ],
    "applications": [
        "Utility-scale solar and wind dominate new generation capacity worldwide; distributed solar and storage are growing fastest at the household level.",
    ],
    "challenges": [
        "Grid integration, land use, and permitting timelines are the bottlenecks, more so than panel or turbine cost.",
    ],
    "outlook": [
        "Storage and transmission will determine how far renewables can displace legacy generation this decade.",
    ],
}


SNIPPETS: Dict[str, SnippetSet] = {
    "ai": _AI,
    "artificial intelligence": _AI,
    "machine learning": _AI,
    "llm": _AI,
    "quantum": _QUANTUM,
    "quantum computing": _QUANTUM,
    "renewable": _RENEWABLE,
    "renewable energy": _RENEWABLE,
    "solar": _RENEWABLE,
    "wind power": _RENEWABLE,
}


# Section skeletons by template. Each entry names the ordered roles
# the provider should fill in. Templates that don't need generated
# prose (invoice, resume, cover-letter, meeting-minutes) are absent
# from this map and go through their original data-driven path.
SECTION_SKELETONS: Dict[str, List[str]] = {
    "report": ["introduction", "background", "concepts", "applications", "challenges", "outlook", "conclusion"],
    "slides": ["introduction", "concepts", "applications", "challenges", "outlook"],
}


def lookup(topic: str) -> SnippetSet:
    """Find a snippet set for `topic` by substring match on registered keys.

    Falls back to the generic set when nothing matches, so every topic
    produces *some* prose — no unhandled path.
    """
    key = (topic or "").lower()
    # Prefer longer keys first — "quantum computing" beats "quantum".
    for name in sorted(SNIPPETS, key=len, reverse=True):
        if name in key:
            # Merge with generic so missing roles still have fallback prose.
            merged = {**_GENERIC}
            merged.update(SNIPPETS[name])
            return merged
    return _GENERIC
