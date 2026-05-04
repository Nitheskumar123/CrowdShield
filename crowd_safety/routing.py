"""
Main WebSocket routing configuration
"""
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from core.routing import websocket_urlpatterns

# Routing is handled in asgi.py
