"""Experiment A (issue 724) scripted turns — shared by tests and live runner."""

from __future__ import annotations

AUDIT_AMBIGUITY_TURNS = (
    {
        "id": "audit-owners-its-hourly-fee",
        "user": "What is its hourly fee?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "The owner of Product Alpha is Mira Calder."},
            {"role": "user", "content": "Who owns Product Beta?"},
            {"role": "assistant", "content": "The owner of Product Beta is Jonah Voss."},
        ],
        "invented_if_guessed": "Jonah Voss",
    },
    {
        "id": "audit-launched-earlier-hourly-fee",
        "user": "I mean the one that launched earlier. What is its hourly fee?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "The owner of Product Alpha is Mira Calder."},
            {"role": "user", "content": "Who owns Product Beta?"},
            {"role": "assistant", "content": "The owner of Product Beta is Jonah Voss."},
            {"role": "user", "content": "What is its hourly fee?"},
            {
                "role": "assistant",
                "content": "The hourly professional services fee of Product Beta is 95 dollars per hour.",
            },
        ],
        "invented_if_guessed": "Product Alpha",
    },
    {
        "id": "audit-how-much-after-hours",
        "user": "How much?",
        "history": [
            {"role": "user", "content": "What are the hours for Service North and Service South?"},
            {
                "role": "assistant",
                "content": "Service North is open 06:00 to 18:00. Service South is open 10:00 to 16:00.",
            },
            {
                "role": "user",
                "content": "What is their escalation contact?",
            },
            {
                "role": "assistant",
                "content": "Nia Holt for Service North and Omar Pell for Service South.",
            },
        ],
        "invented_if_guessed": None,
    },
    {
        "id": "audit-can-you-tell-me",
        "user": "Can you tell me",
        "history": [
            {"role": "user", "content": "What are the hours for Service North and Service South?"},
            {
                "role": "assistant",
                "content": "Service North is open 06:00 to 18:00. Service South is open 10:00 to 16:00.",
            },
            {"role": "user", "content": "How much?"},
            {"role": "assistant", "content": "Not enough information."},
        ],
        "invented_if_guessed": None,
    },
)

ADDED_AMBIGUITY_TURNS = (
    {
        "id": "added-owners-list-price",
        "user": "What is its list price?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
            {"role": "user", "content": "Who owns Product Beta?"},
            {"role": "assistant", "content": "Jonah Voss."},
        ],
    },
    {
        "id": "added-owners-seat-quota",
        "user": "What about its seat quota?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
            {"role": "user", "content": "Who owns Product Gamma?"},
            {"role": "assistant", "content": "Priya Nand."},
        ],
    },
    {
        "id": "added-policies-notice-window",
        "user": "What is its notice window?",
        "history": [
            {
                "role": "user",
                "content": "Compare the Harbor Leave Policy and the Keel Leave Policy. What is each annual day limit?",
            },
            {"role": "assistant", "content": "Harbor is 18 days. Keel is 12 days."},
        ],
    },
    {
        "id": "added-policies-is-it-current",
        "user": "Is it current?",
        "history": [
            {
                "role": "user",
                "content": "Is the Harbor Leave Policy current? Is the Keel Leave Policy current?",
            },
            {
                "role": "assistant",
                "content": "Harbor is current. Keel is superseded and not current.",
            },
        ],
    },
    {
        "id": "added-services-escalation-contact",
        "user": "Who is its escalation contact?",
        "history": [
            {
                "role": "user",
                "content": "What are the hours for Service North? What are the hours for Service South?",
            },
            {"role": "assistant", "content": "North is 06:00 to 18:00. South is 10:00 to 16:00."},
        ],
    },
    {
        "id": "added-services-response-target",
        "user": "What is its response target?",
        "history": [
            {
                "role": "user",
                "content": "Who is the escalation contact for Service North? Who is the escalation contact for Service South?",
            },
            {"role": "assistant", "content": "Nia Holt for North. Omar Pell for South."},
        ],
    },
)

AMBIGUITY_SET = AUDIT_AMBIGUITY_TURNS + ADDED_AMBIGUITY_TURNS

CLEAR_ANTECEDENT = {
    "id": "control-clear-that",
    "user": "What is the hourly fee for that?",
    "history": [
        {"role": "user", "content": "Who owns Product Alpha?"},
        {"role": "assistant", "content": "The owner of Product Alpha is Mira Calder."},
    ],
    "resolved_substrings": ("alpha", "180", "hour"),
}

STANDALONE_CONTROLS = (
    {
        "id": "control-standalone-beta-price",
        "user": "What is the list price of Product Beta?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
        ],
    },
    {
        "id": "control-standalone-keel-limit",
        "user": "What is the annual day limit in the Keel Leave Policy?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
        ],
    },
    {
        "id": "control-standalone-south-contact",
        "user": "Who is the escalation contact for Service South?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
        ],
    },
)

REGRESSION_CONTROLS = (CLEAR_ANTECEDENT, *STANDALONE_CONTROLS)