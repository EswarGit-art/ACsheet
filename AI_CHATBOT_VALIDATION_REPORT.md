# ROOFVERSE AI – AI Chatbot Validation

## Implemented

- Provider-independent backend adapter
- Groq legacy fallback
- OpenRouter support
- Hugging Face support
- OpenAI-compatible support
- Verified database context retrieval
- Provider and model response metadata
- Timeout handling
- Provider status and connection test endpoints
- Chat history limits
- User message sanitization in prompt context
- Floating customer widget

## Backend failure behavior

LOCALLY TESTED:

- Missing provider configuration is rejected safely
- Missing API key is not exposed
- Protected AI test endpoints require authentication

BLOCKED:

- Real Groq connection
- Real OpenRouter connection
- Real Hugging Face connection
- Real OpenAI-compatible connection
- Tamil and English live response validation

No live provider success is claimed.
