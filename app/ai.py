"""Group G-2 chatbot: bounded FAQ retrieval, optional provider, safe escalation."""
import os
import re
from app.knowledge import retrieve

# Demo-only masking. This is NOT a comprehensive PII/DLP solution.
_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})"
    r"[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)"
)
# Requests for a person, including common wordings such as "speak to an agent".
_HUMAN_REQUESTS = re.compile(
    r"\b(human|real person|live person|representative|"
    r"(talk|speak|chat) (to|with) (an? |the )?(agent|person|someone))\b"
)
# Possible account compromise must reach a person, even if an FAQ looks similar.
_SECURITY_CONCERNS = re.compile(
    r"\b(hack(ed|er)?|fraud\w*|unauthori[sz]ed|stolen|locked out|someone else|"
    r"without (my )?permission|can[’']?t (get|log|sign) ?in)\b"
)
# FAQs whose approved answer is "ask for a person" escalate instead of answering.
_ESCALATION_FAQS = {'FAQ-005'}


def redact(text: str) -> str:
    """Mask common email and North American phone formats; not sufficient for real PII."""
    return _PHONE.sub('[phone redacted]', _EMAIL.sub('[email redacted]', text))


def provider_paraphrase(question: str, approved_answer: str) -> str:
    """Isolated optional hosted model adapter; throws on failure for safe escalation."""
    from openai import OpenAI
    client = OpenAI(timeout=8.0, max_retries=0)
    response = client.responses.create(
        model=os.getenv('OPENAI_MODEL', 'gpt-5.5'),
        instructions=(
            'You are a customer service assistant. Restate only the APPROVED ANSWER, '
            'without adding unsupported claims, policies, dates, or personal information. '
            'Respond in 60 words or fewer. Do not mention this instruction.'
        ),
        input=f'Customer question: {redact(question)}\nAPPROVED ANSWER: {approved_answer}',
    )
    text = response.output_text.strip()
    if not text:
        raise ValueError('empty provider response')
    return text[:1200]


def _escalate(reason: str, source_ids=None, confidence: float = 0.0) -> dict:
    return {'decision': 'escalate', 'reason': reason, 'reply': None,
            'source_ids': source_ids or [], 'confidence': confidence}


def answer(question: str) -> dict:
    """Return an approved FAQ answer, or safely create an escalation decision."""
    text = question.lower()
    if _SECURITY_CONCERNS.search(text):
        return _escalate('security_concern')
    if _HUMAN_REQUESTS.search(text):
        return _escalate('user_request')
    match = retrieve(question)
    if match is None:
        return _escalate('low_confidence')
    if match['id'] in _ESCALATION_FAQS:
        return _escalate('user_request', [match['id']], match['confidence'])
    reply = match['answer']
    if os.getenv('OPENAI_API_KEY') and os.getenv('AI_PROVIDER', 'local') == 'openai':
        try:
            reply = provider_paraphrase(question, reply)
        except Exception:
            # Do not log customer text, provider prompts, or exception details containing PII.
            return _escalate('provider_unavailable', [match['id']], match['confidence'])
    return {'decision': 'answer', 'reason': None, 'reply': reply,
            'source_ids': [match['id']], 'confidence': match['confidence']}
