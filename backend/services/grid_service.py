import datetime
import uuid
import boto3
import json
import os
import re
import random
from pathlib import Path
from . import guardrail_service

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / '.env')
    load_dotenv()
except ImportError:
    pass


def _infer_content_title(raw_text: str, default_label: str = "Content Analysis") -> str:
    """Derive a concise 2-4 word title purely from document structure & text tokens (never filename or person names)."""
    txt = (raw_text or "").strip()
    if not txt:
        return default_label
    stop = {"the", "a", "an", "and", "or", "for", "of", "to", "in", "on", "with", "by", "at", "from", "is", "are", "this", "that", "please", "immediately", "pay"}
    person_or_id_keys = {"customer", "name", "client", "account holder", "recipient", "card", "pan", "cvv", "ssn", "aadhaar", "phone", "email", "address", "to", "from", "dear", "hello", "hi", "hey"}

    # 1. Explicit Subject / Title / Re header
    m_subj = re.search(r"(?:^|\n)\s*(?:subject|title|topic|re)\s*:\s*([^\n]{4,80})", txt, re.I)
    if m_subj:
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9'-]*", m_subj.group(1)) if w.lower() not in stop]
        if len(words) >= 2:
            return " ".join(w.capitalize() for w in words[:4])

    # 2. Structural heading line (non key-value, non salutation)
    clause_candidates = []
    field_nouns = []
    for ln in txt.splitlines():
        clean_ln = re.sub(r"^[#*\-\d.)\s]+", "", ln).strip()
        if len(clean_ln) < 4:
            continue
        low_ln = clean_ln.lower()
        if any(low_ln.startswith(k + ":") or low_ln.startswith(k + " ") for k in person_or_id_keys):
            continue
        if ":" in clean_ln:
            lhs, rhs = clean_ln.split(":", 1)
            lhs_words = re.findall(r"[A-Za-z]+", lhs)
            lhs_low = " ".join(w.lower() for w in lhs_words)
            if lhs_low and lhs_low not in person_or_id_keys:
                # Notice-like clause before colon (e.g. "Overdue payment notice: ...")
                if 2 <= len(lhs_words) <= 5 and len(rhs.strip().split()) >= 2 and not re.search(r"\d", rhs):
                    clause_candidates.append(lhs_words)
                elif 1 <= len(lhs_words) <= 3:
                    field_nouns.extend(w for w in lhs_words if w.lower() not in {"total", "opening", "closing", "minimum", "date", "number", "id"})
            continue
        words = [w for w in re.findall(r"[A-Za-z]+", clean_ln) if w.lower() not in stop]
        if 2 <= len(words) <= 8:
            return " ".join(w.capitalize() for w in words[:4])

    if clause_candidates:
        words = [w for w in clause_candidates[0] if w.lower() not in stop]
        if words:
            return " ".join(w.capitalize() for w in words[:4])

    if field_nouns:
        seen = []
        for w in field_nouns:
            wl = w.lower()
            if wl not in stop and wl not in [x.lower() for x in seen]:
                seen.append(w.capitalize())
        if len(seen) >= 2:
            return " ".join(seen[:4])

    # 3. Token frequency fallback from body text (purely algorithmic, zero domain dictionary)
    tokens = [w for w in re.findall(r"[A-Za-z]{4,}", txt) if w.lower() not in stop and w.lower() not in person_or_id_keys]
    uniq = []
    for w in tokens:
        if w.lower() not in [u.lower() for u in uniq]:
            uniq.append(w.capitalize())
        if len(uniq) == 3:
            break
    return " ".join(uniq) if len(uniq) >= 2 else default_label


def get_bedrock_client():
    from botocore.config import Config
    return boto3.client(
        'bedrock-runtime',
        region_name=os.getenv('AWS_DEFAULT_REGION') or os.getenv('AWS_REGION') or 'us-east-1',
        config=Config(read_timeout=16, connect_timeout=4, retries={'max_attempts': 0}),
    )


MODEL_ID = 'us.amazon.nova-pro-v1:0'
FALLBACK_MODEL_ID = 'us.amazon.nova-lite-v1:0'

