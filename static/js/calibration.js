/**
 * Camera Calibration JavaScript
 * Handles interactive point selection and homography calculation
 */

class CameraCalibration {
    constructor(config) {
        this.cameraId = config.cameraId;
        this.framePath = config.framePath;
        this.saveUrl = config.saveUrl;
        this.testUrl = config.testUrl;

        this.points = config.existingPoints || [];
        this.testMode = false;
        this.maxPoints = 10; // Can add up to 10 reference points

        this.initElements();
        this.initEventListeners();
        this.renderPoints();
        this.updateUI();
    }

    initElements() {
        this.image = document.getElementById('calibrationImage');
        this.imageContainer = document.getElementById('imageContainer');
        this.overlay = document.getElementById('pointsOverlay');
        this.pointsList = document.getElementById('pointsList');
        this.calculateBtn = document.getElementById('calculateHomography');
        this.testModeBtn = document.getElementById('testMode');
        this.clearBtn = document.getElementById('clearPoints');
        this.testIndicator = document.getElementById('testModeIndicator');
        this.resultDiv = document.getElementById('calibrationResult');
    }

    initEventListeners() {
        // FIX: Listen on the CONTAINER, not the image
        // This ensures clicks register even if the overlay is on top
        this.imageContainer.addEventListener('click', (e) => this.handleImageClick(e));

        this.calculateBtn.addEventListener('click', () => this.calculateHomography());
        this.testModeBtn.addEventListener('click', () => this.toggleTestMode());
        this.clearBtn.addEventListener('click', () => this.clearPoints());
        this.image.addEventListener('load', () => this.updateOverlaySize());
        window.addEventListener('resize', () => this.updateOverlaySize());
    }
    updateOverlaySize() {
        const rect = this.image.getBoundingClientRect();
        this.overlay.setAttribute('width', this.image.width);
        this.overlay.setAttribute('height', this.image.height);
    }

    handleImageClick(e) {
        // Ignore clicks on buttons or existing reference points
        if (e.target.tagName === 'BUTTON' || e.target.tagName === 'circle') return;

        if (this.testMode) {
            this.testPoint(e);
            return;
        }

        if (this.points.length >= this.maxPoints) {
            alert(`Maximum ${this.maxPoints} reference points allowed`);
            return;
        }

        // Get click coordinates relative to image
        const rect = this.image.getBoundingClientRect();

        // Safety check: prevent division by zero if image hidden
        if (rect.width === 0) return;

        const scaleX = this.image.naturalWidth / rect.width;
        const scaleY = this.image.naturalHeight / rect.height;

        const x = Math.round((e.clientX - rect.left) * scaleX);
        const y = Math.round((e.clientY - rect.top) * scaleY);

        // Add new point
        this.points.push({
            id: Date.now(),
            image_x: x,
            image_y: y,
            real_lat: '',
            real_lng: ''
        });

        this.renderPoints();
        this.updateUI();
    }

    renderPoints() {
        // Clear overlay
        this.overlay.innerHTML = '';

        // Render each point
        const rect = this.image.getBoundingClientRect();
        const scaleX = rect.width / this.image.naturalWidth;
        const scaleY = rect.height / this.image.naturalHeight;

        this.points.forEach((point, index) => {
            const x = point.image_x * scaleX;
            const y = point.image_y * scaleY;

            // Draw circle
            const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
            circle.setAttribute('cx', x);
            circle.setAttribute('cy', y);
            circle.setAttribute('r', 8);
            circle.classList.add('reference-point');
            this.overlay.appendChild(circle);

            // Draw label
            const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
            text.setAttribute('x', x);
            text.setAttribute('y', y + 5);
            text.classList.add('point-label');
            text.textContent = index + 1;
            this.overlay.appendChild(text);
        });

        // Render form inputs
        this.renderPointForms();
    }

    renderPointForms() {
        this.pointsList.innerHTML = '';

        this.points.forEach((point, index) => {
            const isComplete = point.real_lat && point.real_lng;

            const card = document.createElement('div');
            card.className = `point-card ${isComplete ? 'complete' : ''}`;
            card.innerHTML = `
                <div class="d-flex justify-content-between align-items-center mb-2">
                    <strong>Point ${index + 1}</strong>
                    <button class="btn btn-sm btn-danger btn-remove-point" onclick="calibration.removePoint(${point.id})">
                        ✕
                    </button>
                </div>
                <div class="mb-1">
                    <small class="text-muted">Image: (${point.image_x}, ${point.image_y})</small>
                </div>
                <div class="mb-2">
                    <label class="form-label">Latitude:</label>
                    <input type="number"
                            step="0.000001"
                            class="form-control form-control-sm"
                            value="${point.real_lat}"
                           onchange="calibration.updatePointGPS(${point.id}, 'lat', this.value)"
                           placeholder="35.671600">
                </div>
                <div>
                    <label class="form-label">Longitude:</label>
                    <input type="number"
                            step="0.000001"
                            class="form-control form-control-sm"
                            value="${point.real_lng}"
                           onchange="calibration.updatePointGPS(${point.id}, 'lng', this.value)"
                           placeholder="139.703100">
                </div>
            `;

            this.pointsList.appendChild(card);
        });
    }

