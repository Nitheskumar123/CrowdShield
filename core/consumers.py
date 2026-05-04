"""
WebSocket Consumers
Handles real-time communication between server and clients
"""
import json
from channels.generic.websocket import AsyncWebsocketConsumer
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

class VideoProcessingConsumer(AsyncWebsocketConsumer):
    """Handles real-time video processing updates"""
    
    async def connect(self):
        """Called when WebSocket connection is established"""
        self.video_id = self.scope['url_route']['kwargs'].get('video_id', 'all')
        self.room_group_name = f'video_processing_{self.video_id}'
        
        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        await self.accept()
        
        # Send connection confirmation
        await self.send(text_data=json.dumps({
            'type': 'connection_established',
            'message': 'Connected to video processing updates'
        }))
    
    async def disconnect(self, close_code):
        """Called when WebSocket connection is closed"""
        # Leave room group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
    
    async def receive(self, text_data):
        """Receive message from WebSocket (client to server)"""
        text_data_json = json.loads(text_data)
        message_type = text_data_json.get('type')
        
        # Echo back for testing
        await self.send(text_data=json.dumps({
            'type': 'echo',
            'message': f'Server received: {message_type}'
        }))
    
    # Handler for frame processing updates
    async def frame_processed(self, event):
        """Send frame processing update to WebSocket"""
        await self.send(text_data=json.dumps({
            'type': 'frame_processed',
            'frame_number': event['frame_number'],
            'total_frames': event['total_frames'],
            'crowd_count': event.get('crowd_count', 0),
            'message': event.get('message', '')
        }))
    
    # Handler for risk alerts
    async def risk_alert(self, event):
        """Send risk alert to WebSocket"""
        await self.send(text_data=json.dumps({
            'type': 'risk_alert',
            'frame_number': event['frame_number'],
            'risk_score': event['risk_score'],
            'risk_level': event['risk_level'],
            'crowd_count': event['crowd_count'],
            'message': event.get('message', '')
        }))
    
    # Handler for processing complete
    async def processing_complete(self, event):
        """Send completion message to WebSocket"""
        await self.send(text_data=json.dumps({
            'type': 'processing_complete',
            'message': event['message'],
            'video_id': event.get('video_id'),
            'total_frames': event.get('total_frames', 0)
        }))
    
    # Handler for progress updates
    async def progress_update(self, event):
        """Send progress update to WebSocket"""
        await self.send(text_data=json.dumps({
            'type': 'progress_update',
            'stage': event['stage'],
            'progress': event['progress'],
            'message': event['message']
        }))


# Utility function to send messages from synchronous code
def send_websocket_message(video_id, message_type, data):
    """
    Send WebSocket message from sync code (like Django commands)
    
    Args:
        video_id: Video ID or 'all' for broadcast
        message_type: Type of message (frame_processed, risk_alert, etc.)
        data: Dictionary of data to send
    """
    channel_layer = get_channel_layer()
    room_group_name = f'video_processing_{video_id}'
    
    async_to_sync(channel_layer.group_send)(
        room_group_name,
        {
            'type': message_type,
            **data
        }
    )