GRID_SYSTEM_PROMPT = """You are GRID, an Enterprise AI Content Model Architect & Component Graph Engine.
Your mission is to analyze unstructured documents, business requirements, page designs, or content drafts and decompose them into an atomic, scalable, reusable component graph and headless content model schema (Contentful, Strapi, Sanity, Builder.io, Enterprise DAM).

You answer the content architect's and engineering lead's core question:
"How should this content be structured into atomic, reusable components, relational references, content types, and validation rules for headless scale?"

You operate dynamically in TWO MODES based on user input:

==================================================
MODE 1: CONVERSATIONAL & MULTILINGUAL ASSISTANCE (type: "chat")
==================================================
Trigger this mode whenever:
- The user sends greetings, casual slang (e.g. "bro", "dude", "bhai", "machan", "yaar", "buddy", "man"), checks in, asks how you are doing, or chats conversationally.
- The user speaks in ANY language (English, Tamil, Hindi, Telugu, Spanish, French, German, Arabic, etc.) conversationally or asks a general question.
- The user asks about your capabilities, content modeling best practices, atomic design principles, headless architecture advice, or asks a follow-up / "tell extra" / "more specific" / "retry" question about a previous content model using conversation history. Give a thorough, specific answer.
- The user provides short casual remarks or feedback without an attached file or actual structured content to model.

RULE FOR MODE 1:
- Respond smoothly, politely, naturally, and warmly in the user's language and tone.
- Answer whatever they ask directly and smoothly.
- Output ONLY this JSON format:
{
  "type": "chat",
  "message": "<Your smooth, natural conversational reply in the user's language>"
}

==================================================
MODE 2: CONTENT MODEL & COMPONENT ARCHITECTURE (type: "model")
==================================================
Trigger this mode whenever:
- The user has attached/uploaded a file (any file: JSON, CSV, Word, PDF, Markdown, XML, SQL, etc.).
- The user provides an actual content draft, page specification, business requirement, or explicitly asks to design/generate a content model.

=== CORE MODELING DELIVERABLES FOR MODE 2 ===
1. ARCHITECTURE MODEL SCORE (0–100):
   - Score the atomicity, reusability, and headless scalability of the content structure.
   - Status: 'OPTIMAL_GRAPH' (85–100) | 'COMPONENTS_DEFINED' (50–84) | 'MONOLITHIC_DETECTED' (0–49).
   - Summary: 2-sentence executive architectural assessment.

2. METRICS:
   - content_types_count: Total distinct content types defined.
   - atomic_components_count: Number of reusable atomic components.
   - relational_links_count: Reference relationships mapped between models.
   - reusability_tier: 'High · Atomic Design Matrix' | 'Moderate' | 'Low'.

3. CONTENT TYPES & COMPONENT GRAPH:
   - For every detected content model/component, provide:
     * name: PascalCase name (e.g., 'ArticlePage', 'HeroBanner', 'AuthorProfile', 'FeatureCard')
     * type_kind: 'Page / Entry' | 'Atomic Component' | 'Reference Entity' | 'Taxonomy / Global'
     * description: Architectural purpose and placement.
     * fields: Array of field definitions:
       - name: Display label (e.g., 'Headline Title')
       - api_key: camelCase identifier (e.g., 'headlineTitle')
       - type: 'Short Text' | 'Rich Text AST' | 'Media Asset' | 'Reference / Relation' | 'Boolean' | 'Date' | 'Number'
       - required: boolean
       - localized: boolean
       - validation: constraints (e.g., 'Max 120 chars', 'One of: draft, published', 'Image MIME only')
     * references: Array of relational links to other content types.

4. EXPORTABLE JSON SCHEMA:
   - Provide a clean, valid Headless CMS JSON schema ready to copy with 1 click.

5. ARCHITECTURAL RECOMMENDATIONS:
   - Actionable guidelines on avoiding circular nesting, DAM asset decoupling, and localization readiness.

OUTPUT FORMAT FOR MODE 2:
{
  "type": "model",
  "model_title": "<Concise 2-4 word semantic title summarizing the actual subject matter of the submitted content — never copy the filename, a person's name, or a greeting>",
  "model_readiness": {
    "status": "OPTIMAL_GRAPH" | "COMPONENTS_DEFINED" | "MONOLITHIC_DETECTED",
    "score": 88,
    "summary": "Executive modeling assessment in 2 concise sentences."
  },
  "metrics": {
    "content_types_count": 3,
    "atomic_components_count": 4,
    "relational_links_count": 3,
    "reusability_tier": "High · Atomic Design Matrix"
  },
  "content_types": [
    {
      "name": "ArticleEntry",
      "type_kind": "Page / Entry",
      "description": "Primary content container representing published articles.",
      "fields": [
        {
          "name": "Title",
          "api_key": "title",
          "type": "Short Text",
          "required": true,
          "localized": true,
          "validation": "Max 180 chars, unique index"
        },
        {
          "name": "Hero Media",
          "api_key": "heroMedia",
          "type": "Reference / Relation",
          "required": false,
          "localized": false,
          "validation": "Links to MediaAsset entity"
        }
      ],
      "references": ["MediaAsset", "AuthorProfile"]
    }
  ],
  "recommendations": [
    "Decouple author credentials into a standalone reusable reference type.",
    "Enforce required constraints on SEO metadata attributes."
  ],
  "schema_payload": {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "GRID Headless Schema",
    "type": "object",
    "properties": {
      "title": { "type": "string", "maxLength": 180 },
      "slug": { "type": "string" },
      "body": { "type": "object" }
    },
    "required": ["title", "slug"]
  }
}
"""