    updatePointGPS(id, field, value) {
        const point = this.points.find(p => p.id === id);
        if (point) {
            if (field === 'lat') {
                point.real_lat = parseFloat(value) || '';
            } else {
                point.real_lng = parseFloat(value) || '';
            }
            this.renderPoints();
            this.updateUI();
        }
    }

    removePoint(id) {
        this.points = this.points.filter(p => p.id !== id);
        this.renderPoints();
        this.updateUI();
    }

    updateUI() {
        // Enable calculate button if we have at least 4 complete points
        const completePoints = this.points.filter(p => p.real_lat && p.real_lng);
        this.calculateBtn.disabled = completePoints.length < 4;

        if (completePoints.length < 4) {
            this.calculateBtn.textContent = `📐 Calculate Homography (${completePoints.length}/4 points)`;
        } else {
            this.calculateBtn.textContent = `📐 Calculate Homography (${completePoints.length} points ready)`;
        }
    }

    async calculateHomography() {
        // Get complete points only
        const completePoints = this.points.filter(p => p.real_lat && p.real_lng);

        if (completePoints.length < 4) {
            alert('At least 4 complete reference points required');
            return;
        }

        this.calculateBtn.disabled = true;
        this.calculateBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Calculating...';

        try {
            const response = await fetch(this.saveUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCSRFToken()
                },
                body: JSON.stringify({
                    reference_points: completePoints,
                    frame_path: this.framePath
                })
            });

            const data = await response.json();

            if (data.success) {
                this.resultDiv.innerHTML = `
                    <div class="alert alert-success">
                        <h6>✅ Calibration Successful!</h6>
                        <p class="mb-0">
                            Camera calibrated with ${completePoints.length} reference points.<br>
                            <small>Date: ${data.calibration_date}</small>
                        </p>
                    </div>
                `;
                this.resultDiv.style.display = 'block';

                // Enable test mode
                this.testModeBtn.disabled = false;
            } else {
                this.resultDiv.innerHTML = `
                    <div class="alert alert-danger">
                        <h6>❌ Calibration Failed</h6>
                        <p class="mb-0">${data.error}</p>
                    </div>
                `;
                this.resultDiv.style.display = 'block';
            }
        } catch (error) {
            this.resultDiv.innerHTML = `
                <div class="alert alert-danger">
                    <h6>❌ Error</h6>
                    <p class="mb-0">${error.message}</p>
                </div>
            `;
            this.resultDiv.style.display = 'block';
        } finally {
            this.calculateBtn.disabled = false;
            this.calculateBtn.textContent = '📐 Calculate Homography';
        }
    }

    toggleTestMode() {
        this.testMode = !this.testMode;

        if (this.testMode) {
            this.testModeBtn.classList.remove('btn-info');
            this.testModeBtn.classList.add('btn-success');
            this.testModeBtn.textContent = '✅ Exit Test Mode';
            this.testIndicator.style.display = 'inline-block';
            this.image.style.cursor = 'help';
        } else {
            this.testModeBtn.classList.remove('btn-success');
            this.testModeBtn.classList.add('btn-info');
            this.testModeBtn.textContent = '🧪 Enter Test Mode';
            this.testIndicator.style.display = 'none';
            this.image.style.cursor = 'crosshair';
        }
    }

    async testPoint(e) {
        const rect = this.image.getBoundingClientRect();
        const scaleX = this.image.naturalWidth / rect.width;
        const scaleY = this.image.naturalHeight / rect.height;

        const x = Math.round((e.clientX - rect.left) * scaleX);
        const y = Math.round((e.clientY - rect.top) * scaleY);

        try {
            const response = await fetch(`${this.testUrl}?x=${x}&y=${y}`);
            const data = await response.json();

            if (data.success) {
                // FIX: Use pageX/pageY instead of clientX/clientY
                this.showTestResult(e.pageX, e.pageY, data);
            }
        } catch (error) {
            console.error('Test failed:', error);
        }
    }

    showTestResult(pageX, pageY, data) {
        // Remove any existing test result
        const existing = document.querySelector('.test-result');
        if (existing) existing.remove();

        // Create new result tooltip
        const tooltip = document.createElement('div');
        tooltip.className = 'test-result';

        // FIX: Position relative to the document (accounts for scroll)
        // Add an offset (+15px) so it doesn't appear under the mouse cursor
        tooltip.style.left = (pageX + 15) + 'px';
        tooltip.style.top = (pageY + 15) + 'px';

        tooltip.innerHTML = `
            <strong>Pixel:</strong> (${data.pixel.x}, ${data.pixel.y})<br>
            <strong>GPS:</strong> ${data.gps.lat.toFixed(6)}, ${data.gps.lng.toFixed(6)}<br>
            <strong>Scale:</strong> ${(data.pixel_to_meter_ratio * 1000).toFixed(1)} mm/pixel
        `;

        document.body.appendChild(tooltip);

        // Remove after 4 seconds
        setTimeout(() => tooltip.remove(), 4000);
    }

    clearPoints() {
        if (confirm('Clear all reference points?')) {
            this.points = [];
            this.renderPoints();
            this.updateUI();
            this.resultDiv.style.display = 'none';
        }
    }

    getCSRFToken() {
        return document.querySelector('[name=csrfmiddlewaretoken]')?.value ||
            document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || '';
    }
}


