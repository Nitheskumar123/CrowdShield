"""
CSRNet Crowd Prediction - Django Integration
"""
import os
import numpy as np
import cv2
import torch
import torchvision.transforms as transforms
from PIL import Image
from django.conf import settings
from .csrnet import CSRNet
import warnings

# Handle torch.hub import
try:
    from torch.hub import download_url_to_file
except ImportError:
    from torch.utils.model_zoo import load_url as download_url_to_file

warnings.filterwarnings('ignore')


class CrowdPredictor:
    """Handles crowd counting predictions using CSRNet"""
    
    def __init__(self):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = None
        self.weights_path = os.path.join(settings.BASE_DIR, 'models', 'weights.pth')
        
        # Ensure models directory exists
        os.makedirs(os.path.dirname(self.weights_path), exist_ok=True)
        
    def download_weights(self):
        """Download pre-trained weights if not exists"""
        url = "https://huggingface.co/rootstrap-org/crowd-counting/resolve/main/weights.pth"
        
        if not os.path.exists(self.weights_path):
            print("⬇️ Downloading CSRNet pretrained weights...")
            download_url_to_file(url, self.weights_path)
            print("✅ Weights downloaded")
        else:
            print("✅ Weights already exist")
    
    def load_model(self):
        """Load CSRNet model with pretrained weights"""
        if self.model is not None:
            return self.model
        
        # Download weights if needed
        self.download_weights()
        
        # Load model
        self.model = CSRNet()
        checkpoint = torch.load(self.weights_path, map_location=self.device)
        
        if 'state_dict' in checkpoint:
            self.model.load_state_dict(checkpoint['state_dict'])
        else:
            self.model.load_state_dict(checkpoint)
        
        self.model.to(self.device)
        self.model.eval()
        print(f"✅ CSRNet model loaded on {self.device}")
        
        return self.model
    
    def predict_from_path(self, image_path):
        """
        Predict crowd count from image file path
        
        Args:
            image_path: Full path to image file
            
        Returns:
            dict with 'count', 'density_map', 'original_image'
        """
        # Load model if not loaded
        if self.model is None:
            self.load_model()
        
        # Load image
        img = Image.open(image_path).convert('RGB')
        
        # Prevent OOM - resize large images
        if max(img.size) > 2000:
            img = img.resize((img.size[0]//2, img.size[1]//2), Image.BICUBIC)
            print("ℹ️ Image resized for safety")
        
        original_img = np.array(img)
        
        # Transform for model
        transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])
        
        img_tensor = transform(img).unsqueeze(0).to(self.device)
        
        # Prediction
        with torch.no_grad():
            density_map = self.model(img_tensor)
        
        density_map = density_map.squeeze().cpu().numpy()
        count = density_map.sum()
        
        return {
            'count': int(count),
            'density_map': density_map,
            'original_image': original_img
        }
    
    def predict_from_frame(self, frame_array):
        """
        Predict crowd count from numpy array (video frame)
        
        Args:
            frame_array: numpy array of image (BGR format from OpenCV)
            
        Returns:
            dict with 'count', 'density_map', 'original_image'
        """
        # Load model if not loaded
        if self.model is None:
            self.load_model()
        
        # Convert BGR to RGB
        img_rgb = cv2.cvtColor(frame_array, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(img_rgb)
        
        # Prevent OOM
        if max(img.size) > 2000:
            img = img.resize((img.size[0]//2, img.size[1]//2), Image.BICUBIC)
        
        original_img = np.array(img)
        
        # Transform
        transform = transforms.Compose([
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])
        
        img_tensor = transform(img).unsqueeze(0).to(self.device)
        
        # Prediction
        with torch.no_grad():
            density_map = self.model(img_tensor)
        
        density_map = density_map.squeeze().cpu().numpy()
        count = density_map.sum()
        
        return {
            'count': int(count),
            'density_map': density_map,
            'original_image': original_img
        }
    
    def generate_heatmap(self, density_map, original_image, save_path=None):
        """
        Generate heatmap overlay on original image
        
        Args:
            density_map: Density map from prediction
            original_image: Original image array
            save_path: Optional path to save heatmap
            
        Returns:
            overlay image array
        """
        h, w = original_image.shape[:2]
        density_resized = cv2.resize(density_map, (w, h))
        
        # Normalize density map
        density_norm = (density_resized - density_resized.min()) / \
                       (density_resized.max() - density_resized.min() + 1e-8)
        density_norm = (density_norm * 255).astype(np.uint8)
        
        # Create heatmap
        heatmap = cv2.applyColorMap(density_norm, cv2.COLORMAP_JET)
        
        # Overlay on original
        overlay = cv2.addWeighted(original_image, 0.6, heatmap, 0.4, 0)
        
        # Save if path provided
        if save_path:
            cv2.imwrite(save_path, overlay)
        
        return overlay
    
    # NEW METHOD
    def generate_density_map_image(self, density_map, save_path=None):
        """
        Generate standalone density map visualization (like in your original code)
        
        Args:
            density_map: Density map from prediction
            save_path: Optional path to save density map image
            
        Returns:
            density map image array
        """
        # Normalize density map
        density_norm = (density_map - density_map.min()) / \
                       (density_map.max() - density_map.min() + 1e-8)
        density_norm = (density_norm * 255).astype(np.uint8)
        
        # Apply colormap
        density_colored = cv2.applyColorMap(density_norm, cv2.COLORMAP_JET)
        
        # Save if path provided
        if save_path:
            cv2.imwrite(save_path, density_colored)
        
        return density_colored