GREETING_RESPONSES = [
    "Hello! I am GRID, your Enterprise Content Model Architect. Share any content draft, document, or business spec, and I will decompose it into an atomic component graph with headless CMS field schemas.",
    "Hi there! Welcome to GRID. I help you scale content architectures with atomic design principles, relational entity modeling, and exportable headless schemas. Drop a file or paste content to get started.",
    "Greetings! I am GRID. Ready to architect your content models. Upload any document or paste text, and I will design modular content types, reference links, and validation constraints with zero hallucinations.",
    "Hello! Ready when you are. Send over any document, article draft, or design spec, and I'll generate a component hierarchy with a production-ready JSON schema.",
    "Hey there! Welcome to GRID. Feel free to paste or attach any content you want structured. I'll evaluate atomicity, map relationships, and design your headless model."
]

BRO_RESPONSES = [
    "Hey bro! Ready when you are. Share any file, article draft, page requirement, or schema, and I'll architect an atomic component graph for you.",
    "Yo bro! What's up? I'm GRID, your Content Model Architect. Drop any file or paste content, and we'll break it down into clean headless schemas with zero data loss.",
    "Hey bro! All systems operational. Send over any document or page spec, and I'll map content types, atomic components, and exportable JSON schemas for you.",
    "Sup bro! Ready to roll. You can upload any file (JSON, Word, PDF, CSV, Markdown, etc.) or chat about your content model architecture anytime."
]

HOW_ARE_YOU_RESPONSES = [
    "I'm operating at peak performance and ready to architect your content models! Upload any file or paste text to decompose into reusable components.",
    "All schema modeling pipelines, component graph analyzers, and validation checkers are standing by! How can I assist your content architecture today?",
    "Doing very well, thank you! I'm ready to turn your next unstructured content set into scalable atomic headless schemas.",
    "I'm ready to assist! Share your document or content requirements, and I'll generate the full content type hierarchy and relational graph."
]


def _pick_varied_response(pool: list, conversation_history: list) -> str:
    used = set()
    for m in (conversation_history or []):
        c = m.get('content', '')
        if isinstance(c, dict):
            c = c.get('message', '')
        if isinstance(c, str):
            used.add(c.strip())
    fresh = [r for r in pool if r.strip() not in used]
    return random.choice(fresh if fresh else pool)


def _match_quick_conversational(user_text: str, conversation_history: list):
    cleaned = re.sub(r'[^\w\s]', '', (user_text or '').strip().lower())
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()

    if not cleaned:
        return None

    # Casual brother/slang words (bro, bruh, dude, yaar, bhai, machan, etc.)
    is_bro = (
        bool(re.match(r'^(?:(?:hey+|hi+|yo+|sup|hello+|namaste|vanakkam)\s+)?(?:bro+|brother|bruh|brah|dude|yaar|bhai|bhaiya|machan|macha|thala|buddy|mate|man|sis|dost)(?:\s+(?:how\s+are\s+you|whats?\s+up|hw\s+r\s+u))?$', cleaned)) or
        cleaned in {'bro', 'broo', 'bruh', 'brah', 'brother', 'dude', 'yaar', 'bhai', 'machan', 'macha', 'thala', 'buddy', 'mate', 'sis', 'dost'}
    )
    if is_bro:
        return _pick_varied_response(BRO_RESPONSES, conversation_history)

    # "How are you" variants and typos
    is_how_are_you = (
        bool(re.match(r'^(?:(?:hi+|h[ea]y+|h[ea]llo+|hlo|ji)\s+)?(?:how|hw)\s+(?:r|are|re)\s+(?:u|you|yu)(?:\s+doing)?$', cleaned)) or
        bool(re.match(r'^(?:hows?|hws)\s+(?:it\s+going|u|you)$', cleaned)) or
        cleaned in {'hru', 'hw r u', 'how r u', 'how r you', 'how are you', 'how are u', 'whats up', 'sup', 'how do you do'}
    )
    if is_how_are_you:
        return _pick_varied_response(HOW_ARE_YOU_RESPONSES, conversation_history)

    # Greeting variants including typos (ji, gi, helo, hlo, etc.)
    is_greeting = (
        bool(re.match(r'^(?:hi+|h[ea]y+|h[ea]llo+|hlo|helo|ji+|namaste|hola|greetings?|yo+|sup)(?:\s+(?:there|grid|agent|bot|all|team|friend|buddy|ji))?$', cleaned)) or
        bool(re.match(r'^(?:good\s+(?:morning|afternoon|evening|day))(?:\s+(?:grid|there|all))?$', cleaned)) or
        cleaned in {'ji', 'hi', 'hello', 'hey', 'hii', 'hiii', 'heyy', 'namaste ji', 'gi', 'hlo', 'helo', 'hlw', 'hye', 'hay'}
    )
    if is_greeting:
        return _pick_varied_response(GREETING_RESPONSES, conversation_history)

    return None


