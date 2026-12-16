from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph
from loguru import logger

from app.core.config import settings
from app.llm.llm import get_llm

# Single source of truth for routing: maps the LLM's chosen route to its graph node.
# The LLM is told these names in the extraction system prompt; here we wire them to nodes
# and validate the LLM's output against them.
ROUTE_TO_NODE = {
    "retention": "retention",
    "frustration": "frustration",
    "escalation": "escalation",
    "feedback": "feedback",
    "security": "security",
    "billing": "billing",
    "compliance": "compliance",
    "human_review": "human_review",
    "spam": "spam",
    "default": "default",
}


class PendingEmail(TypedDict):
    to: str
    subject: str
    body: str


class GraphState(TypedDict):
    interaction_id: int
    text: str
    customer_email: Optional[str]
    intent: Optional[str]
    sentiment: Optional[str]
    route: Optional[str]
    action_type: Optional[str]
    outgoing_message: Optional[str]
    status: Optional[str]
    priority: Optional[str]
    confidence_score: Optional[float]
    feature_tag: Optional[str]
    is_spam: Optional[bool]
    attachments: Optional[list]
    pending_email: Optional[PendingEmail]


def llm_extraction_node(state: GraphState):
    llm = get_llm()
    result = llm.extract_intent_and_sentiment(state["text"], state.get("attachments", []))

    route = result.route
    if route not in ROUTE_TO_NODE:
        logger.warning(f"LLM returned unknown route '{route}', falling back to human_review")
        route = "human_review"
    elif route != "spam" and result.confidence < settings.confidence_threshold:
        logger.info(
            f"Confidence {result.confidence} below threshold {settings.confidence_threshold}; "
            f"overriding route '{route}' -> human_review"
        )
        route = "human_review"

    return {
        "intent": result.intent,
        "sentiment": result.sentiment,
        "confidence_score": result.confidence,
        "priority": result.priority,
        "feature_tag": result.feature,
        "is_spam": result.is_spam,
        "route": route,
    }

def retention_agent_node(state: GraphState):
    reply = "We noticed you requested to cancel or downgrade. We hate to see you go! A specialized retention specialist will reach out shortly with options that might better suit your needs."
    result: dict = {
        "action_type": "Retention_Offer_Sent",
        "outgoing_message": reply,
        "status": "Action_Taken",
    }
    if state.get("customer_email") and "@" in state["customer_email"]:
        result["pending_email"] = {"to": state["customer_email"], "subject": "Important: Your Account Request", "body": reply}
    return result

def frustration_agent_node(state: GraphState):
    reply = "We are incredibly sorry for the frustration. A senior team member has been notified and will reach out to you personally to resolve this immediately."
    result: dict = {
        "action_type": "Frustration_Apology_Sent",
        "outgoing_message": reply,
        "status": "Escalated",
    }
    if state.get("customer_email") and "@" in state["customer_email"]:
        result["pending_email"] = {"to": state["customer_email"], "subject": "Apology from CX Flow", "body": reply}
    return result

def escalation_agent_node(state: GraphState):
    reply = "Your issue has been escalated to our VIP support queue. You will receive a response within 1 hour."
    result: dict = {
        "action_type": "VIP_Escalation",
        "outgoing_message": reply,
        "status": "Escalated",
    }
    if state.get("customer_email") and "@" in state["customer_email"]:
        result["pending_email"] = {"to": state["customer_email"], "subject": "Support Escalation Notice", "body": reply}
    return result

def feedback_agent_node(state: GraphState):
    reply = "Thank you for your feedback! We have logged this directly with our product engineering team."
    return {
        "action_type": "Product_Feedback_Logged",
        "outgoing_message": reply,
        "status": "Logged"
    }

def security_agent_node(state: GraphState):
    return {
        "action_type": "Security_Incident_Flagged",
        "outgoing_message": "Internal Action: Passed to security team.",
        "status": "Escalated"
    }

def billing_agent_node(state: GraphState):
    return {
        "action_type": "Billing_Review_Requested",
        "outgoing_message": "Internal Action: Passed to finance team.",
        "status": "Escalated"
    }

def compliance_agent_node(state: GraphState):
    return {
        "action_type": "Legal_Compliance_Review",
        "outgoing_message": "Internal Action: Passed to legal team.",
        "status": "Escalated"
    }

def human_review_node(state: GraphState):
    draft_message = None
    try:
        draft_message = get_llm().draft_reply(
            state.get("text", ""), state.get("intent", "Unknown"), state.get("sentiment", "Unknown")
        )
    except Exception as e:
        logger.warning(f"Failed to generate draft for human review: {e}")

    if not draft_message:
        draft_message = "Thank you for reaching out. We have received your message and a team member will review and respond shortly."

    return {
        "action_type": "Human_Review_Required",
        "outgoing_message": draft_message,
        "status": "Draft_Pending_Approval"
    }

def spam_node(state: GraphState):
    return {
        "action_type": "Spam_Ignored",
        "outgoing_message": None,
        "status": "Spam"
    }

def default_agent_node(state: GraphState):
    reply = "Thank you for reaching out. We have received your message and will get back to you shortly."
    return {
        "action_type": "Standard_AutoReply",
        "outgoing_message": reply,
        "status": "Action_Taken"
    }


def route_intent(state: GraphState):
    return state.get("route", "default")

workflow = StateGraph(GraphState)

workflow.add_node("llm_extractor", llm_extraction_node)
workflow.add_node("retention", retention_agent_node)
workflow.add_node("frustration", frustration_agent_node)
workflow.add_node("escalation", escalation_agent_node)
workflow.add_node("feedback", feedback_agent_node)
workflow.add_node("security", security_agent_node)
workflow.add_node("billing", billing_agent_node)
workflow.add_node("compliance", compliance_agent_node)
workflow.add_node("human_review", human_review_node)
workflow.add_node("spam", spam_node)
workflow.add_node("default", default_agent_node)

workflow.set_entry_point("llm_extractor")

workflow.add_conditional_edges(
    "llm_extractor",
    route_intent,
    ROUTE_TO_NODE,
)

workflow.add_edge("retention", END)
workflow.add_edge("frustration", END)
workflow.add_edge("escalation", END)
workflow.add_edge("feedback", END)
workflow.add_edge("security", END)
workflow.add_edge("billing", END)
workflow.add_edge("compliance", END)
workflow.add_edge("human_review", END)
workflow.add_edge("spam", END)
workflow.add_edge("default", END)

app_graph = workflow.compile()
