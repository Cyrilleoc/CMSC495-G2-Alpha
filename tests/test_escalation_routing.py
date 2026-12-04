"""Routing tests for human requests, possible account compromise and near-miss wording.

Added after the PR #4 AI review: these phrasings previously matched an FAQ
instead of reaching a person.
"""
import pytest
from app.ai import answer


@pytest.fixture(autouse=True)
def local_provider(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('AI_PROVIDER', 'local')


@pytest.mark.parametrize('question', [
    'I need a human agent',
    'speak to an agent',
    'Can I speak to an agent?',
    'agent please',
    'How do I contact a support agent?',
    'I want a real human',
    'Can I talk to someone?',
    'Let me chat with a representative',
])
def test_human_requests_escalate_as_user_request(question):
    decision = answer(question)
    assert decision['decision'] == 'escalate'
    assert decision['reason'] == 'user_request'
    assert decision['reply'] is None


@pytest.mark.parametrize('question', [
    'Someone reset my password and I cant get in',
    "Someone reset my password and I can't log in",
    'My account was hacked',
    'There is an unauthorized charge on my invoice',
    'Someone else changed my password',
    'I am locked out after a password reset I did not request',
])
def test_possible_account_compromise_escalates(question):
    decision = answer(question)
    assert decision['decision'] == 'escalate'
    assert decision['reason'] == 'security_concern'
    assert decision['reply'] is None


@pytest.mark.parametrize('question, faq_id', [
    ('How do I reset my password?', 'FAQ-001'),
    ('how do i reset my pasword', 'FAQ-001'),
    ('Where can I find my invoice?', 'FAQ-002'),
    ('How can I track my delivery?', 'FAQ-003'),
    ('What is the refund policy?', 'FAQ-004'),
])
def test_supported_questions_still_answer(question, faq_id):
    decision = answer(question)
    assert decision['decision'] == 'answer'
    assert decision['source_ids'] == [faq_id]


def test_non_english_question_escalates_instead_of_guessing():
    # English-only FAQ: escalation is the safe behavior, documented as a fairness gap.
    decision = answer('¿Cómo restablezco mi contraseña?')
    assert decision['decision'] == 'escalate'
    assert decision['reason'] == 'low_confidence'