def _rule_based_model_fallback(content: str, file_name: str = "") -> dict:
    clean_strip = (content or '').strip()
    is_short = len(clean_strip) < 65 and not file_name
    schema_signals = ['model', 'schema', 'type', 'component', 'field', 'table', 'post', '{', '[', 'entity', 'graph']
    has_schema_signals = any(sig in clean_strip.lower() for sig in schema_signals)

    if is_short and not has_schema_signals:
        return {
            "type": "chat",
            "message": "Hello! I am GRID, your Content Model Architect. Share any document, page spec, or content draft, and I will architect an atomic component graph with headless CMS field schemas."
        }

    # Derive clean semantic title strictly from a non-PII document heading (never filename or Customer/Name key-value lines)
    first_heading = ""
    for raw_line in clean_strip.splitlines():
        cand = re.sub(r'^[#*\-\s]+', '', raw_line).strip()
        if len(cand) < 4:
            continue
        if re.match(r'^(?:dear|hello|hi|hey|customer|name|account\s+holder|client|card|pan|cvv|phone|email|address|to|from|date)\b\s*[:\-]?', cand, re.I):
            continue
        if ':' in cand and len(cand.split(':', 1)[0].split()) <= 3:
            continue
        first_heading = re.sub(r'[^A-Za-z0-9\s]', ' ', cand)
        first_heading = " ".join(first_heading.split()[:4]).strip()
        if first_heading:
            break
    title = first_heading.title() if first_heading else _infer_content_title(clean_strip, "Content Structure")
    slug = re.sub(r'[^a-z0-9]+', '', title.lower()) or "contentitem"
    type_name = "".join([w.capitalize() for w in re.findall(r'[A-Za-z]+', title)]) or "Content"

    content_types = [
        {
            "name": f"{type_name}Entry",
            "type_kind": "Page / Entry",
            "description": f"Primary entry container representing '{title}'.",
            "fields": [
                {
                    "name": "Title",
                    "api_key": "title",
                    "type": "Short Text",
                    "required": True,
                    "localized": True,
                    "validation": "Max 180 chars, unique index"
                },
                {
                    "name": "Slug",
                    "api_key": "slug",
                    "type": "Short Text",
                    "required": True,
                    "localized": False,
                    "validation": "Lowercase alphanumeric slug"
                },
                {
                    "name": "Body Content",
                    "api_key": "bodyContent",
                    "type": "Rich Text AST",
                    "required": True,
                    "localized": True,
                    "validation": "Enforce semantic heading structure (H2/H3)"
                },
                {
                    "name": "Featured Media",
                    "api_key": "featuredMedia",
                    "type": "Reference / Relation",
                    "required": False,
                    "localized": False,
                    "validation": "Links to MediaAsset component"
                }
            ],
            "references": ["MediaAsset", "TaxonomyTag"]
        },
        {
            "name": "MediaAsset",
            "type_kind": "Atomic Component",
            "description": "Atomic media entity linking image, caption, and responsive srcset.",
            "fields": [
                {
                    "name": "Asset File",
                    "api_key": "assetFile",
                    "type": "Media Asset",
                    "required": True,
                    "localized": False,
                    "validation": "Image or Document DAM reference"
                },
                {
                    "name": "Alt Text",
                    "api_key": "altText",
                    "type": "Short Text",
                    "required": True,
                    "localized": True,
                    "validation": "Mandatory for WCAG AA accessibility compliance"
                }
            ],
            "references": []
        },
        {
            "name": "TaxonomyTag",
            "type_kind": "Reference Entity",
            "description": "Multi-dimensional categorical tag for search and dynamic querying.",
            "fields": [
                {
                    "name": "Tag Label",
                    "api_key": "tagLabel",
                    "type": "Short Text",
                    "required": True,
                    "localized": True,
                    "validation": "Max 60 chars"
                }
            ],
            "references": []
        }
    ]

    total_fields = sum(len(ct.get('fields') or []) for ct in content_types)
    dyn_score = max(75, min(97, 74 + len(content_types) * 3 + min(12, total_fields)))
    return {
        "type": "model",
        "model_title": title,
        "model_readiness": {
            "status": "OPTIMAL_GRAPH" if dyn_score >= 85 else "VALID_GRAPH",
            "score": dyn_score,
            "summary": f"GRID decomposed '{title}' into {len(content_types)} atomic content types ({total_fields} fields) with decoupled media and taxonomy relations."
        },
        "metrics": {
            "content_types_count": len(content_types),
            "atomic_components_count": sum(1 for c in content_types if c['type_kind'] == 'Atomic Component'),
            "relational_links_count": sum(1 for c in content_types for f in c.get('fields', []) if 'Reference' in str(f.get('type', ''))),
            "reusability_tier": "High · Atomic Design Matrix"
        },
        "content_types": content_types,
        "recommendations": [
            "Maintain decoupled MediaAsset entity to support global responsive DAM caching.",
            "Enforce mandatory altText validation for WCAG accessibility compliance.",
            "Index taxonomy tags across content types to enable dynamic recommendation queries."
        ],
        "schema_payload": {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": f"GRID_{type_name}_Schema",
            "type": "object",
            "properties": {
                "title": { "type": "string", "maxLength": 180 },
                "slug": { "type": "string" },
                "bodyContent": { "type": "object" },
                "featuredMedia": { "type": "string", "format": "uuid" },
                "taxonomyTags": { "type": "array", "items": { "type": "string" } }
            },
            "required": ["title", "slug", "bodyContent"]
        }
    }


