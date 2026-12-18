"""Provider-agnostic chat backend.

Later panes can set :attr:`ChatClient.system_prompt` and call
:meth:`ChatClient.set_project_context` to inject the active zoom, project
tree, or AST catalog without rewriting the HTTP client.
"""

from zoomide.ai.client import DEFAULT_SYSTEM_PROMPT, ChatClient, ChatError, ChatRequest
from zoomide.ai.settings import AISettings, load_settings, save_settings

__all__ = [
    "AISettings",
    "ChatClient",
    "ChatError",
    "ChatRequest",
    "DEFAULT_SYSTEM_PROMPT",
    "load_settings",
    "save_settings",
]
