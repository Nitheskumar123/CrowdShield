// Map initialization
let map;
let markers = {};
let polygons = {};
let heatmapLayer;

function initMap(centerLat, centerLng, zoomLevel, cameraData, heatmapData) {
    // 1. Check if center is valid, otherwise use first camera
    if (centerLat === 0 && cameraData.length > 0) {
        centerLat = cameraData[0].latitude;
        centerLng = cameraData[0].longitude;
    }

    // 2. Initialize Leaflet map
    map = L.map('map').setView([centerLat, centerLng], zoomLevel);

    // Add OpenStreetMap tiles
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
        maxZoom: 19
    }).addTo(map);

    // 3. Add camera markers and coverage polygons
    cameraData.forEach(camera => {
        addCameraMarker(camera);
        addCoveragePolygon(camera);
    });

    // Add heatmap layer
    if (heatmapData && heatmapData.length > 0) {
        addHeatmapLayer(heatmapData);
    }

    // 4. FORCE FOCUS: If there is only one camera, snap the view to it
    if (cameraData.length === 1) {
        map.flyTo([cameraData[0].latitude, cameraData[0].longitude], 18);
    }

    console.log(`Map initialized with ${cameraData.length} cameras and ${heatmapData.length} heatmap points`);
}

function addCameraMarker(camera) {
    // Check for latitude and longitude - must match the property names from JSON
    if (camera.latitude === undefined || camera.longitude === undefined) {
        console.warn(`Camera ${camera.name} is missing coordinate data (lat: ${camera.latitude}, lng: ${camera.longitude})`);
        return;
    }

    if (camera.latitude === 0 && camera.longitude === 0) {
        console.warn(`Camera ${camera.name} has zero coordinates - likely not saved in admin`);
        return;
    }

    const color = getRiskColor(camera.risk_level);

    // Create custom marker icon
    const icon = L.divIcon({
        className: 'custom-marker',
        html: `
            <div class="marker-pin ${camera.risk_level.toLowerCase()}" style="background-color: ${color};">
                <div class="marker-icon">📹</div>
            </div>
        `,
        iconSize: [40, 40],
        iconAnchor: [20, 40],
        popupAnchor: [0, -40]
    });

    // Create marker using decimal latitude/longitude
    const marker = L.marker([camera.latitude, camera.longitude], {
        icon: icon,
        title: camera.name
    }).addTo(map);

    // Create popup
    const popupContent = createPopupContent(camera);
    marker.bindPopup(popupContent);

    markers[camera.id] = marker;

    marker.on('click', function () {
        console.log(`Clicked camera: ${camera.name} at (${camera.latitude}, ${camera.longitude})`);
    });
}

function addCoveragePolygon(camera) {
    if (!camera.coverage_polygon || camera.coverage_polygon.length === 0) {
        return;
    }

    const color = getRiskColor(camera.risk_level);
    const opacity = camera.has_data ? 0.3 : 0.1;

    // Create polygon for camera coverage area
    const polygon = L.polygon(camera.coverage_polygon, {
        color: color,
        fillColor: color,
        fillOpacity: opacity,
        weight: 2,
        opacity: 0.6
    }).addTo(map);

    // Add tooltip showing camera info
    polygon.bindTooltip(`${camera.name}<br>Coverage: ${camera.coverage_radius}m<br>FOV: ${camera.viewing_angle}°`, {
        permanent: false,
        direction: 'center'
    });

    polygons[camera.id] = polygon;
}

function addHeatmapLayer(heatmapData) {
    // Create circle markers for heatmap points
    heatmapData.forEach(point => {
        const intensity = point.intensity || 0.5;
        // Much smaller radius for professional appearance
        const radius = 2 + (intensity * 4);
        const color = getHeatmapColor(intensity);

        L.circle([point.lat, point.lng], {
            color: color,
            fillColor: color,
            fillOpacity: 0.1,  // Very transparent for professional density overlay
            radius: radius,
            weight: 0  // No border
        }).addTo(map);
    });
}

function getHeatmapColor(intensity) {
    // Gradient from green (low) to red (high)
    if (intensity < 0.25) return '#00ff0';  // Green
    if (intensity < 0.5) return '#ffff00';   // Yellow
    if (intensity < 0.75) return '#ff8800';  // Orange
    return '#ff0000';  // Red
}

function createPopupContent(camera) {
    const riskBadgeClass = camera.risk_level.toLowerCase();
    const hasData = camera.has_data;

    let content = `
        <div class="popup-content">
            <div class="popup-header">
                📹 ${camera.name}
            </div>
            <div class="popup-info">
                <strong>Location:</strong> ${camera.location}
            </div>
            <div class="popup-info">
                <strong>Coverage:</strong> ${camera.coverage_radius}m radius
            </div>
            <div class="popup-info">
                <strong>View:</strong> ${camera.viewing_angle}° facing ${getDirectionName(camera.viewing_direction)}
            </div>
    `;

    if (hasData) {
        content += `
            <div class="popup-info">
                <strong>Risk Level:</strong>
                <span class="popup-badge ${riskBadgeClass}">${camera.risk_level}</span>
            </div>
            <div class="popup-info">
                <strong>Crowd Count:</strong> ${camera.crowd_count} people
            </div>
            <div class="popup-info" style="margin-top: 10px;">
                <a href="/video/${camera.video_id}/" class="btn btn-sm btn-primary" style="color: white; text-decoration: none; padding: 5px 10px; border-radius: 4px; display: inline-block;">
                    View Details →
                </a>
            </div>
        `;
    } else {
        content += `
            <div class="popup-info">
                <em style="color: #6c757d;">No data available yet</em>
            </div>
        `;
    }

    content += `</div>`;
    return content;
}
//

function getDirectionName(degrees) {
    const directions = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
    const index = Math.round(degrees / 45) % 8;
    return directions[index];
}

function getRiskColor(riskLevel) {
    const colors = {
        'SAFE': '#28a745',
        'CAUTION': '#ffc107',
        'DANGER': 'orange',
        'CRITICAL': '#dc3545',
        'UNKNOWN': '#6c757d'
    };
    return colors[riskLevel] || colors['UNKNOWN'];
}

function updateCameraMarker(cameraId) {
    fetch(`/api/camera/${cameraId}/`)
        .then(response => response.json())
        .then(camera => {
            // Remove old marker and polygon
            if (markers[cameraId]) {
                map.removeLayer(markers[cameraId]);
            }
            if (polygons[cameraId]) {
                map.removeLayer(polygons[cameraId]);
            }

            // Add updated marker and polygon
            addCameraMarker(camera);
            addCoveragePolygon(camera);

            // Update heatmap
            if (camera.heatmap_data && camera.heatmap_data.length > 0) {
                addHeatmapLayer(camera.heatmap_data);
            }

            console.log(`Updated camera ${cameraId}`);
        })
        .catch(error => {
            console.error('Error updating camera:', error);
        });
}

function refreshAllMarkers() {
    Object.keys(markers).forEach(cameraId => {
        updateCameraMarker(parseInt(cameraId));
    });
}

// Toggle coverage polygons
function toggleCoverageAreas() {
    Object.values(polygons).forEach(polygon => {
        if (map.hasLayer(polygon)) {
            map.removeLayer(polygon);
        } else {
            polygon.addTo(map);
        }
    });
}

// Auto-refresh every 30 seconds
setInterval(refreshAllMarkers, 30000);

console.log('Enhanced map.js loaded successfully');
