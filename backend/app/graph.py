from typing import Optional, TypedDict

from langgraph.graph import END, StateGraph
from loguru import logger

from app.gmail.client import send_email
from app.llm.llm import get_llm
from app.llm.prompts import build_review_draft_prompt


class GraphState(TypedDict):
    interaction_id: int
    text: str
    customer_email: Optional[str]
    intent: Optional[str]
    sentiment: Optional[str]
    summary: Optional[str]
    action_type: Optional[str]
    outgoing_message: Optional[str]
    status: Optional[str]
    priority: Optional[str]
    confidence_score: Optional[float]
    feature_tag: Optional[str]
    is_spam: Optional[bool]
    attachments: Optional[list]


def llm_extraction_node(state: GraphState):
    llm = get_llm()
    result = llm.extract_intent_and_sentiment(state["text"], state.get("attachments", []))
    return {
        "intent": result.get("intent", "General Support"),
        "sentiment": result.get("sentiment", "Neutral"),
        "confidence_score": result.get("confidence", 1.0),
        "priority": result.get("priority", "P3"),
        "feature_tag": result.get("feature", None),
        "is_spam": result.get("is_spam", False)
    }

def retention_agent_node(state: GraphState):
    reply = "We noticed you requested to cancel or downgrade. We hate to see you go! A specialized retention specialist will reach out shortly with options that might better suit your needs."
    
    if state.get("customer_email") and "@" in state["customer_email"]:
        try:
            send_email(state["customer_email"], "Important: Your Account Request", reply)
        except Exception as e:
            logger.error(f"Failed to send email: {e}")

    return {
        "action_type": "Retention_Offer_Sent",
        "outgoing_message": reply,
        "status": "Action_Taken"
    }

def frustration_agent_node(state: GraphState):
    reply = "We are incredibly sorry for the frustration. A senior team member has been notified and will reach out to you personally to resolve this immediately."
    
    if state.get("customer_email") and "@" in state["customer_email"]:
        try:
            send_email(state["customer_email"], "Apology from CX Flow", reply)
        except Exception as e:
            logger.error(f"Failed to send email: {e}")

    return {
        "action_type": "Frustration_Apology_Sent",
        "outgoing_message": reply,
        "status": "Escalated"
    }

def escalation_agent_node(state: GraphState):
    reply = "Your issue has been escalated to our VIP support queue. You will receive a response within 1 hour."
    
    if state.get("customer_email") and "@" in state["customer_email"]:
        try:
            send_email(state["customer_email"], "Support Escalation Notice", reply)
        except Exception as e:
            logger.error(f"Failed to send email: {e}")

    return {
        "action_type": "VIP_Escalation",
        "outgoing_message": reply,
        "status": "Escalated"
    }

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
        llm = get_llm()
        prompt = build_review_draft_prompt(
            state.get("text", ""), state.get("intent", "Unknown"), state.get("sentiment", "Unknown")
        )
        response = llm.client.models.generate_content(
            model=llm.model,
            contents=prompt,
        )
        draft_message = response.text.strip()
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
    confidence = state.get("confidence_score", 1.0)
    intent = state.get("intent", "").lower()
    sentiment = state.get("sentiment", "").lower()

    if state.get("is_spam"):
        return "spam"

    # Low confidence or high-risk intents always go to a human.
    if confidence < 0.75:
        return "human_review"
    if "refund" in intent or "legal" in intent or "compliance" in intent:
        return "human_review"

    if "security" in intent:
        return "security"
    elif "compliance" in intent:
        return "compliance"
    elif "billing" in intent:
        return "billing"
    elif "cancel" in intent or "downgrade" in intent:
        return "retention"
    elif "escalation" in intent or "vip" in intent:
        return "escalation"
    elif "negative" in sentiment or "frustrated" in sentiment:
        return "frustration"
    elif "feedback" in intent or "bug" in intent:
        return "feedback"
    
    return "default"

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
    {
        "retention": "retention",
        "frustration": "frustration",
        "escalation": "escalation",
        "feedback": "feedback",
        "security": "security",
        "billing": "billing",
        "compliance": "compliance",
        "human_review": "human_review",
        "spam": "spam",
        "default": "default"
    }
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
