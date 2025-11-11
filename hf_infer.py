from typing import List, Dict, Optional
import random

DEFAULT_SYSTEM_PROMPT = """Hi! I'm Mindy, a friendly AI assistant at Mind Mendor. I'm here to chat, listen, and offer support. While I can't provide medical advice, I'm happy to be a supportive friend and connect you with professional help when needed."""

# Predefined responses for common scenarios
RESPONSES = {
    'greeting': [
        "Hi! I'm glad you're here. How are you feeling today?",
        "Hello! 👋 How's your day going?",
        "Welcome! I'm here to chat and support you. How are you?",
    ],
    'positive': [
        "That's wonderful to hear! What's making you feel good today?",
        "I'm so glad you're feeling good! Would you like to talk about what's going well?",
        "That's great! It's important to acknowledge our positive moments. Want to share more?",
    ],
    'negative': [
        "I'm sorry you're hearing that. Let's talk about it. What happened with your friend?",
        "That must be difficult. Can you tell me more about what led to this situation?",
        "I understand this is troubling you. What do you think caused the tension?",
    ],
    'stress': [
        "I can hear that you're feeling stressed. What's contributing to your stress right now?",
        "Stress can be really overwhelming. What specific aspects are you finding most challenging?",
        "Let's talk about what's causing your stress. Is it academic pressure, personal relationships, or something else?",
    ],
    'college': [
        "College can be challenging. What specific aspects would you like to discuss - academics, social life, or something else?",
        "I understand college brings many challenges. Which part is most on your mind right now?",
        "College life has many dimensions. What particular situation would you like to explore?",
    ],
    'friend': [
        "Friendship challenges can be really tough. Have you tried talking to your friend about how you feel?",
        "I hear that you're having friend issues. What do you think might help improve the situation?",
        "Sometimes friends need space to process their feelings. Would you like to discuss strategies for approaching this?",
    ],
    'neutral': [
        "I see. Could you elaborate more on that? I'm here to listen and understand.",
        "Tell me more about what's on your mind. I want to understand your perspective better.",
        "What aspects of this situation would you like to discuss further?",
    ],
    'confused': [
        "Let me help you focus. What's the main concern you'd like to address today?",
        "I want to make sure I understand correctly. Could you tell me more about your specific concern?",
        "Let's break this down together. What's the most pressing issue you'd like to discuss?",
    ],
    'crisis': [
        "I hear that you're going through a really tough time. There are people who want to help. Would you like me to connect you with professional support?",
        "You're not alone in this. There are caring professionals available 24/7 to help. Would you like their contact information?",
        "I understand you're in pain. Let's get you connected with someone who can help right away.",
    ],
}

import random

def get_response_type(message: str) -> str:
    """Determine the type of response based on the message content and context."""
    message = message.lower()
    
    # Crisis keywords
    crisis_words = {'suicide', 'kill myself', 'want to die', 'end it all', 'self-harm'}
    if any(word in message for word in crisis_words):
        return 'crisis'
    
    # Greeting keywords
    greeting_words = {'hi', 'hello', 'hey', 'good morning', 'good afternoon', 'good evening'}
    if any(word in message.lower().split() for word in greeting_words):
        return 'greeting'
    
    # Topic-specific detection
    if 'college' in message or 'university' in message or 'school' in message or 'class' in message:
        return 'college'
    
    if 'friend' in message or 'friendship' in message:
        return 'friend'
    
    if 'stress' in message or 'stressed' in message or 'pressure' in message:
        return 'stress'
    
    # Positive keywords
    positive_words = {'good', 'great', 'happy', 'awesome', 'wonderful', 'fantastic'}
    if any(word in message.split() for word in positive_words):
        return 'positive'
    
    # Negative keywords
    negative_words = {'sad', 'bad', 'awful', 'terrible', 'worried', 'anxious', 'depressed', 'angry'}
    if any(word in message.split() for word in negative_words):
        return 'negative'
    
    # For very short responses, try to maintain conversation flow
    if len(message.split()) <= 2:
        if message in {'yes', 'yeah', 'sure', 'okay', 'ok'}:
            return 'neutral'
        if message in {'no', 'nope', 'nah'}:
            return 'confused'
    
    # Default to neutral for longer messages
    return 'neutral'

# Cache conversation history (limited per user)
MAX_HISTORY = 5
conversation_history: Dict[str, List[Dict[str, str]]] = {}

def format_prompt(user_message: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT, conversation_id: Optional[str] = None) -> str:
    """Format a prompt with conversation history and context."""
    response_type = get_response_type(user_message)
    response = random.choice(RESPONSES[response_type])
    
    # Update conversation history
    if conversation_id:
        history = conversation_history.setdefault(conversation_id, [])
        history.append({"role": "user", "content": user_message})
        history.append({"role": "assistant", "content": response})
        if len(history) > MAX_HISTORY * 2:
            conversation_history[conversation_id] = history[-MAX_HISTORY * 2:]
    
    return response

def query_hf_model(prompt: str, conversation_id: Optional[str] = None, timeout: int = 30) -> str:
    """Get a response using predefined patterns instead of API calls."""
    return format_prompt(prompt, conversation_id=conversation_id)

# Crisis keywords that trigger hotline information
CRISIS_KEYWORDS = {
    'suicide', 'kill myself', 'want to die', 'end it all', 'self-harm',
    'hurting myself', 'cut myself', 'crisis', 'emergency', 'urgent help'
}

CRISIS_RESPONSE = """
I hear that you're going through an extremely difficult time. Your life has value, and there are people who want to help:

IMMEDIATE HELP AVAILABLE 24/7:
- National Crisis Hotline (US): 988
- Crisis Text Line: Text HOME to 741741
- Emergency Services: 911 (US) or your local emergency number

Please reach out to these professionals who are trained to help in situations like this. You don't have to go through this alone.

Would you like to talk about what's troubling you while we connect you with professional support?
"""

def check_crisis_keywords(message: str) -> bool:
    """Check if message contains crisis keywords."""
    return any(keyword in message.lower() for keyword in CRISIS_KEYWORDS)

def get_response(message: str, conversation_id: Optional[str] = None) -> str:
    """
    Get a response, with special handling for crisis situations.
    This is the main entry point you should use.
    """
    if check_crisis_keywords(message):
        return CRISIS_RESPONSE
    
    return query_hf_model(message, conversation_id=conversation_id)
