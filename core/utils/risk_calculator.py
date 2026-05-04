"""Risk Score Calculator
Calculates danger level based on crowd density, velocity, panic, and AUDIO"""

import math


class RiskCalculator:
    """Calculates risk scores based on crowd density, velocity, panic, and audio"""
    
    DEFAULT_VENUE_AREA = 1000
    
    # Density thresholds (people per square meter)
    DENSITY_THRESHOLDS = {
        'SAFE': 0.5,
        'CAUTION': 1.5,
        'DANGER': 2.5,
        'CRITICAL': 3.0
    }
    
    # Velocity thresholds (meters per second)
    VELOCITY_THRESHOLDS = {
        'SAFE': 0.5,
        'CAUTION': 2.0,
        'DANGER': 4.0,
        'CRITICAL': 6.0
    }
    
    @staticmethod
    def calculate_density(crowd_count, area_sqm=None):
        """Calculate crowd density (people per square meter)"""
        if area_sqm is None or area_sqm <= 0:
            area_sqm = RiskCalculator.DEFAULT_VENUE_AREA
        return crowd_count / area_sqm
    
    @staticmethod
    def calculate_risk_score(crowd_count, area_sqm=None, velocity=0.0,
                             panic_score=0.0, audio_panic_score=0.0):
        """
        Calculate comprehensive risk score (0-100)
        
        NEW: Now includes audio panic factor
        
        Weighting:
        - Density: 40% (most important base indicator)
        - Velocity: 25% (movement speed)
        - Visual Panic: 15% (optical flow chaos)
        - Audio Panic: 20% (screaming, chaos sounds)
        
        Args:
            crowd_count: Number of people detected
            area_sqm: Area in square meters
            velocity: Average velocity (m/s)
            panic_score: Visual panic score (0-100)
            audio_panic_score: Audio panic score (0-100)
        
        Returns:
            float: Risk score (0-100)
        """
        density = RiskCalculator.calculate_density(crowd_count, area_sqm)
        
        # Base score from density (0-40 points)
        if density < RiskCalculator.DENSITY_THRESHOLDS['SAFE']:
            density_score = (density / RiskCalculator.DENSITY_THRESHOLDS['SAFE']) * 10
        elif density < RiskCalculator.DENSITY_THRESHOLDS['CAUTION']:
            ratio = (density - RiskCalculator.DENSITY_THRESHOLDS['SAFE']) / \
                    (RiskCalculator.DENSITY_THRESHOLDS['CAUTION'] -
                      RiskCalculator.DENSITY_THRESHOLDS['SAFE'])
            density_score = 10 + (ratio * 10)
        elif density < RiskCalculator.DENSITY_THRESHOLDS['DANGER']:
            ratio = (density - RiskCalculator.DENSITY_THRESHOLDS['CAUTION']) / \
                    (RiskCalculator.DENSITY_THRESHOLDS['DANGER'] -
                      RiskCalculator.DENSITY_THRESHOLDS['CAUTION'])
            density_score = 20 + (ratio * 10)
        elif density < RiskCalculator.DENSITY_THRESHOLDS['CRITICAL']:
            ratio = (density - RiskCalculator.DENSITY_THRESHOLDS['DANGER']) / \
                    (RiskCalculator.DENSITY_THRESHOLDS['CRITICAL'] -
                      RiskCalculator.DENSITY_THRESHOLDS['DANGER'])
            density_score = 30 + (ratio * 10)
        else:
            density_score = min(40 + (density - RiskCalculator.DENSITY_THRESHOLDS['CRITICAL']) * 2, 40)
        
        # Velocity score (0-25 points)
        if velocity < RiskCalculator.VELOCITY_THRESHOLDS['SAFE']:
            velocity_score = 0
        elif velocity < RiskCalculator.VELOCITY_THRESHOLDS['CAUTION']:
            ratio = (velocity - RiskCalculator.VELOCITY_THRESHOLDS['SAFE']) / \
                    (RiskCalculator.VELOCITY_THRESHOLDS['CAUTION'] -
                      RiskCalculator.VELOCITY_THRESHOLDS['SAFE'])
            velocity_score = ratio * 8
        elif velocity < RiskCalculator.VELOCITY_THRESHOLDS['DANGER']:
            ratio = (velocity - RiskCalculator.VELOCITY_THRESHOLDS['CAUTION']) / \
                    (RiskCalculator.VELOCITY_THRESHOLDS['DANGER'] -
                      RiskCalculator.VELOCITY_THRESHOLDS['CAUTION'])
            velocity_score = 8 + (ratio * 10)
        else:
            velocity_score = min(18 + (velocity - RiskCalculator.VELOCITY_THRESHOLDS['DANGER']), 25)
        
        # Visual panic score contribution (0-15 points)
        panic_contribution = (panic_score / 100) * 15
        
        # NEW: Audio panic score contribution (0-20 points)
        audio_contribution = (audio_panic_score / 100) * 20
        
        # Total score
        total_score = density_score + velocity_score + panic_contribution + audio_contribution
        
        # CRITICAL MULTIPLIER: Multi-modal stampede detection
        # If ALL indicators show danger, boost significantly
        if density > 2.5 and velocity > 4.0 and panic_score > 60 and audio_panic_score > 70:
            total_score = min(total_score * 1.5, 100)  # Boost by 50%
            print(f"⚠️ MULTI-MODAL STAMPEDE: All indicators critical!")
        
        return round(min(total_score, 100), 2)
    
    @staticmethod
    def get_risk_level(risk_score):
        """Get risk level category from score"""
        if risk_score < 20:
            return 'SAFE'
        elif risk_score < 50:
            return 'CAUTION'
        elif risk_score < 80:
            return 'DANGER'
        else:
            return 'CRITICAL'
    
    @staticmethod
    def get_risk_color(risk_level):
        """Get color code for risk level"""
        colors = {
            'SAFE': 'success',
            'CAUTION': 'warning',
            'DANGER': 'orange',
            'CRITICAL': 'danger'
        }
        return colors.get(risk_level, 'secondary')
    
    @staticmethod
    def get_risk_message(risk_level):
        """Get human-readable message for risk level"""
        messages = {
            'SAFE': 'Crowd density is within safe limits. Normal operations.',
            'CAUTION': 'Crowd density is elevated. Monitor closely.',
            'DANGER': 'High crowd density detected. Take preventive action.',
            'CRITICAL': 'CRITICAL: Dangerous crowd levels! Immediate intervention required!'
        }
        return messages.get(risk_level, 'Unknown risk level')
    
    @staticmethod
    def calculate_frame_risk(crowd_count, venue_capacity=None, velocity=0.0,
                             panic_score=0.0, audio_panic_score=0.0):
        """
        Calculate comprehensive risk data for a frame
        
        NEW: Includes audio panic factor
        
        Args:
            crowd_count: Number of people detected
            venue_capacity: Maximum safe capacity
            velocity: Average velocity (m/s)
            panic_score: Visual panic score (0-100)
            audio_panic_score: Audio panic score (0-100)
        
        Returns:
            dict: Complete risk assessment
        """
        area_sqm = None
        if venue_capacity:
            area_sqm = venue_capacity * 2
        
        density = RiskCalculator.calculate_density(crowd_count, area_sqm)
        risk_score = RiskCalculator.calculate_risk_score(
            crowd_count, area_sqm, velocity, panic_score, audio_panic_score
        )
        risk_level = RiskCalculator.get_risk_level(risk_score)
        
        return {
            'crowd_count': crowd_count,
            'density': round(density, 3),
            'velocity': velocity,
            'panic_score': panic_score,
            'audio_panic_score': audio_panic_score,
            'risk_score': risk_score,
            'risk_level': risk_level,
            'risk_color': RiskCalculator.get_risk_color(risk_level),
            'risk_message': RiskCalculator.get_risk_message(risk_level)
        }
    
    @staticmethod
    def check_stampede_condition(density, velocity, panic_score, audio_panic_score=0):
        """
        Check if stampede conditions are present (multi-modal)
        
        NEW: Includes audio analysis
        
        STAMPEDE = High Density + High Velocity + High Panic + (Screaming Audio)
        
        Returns:
            bool: True if stampede detected
        """
        # Condition 1: Critical density + dangerous velocity
        if density > 2.5 and velocity > 4.0:
            return True
        
        # Condition 2: Very high visual panic score
        if panic_score > 80:
            return True
        
        # Condition 3: Very high audio panic (screaming)
        if audio_panic_score > 85:
            return True
        
        # Condition 4: Multi-modal confirmation (moderate all, high audio)
        if density > 2.0 and velocity > 3.0 and audio_panic_score > 70:
            return True
        
        # Condition 5: Moderate density + extreme velocity + screaming
        if density > 2.0 and velocity > 6.0 and audio_panic_score > 60:
            return True
        
        return False