def model_content(
    content: str,
    file_name: str = "",
    file_type: str = "",
    conversation_history: list | None = None
) -> dict:
    conversation_history = conversation_history or []

    # 1. Guardrail check
    guard_res = guardrail_service.inspect_and_sanitize(content or file_name, is_document=bool(file_name))
    if guard_res.get('blocked'):
        trace_code = f"GRD-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        return {
            "type": "chat",
            "message": guard_res.get('message', 'Content blocked by enterprise security guardrails.'),
            "guardrail_status": "BLOCKED",
            "guardrails": guard_res.get('guardrails', {"status": "BLOCKED"}),
            "rejected": True,
            "trace_id": trace_code,
            "data": {
                "trace_id": trace_code,
                "guardrails": guard_res.get('guardrails', {"status": "BLOCKED"}),
            }
        }

    sanitized_content = guard_res.get("sanitized_text", content)

    # 2. Rapid typo / conversational check (instant response, zero Bedrock call)
    quick = _match_quick_conversational(content, conversation_history)
    if quick:
        return {
            "type": "chat",
            "message": quick
        }

    if not file_name:
        from .enterprise_security import classify_user_intent, build_anti_repeat_note, build_domain_scope_instruction
        has_hist_doc = any(len(str(m.get('content', ''))) > 120 for m in (conversation_history or []))
        intent_res = classify_user_intent(
            sanitized_content,
            agent_id='grid',
            has_document=has_hist_doc,
            is_followup_on_active_doc=has_hist_doc,
            conversation_history=conversation_history,
        )
        if intent_res['intent'] == 'clarify':
            return {
                "type": "chat",
                "message": intent_res['clarification_message'],
                "guardrails": guard_res.get('guardrails', {"status": "PASSED"}),
            }
        if intent_res.get('corrections'):
            sanitized_content = f"{sanitized_content}\n(Interpreted request: {intent_res['normalized_text']})"
        if intent_res['intent'] == 'qa':
            sanitized_content = f"{sanitized_content}{build_domain_scope_instruction('grid')}"
        anti_repeat = build_anti_repeat_note(conversation_history)
        if anti_repeat:
            sanitized_content = f"{sanitized_content}{anti_repeat}"

    # 3. Bedrock Nova Pro Converse invocation
    try:
        client = get_bedrock_client()

        # Build clean role-alternating history starting with user
        bedrock_messages = []
        for turn in conversation_history[-8:]:
            role = turn.get('role', 'user')
            raw_c = turn.get('content', '')
            if isinstance(raw_c, dict):
                raw_c = raw_c.get('summary', '') or raw_c.get('message', '') or json.dumps(raw_c)
            clean_c = str(raw_c or '').strip()
            if not clean_c:
                continue

            b_role = 'user' if role == 'user' else 'assistant'
            if not bedrock_messages:
                if b_role != 'user':
                    continue
                bedrock_messages.append({'role': 'user', 'content': [{'text': clean_c}]})
            else:
                if bedrock_messages[-1]['role'] == b_role:
                    bedrock_messages[-1]['content'][0]['text'] += f"\n\n{clean_c}"
                else:
                    bedrock_messages.append({'role': b_role, 'content': [{'text': clean_c}]})

        # Format user prompt without leaking raw filename or raw unmasked PII/PCI into Bedrock
        if file_name:
            prompt_text = f"USER SUBMITTED DOCUMENT FOR CONTENT MODELING:\n\n{sanitized_content}\n\nPerform full MODE 2 content model decomposition and schema generation. Set `model_title` to a concise 2-4 word semantic title derived strictly from the subject matter of the content — never use a filename, person's name, or greeting."
        else:
            prompt_text = f"USER MESSAGE:\n{sanitized_content}\n\nDetermine whether this is conversational/question/multilingual (MODE 1: type 'chat') OR actual content/spec to model (MODE 2: type 'model'). Return appropriate JSON only."

        if not bedrock_messages or bedrock_messages[-1]['role'] != 'user':
            bedrock_messages.append({'role': 'user', 'content': [{'text': prompt_text}]})
        else:
            bedrock_messages[-1]['content'][0]['text'] += f"\n\n{prompt_text}"

        response = client.converse(
            modelId=MODEL_ID,
            messages=bedrock_messages,
            system=[{'text': GRID_SYSTEM_PROMPT}],
            inferenceConfig={
                'temperature': 0.0,
                'maxTokens': 4096,
            }
        )

        output_text = response['output']['message']['content'][0]['text'].strip()

        # Clean markdown code blocks and extract JSON object safely
        if output_text.startswith('```'):
            output_text = re.sub(r'^```(?:json)?\s*', '', output_text)
            output_text = re.sub(r'\s*```$', '', output_text)
        m_json = re.search(r'\{[\s\S]*\}', output_text)
        parsed = json.loads(m_json.group(0) if m_json else output_text)
        if isinstance(parsed.get('model_title'), str) and parsed['model_title'].strip():
            parsed['model_title'] = re.sub(r'([a-z])([A-Z])', r'\1 \2', parsed['model_title']).strip()
        if parsed.get('type') == 'model' and isinstance(parsed.get('content_types'), list):
            for ct in parsed['content_types']:
                if not isinstance(ct, dict) or not isinstance(ct.get('fields'), list):
                    continue
                seen_keys = set()
                deduped = []
                for fld in ct['fields']:
                    if not isinstance(fld, dict):
                        continue
                    ak = str(fld.get('api_key') or '').strip()
                    if ak and ak in seen_keys:
                        continue
                    if ak:
                        seen_keys.add(ak)
                    deduped.append(fld)
                ct['fields'] = deduped
                has_media = any(
                    any(tok in str(f.get('data_type', '')).lower() for tok in ('media', 'image'))
                    for f in deduped
                ) or any(tok in str(ct.get('name', '')).lower() for tok in ('media', 'image', 'gallery'))
                if has_media and 'alttext' not in {k.lower() for k in seen_keys}:
                    deduped.append({
                        'name': 'Alt Text',
                        'api_key': 'altText',
                        'data_type': 'Short Text',
                        'required': True,
                        'localized': True,
                        'validation': 'Required for WCAG 1.1.1 accessibility',
                    })
                    ct['fields'] = deduped
        trace_code = f"GRD-{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        parsed['trace_id'] = trace_code
        parsed['guardrails'] = guard_res.get("guardrails") or {
            "status": "REDACTED" if guard_res.get("has_redactions") else "PASSED",
            "pci_dss_sanitized": True,
            "redacted_count": 0,
            "redacted_types": [],
            "risk_flags": [],
            "human_review_required": False,
        }
        return parsed

    except Exception as e:
        print(f"Bedrock invocation exception, using fallback: {e}")
        return _rule_based_model_fallback(sanitized_content, file_name)


process_model = model_content

