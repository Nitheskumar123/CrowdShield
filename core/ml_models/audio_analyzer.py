"""Audio Analyzer for Stampede Detection
Analyzes crowd audio to detect panic, screaming, and chaos"""

import os
import numpy as np
import librosa
import soundfile as sf
from pydub import AudioSegment
import warnings
warnings.filterwarnings('ignore')


class AudioAnalyzer:
    """
    Analyzes audio signals to detect panic and stampede conditions
    
    Features analyzed:
    - Volume/Intensity (dB)
    - Pitch (frequency) - screams are high-pitched
    - Spectral rolloff - chaos has wide frequency range
    - Zero crossing rate - measures noisiness/chaos
    - MFCC (Mel-frequency cepstral coefficients) - audio fingerprint
    """
    
    # Panic detection thresholds
    SCREAM_FREQUENCY_THRESHOLD = 2000  # Hz - above this is scream range
    HIGH_INTENSITY_THRESHOLD = -20     # dB - loud audio
    CHAOS_SPECTRAL_ROLLOFF = 0.85      # High rolloff = wide frequency spread
    HIGH_ZCR_THRESHOLD = 0.15          # High zero crossing = noisy/chaotic
    
    def __init__(self, sample_rate=22050):
        """
        Initialize audio analyzer
        
        Args:
            sample_rate: Audio sampling rate (22050 Hz is good for speech/crowd)
        """
        self.sample_rate = sample_rate
    
    def extract_audio_from_video(self, video_path, output_audio_path=None):
        """
        Extract audio track from video file
        
        Args:
            video_path: Path to video file
            output_audio_path: Optional path to save extracted audio
        
        Returns:
            str: Path to extracted audio file, or None if no audio
        """
        try:
            # Use pydub to extract audio
            video = AudioSegment.from_file(video_path)
            
            # Check if audio exists
            if video.duration_seconds == 0:
                print("No audio track found in video")
                return None
            
            # Set output path
            if output_audio_path is None:
                base_name = os.path.splitext(video_path)[0]
                output_audio_path = f"{base_name}_audio.wav"
            
            # Export as WAV
            video.export(output_audio_path, format="wav")
            print(f"✅ Audio extracted: {output_audio_path}")
            
            return output_audio_path
        
        except Exception as e:
            print(f"⚠️ Audio extraction failed: {str(e)}")
            return None
    
    def analyze_audio_file(self, audio_path, video_duration, fps):
        """
        Analyze entire audio file and segment by frame timestamps
        
        Args:
            audio_path: Path to audio file
            video_duration: Video duration in seconds
            fps: Frames per second of video
        
        Returns:
            dict: Analysis results per frame
        """
        try:
            # Load audio
            y, sr = librosa.load(audio_path, sr=self.sample_rate, mono=True)
            
            print(f"📊 Analyzing audio: {len(y)} samples, {sr} Hz")
            
            # Calculate frame duration
            frame_duration = 1.0 / fps  # seconds per frame
            total_frames = int(video_duration * fps)
            
            frame_analyses = []
            
            for frame_idx in range(total_frames):
                # Get audio segment for this frame
                start_time = frame_idx * frame_duration
                end_time = (frame_idx + 1) * frame_duration
                
                start_sample = int(start_time * sr)
                end_sample = int(end_time * sr)
                
                # Extract segment
                segment = y[start_sample:end_sample]
                
                if len(segment) < 100:  # Too short to analyze
                    frame_analyses.append(self._get_default_analysis())
                    continue
                
                # Analyze this segment
                analysis = self.analyze_audio_segment(segment, sr)
                frame_analyses.append(analysis)
            
            return {
                'frame_analyses': frame_analyses,
                'has_audio': True,
                'total_frames': total_frames
            }
        
        except Exception as e:
            print(f"❌ Audio analysis failed: {str(e)}")
            return {
                'frame_analyses': [],
                'has_audio': False,
                'error': str(e)
            }
    
    def analyze_audio_segment(self, audio_segment, sr):
        """
        Analyze a short audio segment (corresponding to one frame)
        
        Args:
            audio_segment: Audio data (numpy array)
            sr: Sample rate
        
        Returns:
            dict: Analysis results
        """
        # 1. Calculate RMS (Root Mean Square) - Volume/Intensity
        rms = librosa.feature.rms(y=audio_segment)[0]
        avg_intensity_db = 20 * np.log10(np.mean(rms) + 1e-10)  # Convert to dB
        
        # 2. Pitch detection - Find dominant frequency
        pitches, magnitudes = librosa.piptrack(y=audio_segment, sr=sr)
        pitch_values = []
        for t in range(pitches.shape[1]):
            index = magnitudes[:, t].argmax()
            pitch = pitches[index, t]
            if pitch > 0:
                pitch_values.append(pitch)
        
        avg_pitch = np.mean(pitch_values) if pitch_values else 0
        max_pitch = np.max(pitch_values) if pitch_values else 0
        
        # 3. Spectral Rolloff - Frequency distribution (chaos indicator)
        rolloff = librosa.feature.spectral_rolloff(y=audio_segment, sr=sr)[0]
        avg_rolloff = np.mean(rolloff) / (sr / 2)  # Normalize
        
        # 4. Zero Crossing Rate - Noisiness/chaos
        zcr = librosa.feature.zero_crossing_rate(audio_segment)[0]
        avg_zcr = np.mean(zcr)
        
        # 5. Spectral Centroid - Brightness/sharpness
        centroid = librosa.feature.spectral_centroid(y=audio_segment, sr=sr)[0]
        avg_centroid = np.mean(centroid)
        
        # 6. MFCC (Mel-frequency cepstral coefficients) - Audio fingerprint
        mfcc = librosa.feature.mfcc(y=audio_segment, sr=sr, n_mfcc=13)
        mfcc_mean = np.mean(mfcc, axis=1)
        
        # Calculate panic indicators
        has_scream = max_pitch > self.SCREAM_FREQUENCY_THRESHOLD
        is_loud = avg_intensity_db > self.HIGH_INTENSITY_THRESHOLD
        is_chaotic = avg_rolloff > self.CHAOS_SPECTRAL_ROLLOFF or avg_zcr > self.HIGH_ZCR_THRESHOLD
        
        # Calculate audio panic score (0-100)
        audio_panic_score = self._calculate_audio_panic_score(
            avg_intensity_db, max_pitch, avg_rolloff, avg_zcr, avg_centroid
        )
        
        return {
            'audio_intensity': float(avg_intensity_db),
            'avg_pitch': float(avg_pitch),
            'max_pitch': float(max_pitch),
            'spectral_rolloff': float(avg_rolloff),
            'zero_crossing_rate': float(avg_zcr),
            'spectral_centroid': float(avg_centroid),
            'has_scream': bool(has_scream),
            'is_loud': bool(is_loud),
            'is_chaotic': bool(is_chaotic),
            'audio_panic_score': float(audio_panic_score)
        }
    
    def _calculate_audio_panic_score(self, intensity, pitch, rolloff, zcr, centroid):
        """
        Calculate audio panic score (0-100) based on features
        
        High panic = loud + high-pitched + chaotic + bright
        
        Args:
            intensity: Volume in dB
            pitch: Dominant frequency (Hz)
            rolloff: Spectral rolloff (normalized)
            zcr: Zero crossing rate
            centroid: Spectral centroid
        
        Returns:
            float: Panic score (0-100)
        """
        score = 0.0
        
        # Component 1: Intensity (0-25 points)
        # Loud audio indicates panic
        if intensity > self.HIGH_INTENSITY_THRESHOLD:
            score += 25
        elif intensity > (self.HIGH_INTENSITY_THRESHOLD - 10):
            ratio = (intensity - (self.HIGH_INTENSITY_THRESHOLD - 10)) / 10
            score += ratio * 25
        
        # Component 2: Pitch (0-35 points)
        # High-pitched screaming
        if pitch > self.SCREAM_FREQUENCY_THRESHOLD:
            score += 35
        elif pitch > (self.SCREAM_FREQUENCY_THRESHOLD * 0.7):
            ratio = (pitch - self.SCREAM_FREQUENCY_THRESHOLD * 0.7) / (self.SCREAM_FREQUENCY_THRESHOLD * 0.3)
            score += ratio * 35
        
        # Component 3: Spectral Chaos (0-25 points)
        # Wide frequency range + high zero crossing = chaotic audio
        chaos_score = 0
        if rolloff > self.CHAOS_SPECTRAL_ROLLOFF:
            chaos_score += 15
        if zcr > self.HIGH_ZCR_THRESHOLD:
            chaos_score += 10
        score += chaos_score
        
        # Component 4: Brightness (0-15 points)
        # Sharp, harsh sounds
        if centroid > 3000:
            score += 15
        elif centroid > 2000:
            ratio = (centroid - 2000) / 1000
            score += ratio * 15
        
        return min(score, 100.0)
    
    def _get_default_analysis(self):
        """Return default analysis for frames with no audio"""
        return {
            'audio_intensity': 0.0,
            'avg_pitch': 0.0,
            'max_pitch': 0.0,
            'spectral_rolloff': 0.0,
            'zero_crossing_rate': 0.0,
            'spectral_centroid': 0.0,
            'has_scream': False,
            'is_loud': False,
            'is_chaotic': False,
            'audio_panic_score': 0.0
        }
    
    @staticmethod
    def check_video_has_audio(video_path):
        """
        Quick check if video has audio track
        
        Args:
            video_path: Path to video file
        
        Returns:
            bool: True if audio exists
        """
        try:
            video = AudioSegment.from_file(video_path)
            return video.duration_seconds > 0
        except:
            return False