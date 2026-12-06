/* =========================================================
   AI-FEATURED ROUTING — DEDICATED JAVASCRIPT
   Phase F: Areas + Disasters + Impact Assessment + Resource Estimation
   ========================================================= */

(function () {
    'use strict';

    // ---------------------------------------------------------
    // 1. CONFIGURATION
    // ---------------------------------------------------------
    const SHIVAMOGGA_CENTER = [13.93157, 75.56791];
    const INITIAL_ZOOM = 15;
    const MIN_ZOOM = 11;
    const MAX_ZOOM = 19;
    const API_BASE = 'http://127.0.0.1:8000/api/v1/ai-routing';

    // Areas
    let savedAreas = [];
    let pendingAreaPolygon = null;
    let pendingAreaLayer = null;

    // Disasters
    let savedDisasters = [];
    let pendingDisasterPolygon = null;
    let pendingDisasterLayer = null;

    // Layer groups
    let drawnAreas = null;
    let drawnDisasters = null;
    let drawControl = null;

    let activeDrawMode = null;

    // --- Step 4: resource placement state ---
    let resourcePlacementMode = null;   // 'hospital' | 'shelter' | null
    let resourceTempMarker = null;      // L.Marker instance
    let resourcePlacementCoords = null; // { lat, lng } or null

    // ---------------------------------------------------------
    // 2. DOM REFERENCES
    // ---------------------------------------------------------
    const dom = {
        areaName: document.getElementById('areaName'),
        totalHouses: document.getElementById('totalHouses'),
        totalPopulation: document.getElementById('totalPopulation'),
        dataSource: document.getElementById('dataSource'),
        lastUpdated: document.getElementById('lastUpdated'),
        saveBtn: document.getElementById('saveAreaBtn'),
        clearBtn: document.getElementById('clearFormBtn'),
        formMessage: document.getElementById('formMessage'),
        areaList: document.getElementById('areaList')
    };

    // ---------------------------------------------------------
    // 3. MAP INITIALIZATION
    // ---------------------------------------------------------
    function initMap() {
        window.aiMap = L.map('aiMap', {
            center: SHIVAMOGGA_CENTER,
            zoom: INITIAL_ZOOM,
            minZoom: MIN_ZOOM,
            maxZoom: MAX_ZOOM,
            zoomControl: true,
            maxBoundsViscosity: 0.8,
            maxBounds: [
                [13.80, 75.35],
                [14.10, 75.80]
            ]
        });

        L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors, HOT',
            maxZoom: MAX_ZOOM
        }).addTo(window.aiMap);

        drawnAreas = new L.FeatureGroup();
        drawnDisasters = new L.FeatureGroup();
        window.aiMap.addLayer(drawnAreas);
        window.aiMap.addLayer(drawnDisasters);

        drawControl = new L.Control.Draw({
            position: 'topleft',
            draw: false,
            edit: {
                featureGroup: drawnAreas,
                remove: true
            }
        });
        window.aiMap.addControl(drawControl);

        window.aiMap.on(L.Draw.Event.CREATED, handlePolygonCreated);
        window.aiMap.on(L.Draw.Event.DELETED, handlePolygonsDeleted);
        window.aiMap.on(L.Draw.Event.EDITED, handlePolygonsEdited);

        buildFloatingDisasterPanel();

        // Step 4: resource placement click handler
        injectPulseStyle();

        // Listen directly on the map container (not through Leaflet's event system)
        // so clicks are captured even inside polygons or when drawing tools are active.
        window.aiMap.getContainer().addEventListener('click', function (e) {
            if (!resourcePlacementMode) return;

            // Compute the map coordinate from the click
            const rect = window.aiMap.getContainer().getBoundingClientRect();
            const x = e.clientX - rect.left;
            const y = e.clientY - rect.top;
            const latlng = window.aiMap.containerPointToLatLng([x, y]);

            // Construct a synthetic event object matching Leaflet's click event
            handleResourcePlacementClick({ latlng });
        });
    }

    // ---------------------------------------------------------
    // 4. FLOATING DISASTER PANEL
    // ---------------------------------------------------------
    function buildFloatingDisasterPanel() {
        const panel = document.createElement('div');
        panel.id = 'disasterFloatingPanel';
        panel.style.cssText = `
            position: absolute;
            top: 80px;
            right: 16px;
            width: 300px;
            max-height: calc(100vh - 180px);
            overflow-y: auto;
            background: #0f172a;
            color: #ffffff;
            border-radius: 10px;
            box-shadow: 0 6px 20px rgba(0,0,0,0.35);
            padding: 16px;
            font-family: 'Inter', sans-serif;
            font-size: 12.5px;
            z-index: 600;
            border: 1px solid #334155;
        `;

        panel.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; border-bottom:1px solid #334155; padding-bottom:8px;">
                <div style="font-weight:700; font-size:13px; color:#f87171;">
                    <i class="fa-solid fa-triangle-exclamation"></i> Disaster Incidents
                </div>
                <button id="toggleDisasterPanel" style="background:none; border:none; color:#94a3b8; cursor:pointer; font-size:14px;" title="Collapse">
                    <i class="fa-solid fa-chevron-up"></i>
                </button>
            </div>

            <div id="disasterPanelBody">
                <p style="color:#94a3b8; font-size:11px; margin-bottom:10px; line-height:1.4;">
                    Click "Draw Disaster" to place a red polygon on the map. Fill details, then save.
                </p>

                <button id="btnDrawDisaster" style="width:100%; padding:9px; background:#dc2626; color:#fff; border:none; border-radius:6px; font-size:12.5px; font-weight:600; cursor:pointer; margin-bottom:12px; display:flex; align-items:center; justify-content:center; gap:6px;">
                    <i class="fa-solid fa-draw-polygon"></i> Draw Disaster Polygon
                </button>

                <div id="disasterDrawStatus" style="font-size:11.5px; color:#fbbf24; margin-bottom:10px; display:none;"></div>

                <div style="display:flex; flex-direction:column; gap:9px;">
                    <div>
                        <label style="font-size:11px; color:#cbd5e1; font-weight:600;">Incident Name *</label>
                        <input type="text" id="disasterName" placeholder="e.g. Sagar Landslide 2026" style="width:100%; padding:7px; border-radius:5px; border:1px solid #475569; background:#1e293b; color:#fff; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>

                    <div>
                        <label style="font-size:11px; color:#cbd5e1; font-weight:600;">Disaster Type *</label>
                        <select id="disasterType" style="width:100%; padding:7px; border-radius:5px; border:1px solid #475569; background:#1e293b; color:#fff; margin-top:3px; font-size:12px; box-sizing:border-box;">
                            <option value="LANDSLIDE">LANDSLIDE</option>
                            <option value="EARTHQUAKE">EARTHQUAKE</option>
                        </select>
                    </div>

                    <div id="severityRow">
                        <label style="font-size:11px; color:#cbd5e1; font-weight:600;">Severity</label>
                        <select id="disasterSeverity" style="width:100%; padding:7px; border-radius:5px; border:1px solid #475569; background:#1e293b; color:#fff; margin-top:3px; font-size:12px; box-sizing:border-box;">
                            <option value="">-- Select --</option>
                            <option value="LOW">LOW</option>
                            <option value="MEDIUM">MEDIUM</option>
                            <option value="HIGH">HIGH</option>
                            <option value="CRITICAL">CRITICAL</option>
                        </select>
                    </div>

                    <div id="magnitudeRow" style="display:none;">
                        <label style="font-size:11px; color:#cbd5e1; font-weight:600;">Magnitude (0–10)</label>
                        <input type="number" id="disasterMagnitude" min="0" max="10" step="0.1" placeholder="e.g. 6.5" style="width:100%; padding:7px; border-radius:5px; border:1px solid #475569; background:#1e293b; color:#fff; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>

                    <div>
                        <label style="font-size:11px; color:#cbd5e1; font-weight:600;">Description</label>
                        <textarea id="disasterDescription" rows="2" placeholder="Optional description" style="width:100%; padding:7px; border-radius:5px; border:1px solid #475569; background:#1e293b; color:#fff; margin-top:3px; font-size:12px; box-sizing:border-box; resize:vertical;"></textarea>
                    </div>

                    <div>
                        <label style="font-size:11px; color:#cbd5e1; font-weight:600;">Authority Remarks</label>
                        <input type="text" id="disasterRemarks" placeholder="Optional" style="width:100%; padding:7px; border-radius:5px; border:1px solid #475569; background:#1e293b; color:#fff; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>

                    <button id="btnSaveDisaster" style="width:100%; padding:9px; background:#10b981; color:#fff; border:none; border-radius:6px; font-size:12.5px; font-weight:600; cursor:pointer; margin-top:4px; display:none;">
                        <i class="fa-solid fa-save"></i> Save Disaster
                    </button>

                    <div id="disasterFormMessage" style="font-size:11.5px; margin-top:6px; display:none;"></div>
                </div>

                <div style="margin-top:16px; border-top:1px solid #334155; padding-top:12px;">
                    <div style="font-weight:700; font-size:12px; color:#f87171; margin-bottom:8px;">
                        <i class="fa-solid fa-list"></i> Saved Disasters
                    </div>
                    <div id="disasterList" style="display:flex; flex-direction:column; gap:8px;">
                        <p style="font-size:11px; color:#64748b; text-align:center; font-style:italic; padding:6px;">No disasters saved yet.</p>
                    </div>
                </div>
            </div>
        `;

        document.querySelector('.ai-map-container').appendChild(panel);

        document.getElementById('btnDrawDisaster').addEventListener('click', () => startDisasterDrawing());
        document.getElementById('btnSaveDisaster').addEventListener('click', () => handleSaveDisaster());
        document.getElementById('disasterType').addEventListener('change', (e) => {
            const isEq = e.target.value === 'EARTHQUAKE';
            document.getElementById('severityRow').style.display = isEq ? 'none' : 'block';
            document.getElementById('magnitudeRow').style.display = isEq ? 'block' : 'none';
        });
        document.getElementById('toggleDisasterPanel').addEventListener('click', () => {
            const body = document.getElementById('disasterPanelBody');
            const icon = document.querySelector('#toggleDisasterPanel i');
            if (body.style.display === 'none') {
                body.style.display = 'block';
                icon.className = 'fa-solid fa-chevron-up';
            } else {
                body.style.display = 'none';
                icon.className = 'fa-solid fa-chevron-down';
            }
        });
    }

    // ---------------------------------------------------------
    // 5. DISASTER DRAWING MODE
    // ---------------------------------------------------------
    function startDisasterDrawing() {
        activeDrawMode = 'disaster';
        if (pendingDisasterLayer) {
            drawnDisasters.removeLayer(pendingDisasterLayer);
            pendingDisasterLayer = null;
            pendingDisasterPolygon = null;
        }
        const drawHandler = new L.Draw.Polygon(window.aiMap, {
            allowIntersection: false,
            drawError: { color: '#ef4444', message: '<strong>Invalid polygon:</strong> Edges must not cross.' },
            shapeOptions: { color: '#dc2626', weight: 2, fillColor: '#dc2626', fillOpacity: 0.2 },
            showArea: true,
            metric: true
        });
        drawHandler.enable();
        const status = document.getElementById('disasterDrawStatus');
        status.style.display = 'block';
        status.innerHTML = '<i class="fa-solid fa-pen"></i> Draw the polygon on the map — click each vertex, then double-click to finish.';
    }

    function handleDisasterPolygonCreated(layer) {
        pendingDisasterLayer = layer;
        pendingDisasterPolygon = layer.toGeoJSON().geometry;
        pendingDisasterLayer._aiDisasterPending = true;
        layer.setStyle({ color: '#dc2626', weight: 2, dashArray: '5, 5', fillColor: '#dc2626', fillOpacity: 0.2 });
        drawnDisasters.addLayer(layer);
        document.getElementById('btnSaveDisaster').style.display = 'block';
        document.getElementById('disasterDrawStatus').style.display = 'none';
        document.getElementById('disasterName').focus();
        showDisasterMessage('Polygon drawn. Fill in the disaster details above, then click "Save Disaster".', 'success');
    }

    // ---------------------------------------------------------
    // 6. SAVE DISASTER
    // ---------------------------------------------------------
    async function handleSaveDisaster() {
        if (!pendingDisasterPolygon) {
            showDisasterMessage('Draw a disaster polygon first.', 'error');
            return;
        }
        const name = document.getElementById('disasterName').value.trim();
        const type = document.getElementById('disasterType').value;
        const severity = document.getElementById('disasterSeverity').value || null;
        const magnitudeRaw = document.getElementById('disasterMagnitude').value;
        const description = document.getElementById('disasterDescription').value.trim() || null;
        const remarks = document.getElementById('disasterRemarks').value.trim() || null;

        if (!name) {
            showDisasterMessage('Please enter the incident name.', 'error');
            document.getElementById('disasterName').focus();
            return;
        }
        let magnitude = null;
        if (type === 'EARTHQUAKE' && magnitudeRaw) {
            magnitude = parseFloat(magnitudeRaw);
            if (isNaN(magnitude) || magnitude < 0 || magnitude > 10) {
                showDisasterMessage('Magnitude must be between 0 and 10.', 'error');
                return;
            }
        }
        const payload = {
            incident_name: name,
            disaster_type: type,
            description: description,
            severity: severity,
            magnitude: magnitude,
            polygon_geojson: pendingDisasterPolygon,
            authority_remarks: remarks,
            occurred_at: null
        };
        const btn = document.getElementById('btnSaveDisaster');
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';

        try {
            const res = await fetch(`${API_BASE}/disasters`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error ${res.status}`);
            }
            const saved = await res.json();
            pendingDisasterLayer._aiDisasterPending = false;
            pendingDisasterLayer._aiDisasterId = saved.id;
            pendingDisasterLayer.setStyle({ color: '#dc2626', weight: 3, dashArray: null, fillColor: '#dc2626', fillOpacity: 0.25 });
            pendingDisasterLayer.bindPopup(buildDisasterPopupHtml(saved));
            savedDisasters.push(saved);

            pendingDisasterLayer = null;
            pendingDisasterPolygon = null;
            document.getElementById('btnSaveDisaster').style.display = 'none';
            document.getElementById('disasterName').value = '';
            document.getElementById('disasterDescription').value = '';
            document.getElementById('disasterRemarks').value = '';
            document.getElementById('disasterMagnitude').value = '';
            document.getElementById('disasterSeverity').value = '';
            document.getElementById('disasterType').value = 'LANDSLIDE';
            document.getElementById('severityRow').style.display = 'block';
            document.getElementById('magnitudeRow').style.display = 'none';

            renderDisasterList();
            showDisasterMessage(`Disaster "${saved.incident_name}" saved.`, 'success');
        } catch (error) {
            showDisasterMessage(`Save failed: ${error.message}`, 'error');
        } finally {
            btn.innerHTML = '<i class="fa-solid fa-save"></i> Save Disaster';
            btn.disabled = false;
        }
    }

    // ---------------------------------------------------------
    // 7. RENDER DISASTER LIST (with Assess Impact button)
    // ---------------------------------------------------------
    function renderDisasterList() {
        const list = document.getElementById('disasterList');
        if (savedDisasters.length === 0) {
            list.innerHTML = '<p style="font-size:11px; color:#64748b; text-align:center; font-style:italic; padding:6px;">No disasters saved yet.</p>';
            return;
        }
        list.innerHTML = savedDisasters.map(d => `
            <div style="background:#1e293b; border-left:3px solid #dc2626; border-radius:6px; padding:8px 10px;">
                <div style="display:flex; justify-content:space-between; align-items:flex-start;">
                    <div style="font-weight:600; font-size:12px; color:#fff;">${escapeHtml(d.incident_name)}</div>
                    <button class="disaster-delete-btn" data-id="${d.id}" style="background:none; border:none; color:#ef4444; cursor:pointer; font-size:11px; padding:0 4px;">
                        <i class="fa-solid fa-trash"></i>
                    </button>
                </div>
                <div style="font-size:10.5px; color:#94a3b8; margin-top:3px;">
                    ${d.disaster_type}${d.magnitude ? ' · M' + d.magnitude : ''}${d.severity ? ' · ' + d.severity : ''}
                </div>
                <div style="font-size:10.5px; color:#64748b; margin-top:2px; margin-bottom:6px;">Status: ${d.status}</div>
                <button class="disaster-assess-btn" data-id="${d.id}" style="width:100%; padding:6px; background:#3b82f6; color:#fff; border:none; border-radius:4px; font-size:11px; font-weight:600; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:5px;">
                    <i class="fa-solid fa-brain"></i> Assess Impact
                </button>
                <button class="show-gis-routing-btn" data-disaster-id="${d.id}" style="margin-top:5px; padding:6px; font-size:11px;">
                    <i class="fa-solid fa-route"></i> SHOW GIS ROUTING
                </button>
            </div>
        `).join('');

        list.querySelectorAll('.disaster-delete-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const id = parseInt(btn.dataset.id, 10);
                deleteDisaster(id);
            });
        });
        list.querySelectorAll('.disaster-assess-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const id = parseInt(btn.dataset.id, 10);
                openImpactPanel(id);
            });
        });
    }

    // ---------------------------------------------------------
    // 8. DELETE DISASTER
    // ---------------------------------------------------------
    async function deleteDisaster(disasterId) {
        if (!confirm('Delete this disaster? This cannot be undone.')) return;
        try {
            const res = await fetch(`${API_BASE}/disasters/${disasterId}`, { method: 'DELETE' });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error ${res.status}`);
            }
            const idx = savedDisasters.findIndex(d => d.id === disasterId);
            if (idx !== -1) savedDisasters.splice(idx, 1);
            drawnDisasters.eachLayer(layer => {
                if (layer._aiDisasterId === disasterId) drawnDisasters.removeLayer(layer);
            });
            const impactPanel = document.getElementById('impactPanel');
            if (impactPanel && impactPanel.dataset.disasterId == disasterId) {
                impactPanel.remove();
            }
            renderDisasterList();
            showDisasterMessage('Disaster deleted.', 'success');
        } catch (error) {
            showDisasterMessage(`Delete failed: ${error.message}`, 'error');
        }
    }

    // ---------------------------------------------------------
    // 9. LOAD DISASTERS FROM DB
    // ---------------------------------------------------------
    async function loadDisastersFromDatabase() {
        try {
            const res = await fetch(`${API_BASE}/disasters`);
            if (!res.ok) throw new Error(`Server error ${res.status}`);
            const disasters = await res.json();
            savedDisasters = disasters;
            disasters.forEach(disaster => {
                const layer = L.geoJSON(disaster.polygon_geojson, {
                    style: { color: '#dc2626', weight: 3, fillColor: '#dc2626', fillOpacity: 0.25 }
                });
                layer.eachLayer(childLayer => {
                    childLayer._aiDisasterId = disaster.id;
                    childLayer.bindPopup(buildDisasterPopupHtml(disaster));
                    drawnDisasters.addLayer(childLayer);
                });
            });
            renderDisasterList();
        } catch (error) {
            console.error('Failed to load disasters:', error);
            showDisasterMessage(`Could not load disasters: ${error.message}`, 'error');
        }
    }

    // ---------------------------------------------------------
    // 10. IMPACT ASSESSMENT + RESOURCE ESTIMATION PANEL
    // ---------------------------------------------------------
    async function openImpactPanel(disasterId) {
        const existing = document.getElementById('impactPanel');
        if (existing) existing.remove();

        const panel = document.createElement('div');
        panel.id = 'impactPanel';
        panel.dataset.disasterId = disasterId;
        panel.style.cssText = `
            position: absolute;
            top: 80px;
            left: 80px;
            width: 380px;
            max-height: calc(100vh - 180px);
            overflow-y: auto;
            background: #ffffff;
            color: #0f172a;
            border-radius: 10px;
            box-shadow: 0 6px 24px rgba(0,0,0,0.35);
            padding: 18px;
            font-family: 'Inter', sans-serif;
            font-size: 12.5px;
            z-index: 700;
            border: 2px solid #3b82f6;
        `;

        panel.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px; border-bottom:2px solid #3b82f6; padding-bottom:8px;">
                <div style="font-weight:700; font-size:14px; color:#1e40af;">
                    <i class="fa-solid fa-brain"></i> AI Impact Assessment
                </div>
                <button id="closeImpactPanel" style="background:none; border:none; color:#64748b; cursor:pointer; font-size:16px;" title="Close">
                    <i class="fa-solid fa-xmark"></i>
                </button>
            </div>
            <div id="impactPanelBody">
                <p style="color:#64748b; text-align:center; padding:20px;">
                    <i class="fa-solid fa-spinner fa-spin"></i> Calculating impact and resource needs…
                </p>
            </div>
        `;

        document.querySelector('.ai-map-container').appendChild(panel);
        document.getElementById('closeImpactPanel').addEventListener('click', () => panel.remove());

        try {
            // Fetch BOTH endpoints in parallel
            const [impactRes, resourceRes] = await Promise.all([
                fetch(`${API_BASE}/impact-assessment`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ disaster_id: disasterId })
                }),
                fetch(`${API_BASE}/resource-estimate`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ disaster_id: disasterId })
                })
            ]);

            if (!impactRes.ok) {
                const err = await impactRes.json().catch(() => ({}));
                throw new Error(err.detail || `Impact server error ${impactRes.status}`);
            }
            if (!resourceRes.ok) {
                const err = await resourceRes.json().catch(() => ({}));
                throw new Error(err.detail || `Resource server error ${resourceRes.status}`);
            }

            const impactData = await impactRes.json();
            const resourceData = await resourceRes.json();

            
            let allocationData = null;

            try {
                const allocationRes = await fetch(`${API_BASE}/allocation`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ disaster_id: disasterId })
                });

                if (allocationRes.ok) {
                    allocationData = await allocationRes.json();
                } else {
                    console.warn('Phase H allocation unavailable:', allocationRes.status);
                }
            } catch (allocationError) {
                console.warn('Phase H allocation request failed:', allocationError);
            }


            renderImpactResults(impactData, resourceData, allocationData);
        } catch (error) {
            document.getElementById('impactPanelBody').innerHTML = `
                <p style="color:#ef4444; padding:12px; background:#fee2e2; border-radius:6px; font-size:12px;">
                    <i class="fa-solid fa-circle-exclamation"></i> Assessment failed: ${escapeHtml(error.message)}
                </p>
            `;
        }
    }


    // ============================================================
    // PHASE H — ALLOCATION PANEL RENDERER
    // ============================================================

    function renderAllocationSection(allocationData) {
        // If Phase H data is missing (e.g., API failed), skip silently
        if (!allocationData) {
            return '';
        }

        // Handle case: no affected areas
        if (!allocationData.areas || allocationData.areas.length === 0) {
            return `
                <div style="background:#f1f5f9; border-radius:6px; padding:12px; margin-top:12px; font-size:11px; color:#475569; text-align:center; border:1px dashed #cbd5e1;">
                    <i class="fa-solid fa-circle-info"></i>
                    No affected geographical areas detected. No resource allocation required.
                </div>
            `;
        }

        const resourceLabels = {
            general_beds: 'General Beds',
            icu_beds: 'ICU Beds',
            ambulances: 'Ambulances',
            medical_staff: 'Medical Staff',
            shelter_spots: 'Shelter Spots',
        };

        const resourceIcons = {
            general_beds: 'fa-bed',
            icu_beds: 'fa-heart-pulse',
            ambulances: 'fa-truck-medical',
            medical_staff: 'fa-user-doctor',
            shelter_spots: 'fa-tent',
        };

        const areasHtml = allocationData.areas.map(area => {
            const resourcesHtml = area.resources.map(resource => {
                const isShortage = resource.shortage > 0;
                const borderColor = isShortage ? '#dc2626' : '#10b981';
                const badge = isShortage
                    ? `<span style="background:#fee2e2; color:#991b1b; padding:1px 6px; border-radius:8px; font-size:9px; font-weight:700;">⚠ SHORTAGE ${resource.shortage}</span>`
                    : `<span style="background:#d1fae5; color:#065f46; padding:1px 6px; border-radius:8px; font-size:9px; font-weight:700;">✓ SATISFIED</span>`;

                const facilitiesHtml = resource.allocations.length === 0
                    ? `<div style="font-size:10px; color:#94a3b8; font-style:italic; margin-top:4px;">No facilities available.</div>`
                    : resource.allocations.map(facility => `
                        <div style="display:flex; justify-content:space-between; align-items:center; padding:4px 6px; background:#f8fafc; border-radius:4px; margin-top:3px; font-size:10px;">
                            <div style="flex:1; min-width:0;">
                                <div style="font-weight:600; color:#1e293b; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${escapeHtml(facility.facility_name)}</div>
                                <div style="color:#64748b; font-size:9.5px;">
                                    ${facility.facility_type} · ${facility.distance_km} km
                                    · before ${facility.facility_capacity_before} → after ${facility.facility_capacity_after}
                                </div>
                            </div>
                            <div style="font-weight:700; color:#3b82f6; font-size:11px; margin-left:8px;">
                                +${facility.allocated_quantity}
                            </div>
                        </div>
                    `).join('');

                return `
                    <div style="border-left:3px solid ${borderColor}; background:#ffffff; border-radius:5px; padding:8px 10px; margin-bottom:8px;">
                        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">
                            <div style="font-weight:700; font-size:11.5px; color:#1e293b;">
                                <i class="fa-solid ${resourceIcons[resource.resource_type]}"></i>
                                ${resourceLabels[resource.resource_type] || resource.resource_type}
                            </div>
                            ${badge}
                        </div>
                        <div style="font-size:10px; color:#475569; margin-bottom:4px;">
                            Required: <b>${resource.required}</b> · Available: <b>${resource.available}</b> · Allocated: <b>${resource.allocated}</b> · Shortage: <b style="color:${isShortage ? '#dc2626' : '#10b981'};">${resource.shortage}</b>
                        </div>
                        ${facilitiesHtml}
                    </div>
                `;
            }).join('');

            return `
                <div style="border:1px solid #e2e8f0; border-radius:8px; padding:10px; margin-bottom:10px; background:#ffffff;">
                    <div style="font-weight:700; font-size:12px; color:#1e40af; margin-bottom:2px;">
                        <i class="fa-solid fa-location-dot"></i> ${escapeHtml(area.area_name)}
                    </div>
                    <div style="font-size:10px; color:#64748b; margin-bottom:8px;">
                        ${area.intersection_percentage}% overlap ·
                        ${area.estimated_affected_population} affected people ·
                        ${area.estimated_affected_houses} affected houses
                    </div>
                    ${resourcesHtml}
                </div>
            `;
        }).join('');

        const limitationNotesHtml = (allocationData.limitation_notes && allocationData.limitation_notes.length > 0)
            ? `
                <div style="background:#fef3c7; border-radius:5px; padding:8px 10px; margin-top:8px; font-size:10px; color:#78350f;">
                    <div style="font-weight:700; margin-bottom:3px;"><i class="fa-solid fa-triangle-exclamation"></i> Data Limitations</div>
                    <ul style="margin:0; padding-left:16px;">
                        ${allocationData.limitation_notes.map(note => `<li>${escapeHtml(note)}</li>`).join('')}
                    </ul>
                </div>
            `
            : '';

        return `
            <div style="margin-top:16px; padding-top:12px; border-top:2px solid #3b82f6;">
                <div style="font-weight:700; font-size:12px; color:#1e40af; margin-bottom:8px;">
                    <i class="fa-solid fa-ambulance"></i> Resource Allocation (Phase H)
                </div>
                <div style="font-size:10px; color:#64748b; margin-bottom:10px;">
                    ${allocationData.total_areas_affected} affected area(s) ·
                    ${allocationData.total_areas_checked} total areas checked ·
                    Facilities allocated nearest-first with shared capacity
                </div>
                ${areasHtml}
                ${limitationNotesHtml}
            </div>
        `;
    }















    function renderImpactResults(data, resourceData, allocationData) {
        const body = document.getElementById('impactPanelBody');

        // Per-area rows
        const areaRows = data.results.map(r => {
            const isAffected = r.intersection_percentage > 0;
            const bg = isAffected ? '#fef3c7' : '#f8fafc';
            const borderColor = isAffected ? '#f59e0b' : '#e2e8f0';
            return `
                <div style="background:${bg}; border-left:3px solid ${borderColor}; border-radius:5px; padding:8px 10px; margin-bottom:6px;">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <div style="font-weight:700; font-size:12px; color:#1e293b;">${escapeHtml(r.area_name)}</div>
                        <div style="font-weight:700; font-size:12px; color:${isAffected ? '#dc2626' : '#94a3b8'};">
                            ${r.intersection_percentage}% overlap
                        </div>
                    </div>
                    <div style="font-size:10.5px; color:#475569; margin-top:4px;">
                        Area: ${(r.area_sqm/1000000).toFixed(3)} km² · 
                        Intersection: ${(r.intersection_sqm/1000000).toFixed(3)} km²
                    </div>
                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-top:6px; font-size:11px;">
                        <div><b>Est. houses:</b><br><span style="color:#dc2626; font-weight:700;">${r.estimated_affected_houses}</span> / ${r.total_houses}</div>
                        <div><b>Est. people:</b><br><span style="color:#dc2626; font-weight:700;">${r.estimated_affected_population}</span> / ${r.total_population}</div>
                    </div>
                </div>
            `;
        }).join('');

        // Resource cards (Phase F)
        const resourceCards = [
            { icon: 'fa-bed', label: 'General Beds', value: resourceData.general_beds_needed, color: '#2563eb' },
            { icon: 'fa-heart-pulse', label: 'ICU Beds', value: resourceData.icu_beds_needed, color: '#dc2626' },
            { icon: 'fa-truck-medical', label: 'Ambulances', value: resourceData.ambulances_needed, color: '#ea580c' },
            { icon: 'fa-user-doctor', label: 'Medical Staff', value: resourceData.medical_staff_needed, color: '#7c3aed' },
            { icon: 'fa-tent', label: 'Shelter Spots', value: resourceData.shelter_capacity_needed, color: '#0891b2' }
        ];

        const resourceCardsHtml = resourceCards.map(card => `
            <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:6px; padding:10px; text-align:center;">
                <div style="color:${card.color}; font-size:16px; margin-bottom:4px;">
                    <i class="fa-solid ${card.icon}"></i>
                </div>
                <div style="font-size:18px; font-weight:700; color:${card.color};">${card.value}</div>
                <div style="font-size:9.5px; color:#64748b; font-weight:600; text-transform:uppercase; margin-top:2px;">${card.label}</div>
            </div>
        `).join('');

        // Assumptions list
        const a = resourceData.assumptions;
        const assumptionsHtml = `
            <div style="font-size:10.5px; color:#475569; line-height:1.7;">
                <div><b>Medical attention:</b> ${a.medical_attention_pct}% of affected need medical care</div>
                <div><b>ICU cases:</b> ${a.icu_pct_of_medical_cases}% of medical cases need ICU</div>
                <div><b>Ambulances:</b> ${a.ambulance_per_affected} ambulances per affected person</div>
                <div><b>Medical staff:</b> ${a.medical_staff_per_bed} staff per general bed</div>
                <div><b>Shelter:</b> ${a.shelter_pct_of_affected}% of affected need shelter</div>
            </div>
        `;

        body.innerHTML = `
            <div style="background:#eff6ff; border-left:4px solid #3b82f6; border-radius:6px; padding:10px; margin-bottom:12px;">
                <div style="font-weight:700; font-size:13px; color:#1e40af;">
                    <i class="fa-solid fa-${data.disaster_type === 'EARTHQUAKE' ? 'house-crack' : 'hill-rockslide'}"></i>
                    ${escapeHtml(data.incident_name)}
                </div>
                <div style="font-size:11px; color:#475569; margin-top:2px;">
                    Type: ${data.disaster_type} · Areas assessed: ${data.total_areas_checked}
                </div>
                <button class="show-gis-routing-btn" data-disaster-id="${data.disaster_id}">
                    <i class="fa-solid fa-route"></i> SHOW GIS ROUTING
                </button>
            </div>

            <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:14px;">
                <div style="background:#fee2e2; border-radius:6px; padding:10px; text-align:center;">
                    <div style="font-size:10px; color:#991b1b; font-weight:600; text-transform:uppercase;">Est. Affected Houses</div>
                    <div style="font-size:22px; font-weight:700; color:#dc2626;">${data.total_estimated_affected_houses}</div>
                </div>
                <div style="background:#fee2e2; border-radius:6px; padding:10px; text-align:center;">
                    <div style="font-size:10px; color:#991b1b; font-weight:600; text-transform:uppercase;">Est. Affected People</div>
                    <div style="font-size:22px; font-weight:700; color:#dc2626;">${data.total_estimated_affected_population}</div>
                </div>
            </div>

            <div style="font-weight:700; font-size:12px; color:#1e293b; margin-bottom:6px;">
                <i class="fa-solid fa-list-check"></i> Per-Area Breakdown (${data.intersecting_areas_count} affected / ${data.total_areas_checked} total)
            </div>
            ${areaRows}

            <div style="font-weight:700; font-size:12px; color:#1e40af; margin-top:16px; margin-bottom:8px; padding-top:12px; border-top:2px solid #3b82f6;">
                <i class="fa-solid fa-truck-medical"></i> Resource Requirements (Phase F)
            </div>

            <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px; margin-bottom:12px;">
                ${resourceCardsHtml}
            </div>

            <div style="background:#eff6ff; border-radius:6px; padding:10px; margin-bottom:12px; font-size:10.5px; color:#1e40af; line-height:1.5;">
                <div style="font-weight:700; margin-bottom:4px;">
                    <i class="fa-solid fa-cog"></i> Assumptions Used
                </div>
                ${assumptionsHtml}
            </div>

            <div style="background:#f1f5f9; border-radius:6px; padding:10px; margin-top:12px; font-size:10.5px; color:#475569; line-height:1.5;">
                <div style="font-weight:700; color:#1e293b; margin-bottom:4px;">
                    <i class="fa-solid fa-calculator"></i> Impact Methodology
                </div>
                ${escapeHtml(data.methodology_note)}
            </div>

            <div style="background:#f1f5f9; border-radius:6px; padding:10px; margin-top:8px; font-size:10.5px; color:#475569; line-height:1.5;">
                <div style="font-weight:700; color:#1e293b; margin-bottom:4px;">
                    <i class="fa-solid fa-calculator"></i> Resource Methodology
                </div>
                ${escapeHtml(resourceData.methodology_note)}
            </div>

            ${renderAllocationSection(allocationData)}

            <div style="background:#fef3c7; border:1px solid #f59e0b; border-radius:6px; padding:10px; margin-top:10px; font-size:10.5px; color:#78350f; line-height:1.5;">
                <div style="font-weight:700; margin-bottom:4px;">
                    <i class="fa-solid fa-triangle-exclamation"></i> Important Disclaimer
                </div>
                ${escapeHtml(data.assumptions_note)}
                <br><br>
                ${escapeHtml(resourceData.assumptions_note)}
            </div>

        `;
    }
      
    // ---------------------------------------------------------
    // 11. AREA HANDLERS (unchanged)
    // ---------------------------------------------------------
    function handlePolygonCreated(event) {
        const layer = event.layer;
        if (!(layer instanceof L.Polygon)) return;

        if (activeDrawMode === 'disaster') {
            handleDisasterPolygonCreated(layer);
            activeDrawMode = null;
            return;
        }

        if (pendingAreaLayer) {
            drawnAreas.removeLayer(pendingAreaLayer);
            pendingAreaLayer = null;
            pendingAreaPolygon = null;
        }

        layer._aiIsPending = true;
        layer.setStyle({ color: '#3b82f6', weight: 2, fillColor: '#3b82f6', fillOpacity: 0.15 });
        drawnAreas.addLayer(layer);
        pendingAreaLayer = layer;
        pendingAreaPolygon = layer.toGeoJSON().geometry;

        dom.saveBtn.disabled = false;
        dom.areaName.focus();
        showMessage('Polygon drawn. Enter area details above, then click "Save Area".', 'success');
    }

    function handlePolygonsDeleted(event) {
        event.layers.eachLayer(layer => {
            if (layer._aiIsPending) {
                clearPendingState();
                return;
            }
            if (layer._aiDbId) {
                callDeleteApi(layer._aiDbId);
            }
        });
    }

    function handlePolygonsEdited(event) {
        event.layers.eachLayer(layer => {
            if (layer._aiIsPending) {
                pendingAreaPolygon = layer.toGeoJSON().geometry;
                showMessage('Polygon edited. Enter area details and save.', 'success');
            } else {
                showMessage('Polygon reshaped visually. Saving shape changes to DB will come in a later phase.', 'success');
            }
        });
    }

    async function handleSaveArea() {
        if (!pendingAreaPolygon) {
            showMessage('Draw a polygon on the map first.', 'error');
            return;
        }
        const name = dom.areaName.value.trim();
        const houses = parseInt(dom.totalHouses.value, 10);
        const population = parseInt(dom.totalPopulation.value, 10);
        const source = dom.dataSource.value.trim();
        const updated = dom.lastUpdated.value;
        if (!name) {
            showMessage('Please enter the area name.', 'error');
            dom.areaName.focus();
            return;
        }
        if (isNaN(houses) || houses < 0) {
            showMessage('Please enter a valid number of houses (0 or more).', 'error');
            dom.totalHouses.focus();
            return;
        }
        if (isNaN(population) || population < 0) {
            showMessage('Please enter a valid population (0 or more).', 'error');
            dom.totalPopulation.focus();
            return;
        }
        const payload = {
            area_name: name,
            total_houses: houses,
            total_population: population,
            data_source: source || null,
            last_updated: updated || null,
            polygon_geojson: pendingAreaPolygon
        };
        dom.saveBtn.disabled = true;
        const originalText = dom.saveBtn.innerHTML;
        dom.saveBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';
        try {
            const res = await fetch(`${API_BASE}/areas`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error ${res.status}`);
            }
            const saved = await res.json();
            pendingAreaLayer._aiIsPending = false;
            pendingAreaLayer._aiDbId = saved.id;
            pendingAreaLayer.setStyle({ color: '#10b981', weight: 2, fillColor: '#10b981', fillOpacity: 0.2 });
            pendingAreaLayer.bindPopup(buildAreaPopupHtml(saved));
            savedAreas.push(saved);
            clearPendingState();
            clearForm();
            renderAreaList();
            fitMapToAreas();
            showMessage(`Area "${saved.area_name}" saved to database.`, 'success');
        } catch (error) {
            showMessage(`Save failed: ${error.message}`, 'error');
        } finally {
            dom.saveBtn.innerHTML = originalText;
            if (pendingAreaLayer) dom.saveBtn.disabled = false;
        }
    }

    async function callDeleteApi(areaId) {
        if (!confirm('Delete this area? This cannot be undone.')) return;
        try {
            const res = await fetch(`${API_BASE}/areas/${areaId}`, { method: 'DELETE' });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error ${res.status}`);
            }
            const idx = savedAreas.findIndex(a => a.id === areaId);
            if (idx !== -1) savedAreas.splice(idx, 1);
            drawnAreas.eachLayer(layer => {
                if (layer._aiDbId === areaId) drawnAreas.removeLayer(layer);
            });
            renderAreaList();
            fitMapToAreas();
            showMessage('Area deleted from database.', 'success');
        } catch (error) {
            showMessage(`Delete failed: ${error.message}`, 'error');
        }
    }

    function clearForm() {
        dom.areaName.value = '';
        dom.totalHouses.value = '';
        dom.totalPopulation.value = '';
        dom.dataSource.value = '';
        dom.lastUpdated.value = '';
    }

    function clearPendingState() {
        pendingAreaLayer = null;
        pendingAreaPolygon = null;
        dom.saveBtn.disabled = true;
    }

    function handleClearForm() {
        clearForm();
        showMessage('', '');
    }

    function renderAreaList() {
        if (savedAreas.length === 0) {
            dom.areaList.innerHTML = '<p class="ai-empty-text">No areas saved yet.</p>';
            return;
        }
        dom.areaList.innerHTML = savedAreas.map(area => `
            <div class="ai-area-card" data-area-id="${area.id}">
                <div class="ai-area-card-header">
                    <span class="ai-area-card-name">${escapeHtml(area.area_name)}</span>
                    <button class="ai-area-delete-btn" data-area-id="${area.id}" title="Delete">
                        <i class="fa-solid fa-trash"></i>
                    </button>
                </div>
                <div class="ai-area-card-stats">
                    <span><i class="fa-solid fa-house"></i> ${area.total_houses} houses</span>
                    <span><i class="fa-solid fa-users"></i> ${area.total_population} people</span>
                    ${area.data_source ? `<span><i class="fa-solid fa-file-lines"></i> ${escapeHtml(area.data_source)}</span>` : ''}
                    ${area.last_updated ? `<span><i class="fa-solid fa-calendar"></i> ${area.last_updated}</span>` : ''}
                </div>
            </div>
        `).join('');
        dom.areaList.querySelectorAll('.ai-area-delete-btn').forEach(btn => {
            btn.addEventListener('click', () => callDeleteApi(parseInt(btn.dataset.areaId, 10)));
        });
    }

    function fitMapToAreas() {
        if (savedAreas.length === 0) {
            window.aiMap.setView(SHIVAMOGGA_CENTER, INITIAL_ZOOM);
            return;
        }
        const bounds = L.latLngBounds([]);
        drawnAreas.eachLayer(layer => {
            if (layer._aiDbId) {
                const b = layer.getBounds();
                if (b.isValid()) bounds.extend(b);
            }
        });
        if (!bounds.isValid()) {
            window.aiMap.setView(SHIVAMOGGA_CENTER, INITIAL_ZOOM);
            return;
        }
        window.aiMap.fitBounds(bounds, { padding: [60, 60] });
    }

    async function loadAreasFromDatabase() {
        try {
            const res = await fetch(`${API_BASE}/areas`);
            if (!res.ok) throw new Error(`Server error ${res.status}`);
            const areas = await res.json();
            savedAreas = areas;
            areas.forEach(area => {
                const layer = L.geoJSON(area.polygon_geojson, {
                    style: { color: '#10b981', weight: 2, fillColor: '#10b981', fillOpacity: 0.2 }
                });
                layer.eachLayer(childLayer => {
                    childLayer._aiDbId = area.id;
                    childLayer.bindPopup(buildAreaPopupHtml(area));
                    drawnAreas.addLayer(childLayer);
                });
            });
            renderAreaList();
            fitMapToAreas();
        } catch (error) {
            console.error('Failed to load areas from DB:', error);
            showMessage(`Could not load saved areas: ${error.message}`, 'error');
        }
    }

    function buildAreaPopupHtml(area) {
        return `<b>${escapeHtml(area.area_name)}</b><br>
                Houses: ${area.total_houses}<br>
                Population: ${area.total_population}<br>
                ${area.data_source ? 'Source: ' + escapeHtml(area.data_source) + '<br>' : ''}
                ${area.last_updated ? 'Updated: ' + area.last_updated : ''}`;
    }

    function buildDisasterPopupHtml(d) {
        return `<b style="color:#dc2626;">${escapeHtml(d.incident_name)}</b><br>
                <b>Type:</b> ${d.disaster_type}<br>
                ${d.magnitude ? '<b>Magnitude:</b> ' + d.magnitude + '<br>' : ''}
                ${d.severity ? '<b>Severity:</b> ' + d.severity + '<br>' : ''}
                ${d.description ? '<b>Description:</b> ' + escapeHtml(d.description) + '<br>' : ''}
                ${d.authority_remarks ? '<b>Remarks:</b> ' + escapeHtml(d.authority_remarks) + '<br>' : ''}
                <b>Status:</b> ${d.status}
                <button class="show-gis-routing-btn" data-disaster-id="${d.id}">
                    <i class="fa-solid fa-route"></i> SHOW GIS ROUTING
                </button>`;
    }

    function showMessage(text, type) {
        dom.formMessage.className = 'ai-form-message';
        if (type === 'success') dom.formMessage.classList.add('ai-msg-success');
        if (type === 'error') dom.formMessage.classList.add('ai-msg-error');
        dom.formMessage.textContent = text;
        if (!text) dom.formMessage.className = 'ai-form-message';
    }

    function showDisasterMessage(text, type) {
        const el = document.getElementById('disasterFormMessage');
        el.style.display = 'block';
        el.style.color = type === 'error' ? '#ef4444' : '#10b981';
        el.textContent = text;
        if (!text) el.style.display = 'none';
    }

    function escapeHtml(str) {
        if (!str) return '';
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }




    // ---------------------------------------------------------
    // 11.5. COLLAPSIBLE SECTIONS + RESOURCE SHELL (Step 1)
    // ---------------------------------------------------------

    /**
     * Wrap the existing area form and area list in a collapsible container.
     * Runs after DOMContentLoaded. Does not remove or move any existing DOM element —
     * it re-parents them into a new wrapper with a header/chevron.
     */
    function makeAreaSectionCollapsible() {
        const sidebar = document.querySelector('.ai-sidebar');
        if (!sidebar) return;

        // Grab the existing siblings we want to wrap
        const sidebarHeader = sidebar.querySelector('.ai-sidebar-header');
        const areaForm = sidebar.querySelector('.ai-form-section');
        const areaList = sidebar.querySelector('.ai-list-section');

        if (!sidebarHeader || !areaForm || !areaList) {
            // If any of these are missing, bail out silently to avoid breaking the page
            console.warn('Collapsible wrapper skipped: expected sections not found.');
            return;
        }

        // If already wrapped (safety), do nothing
        if (sidebar.querySelector('#areaSectionWrapper')) return;

        // Create the wrapper
        const wrapper = document.createElement('div');
        wrapper.id = 'areaSectionWrapper';
        wrapper.style.cssText = `
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            margin-bottom: 20px;
            background: #ffffff;
            overflow: hidden;
        `;

        // Header with chevron
        const header = document.createElement('div');
        header.style.cssText = `
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 12px 16px;
            background: #f8fafc;
            cursor: pointer;
            user-select: none;
            border-bottom: 1px solid #e2e8f0;
        `;
        header.innerHTML = `
            <div style="display:flex; align-items:center; gap:8px; font-weight:700; font-size:14px; color:#0f172a;">
                <i class="fa-solid fa-layer-group" style="color:#3b82f6;"></i>
                Geographical Areas
            </div>
            <i id="areaSectionChevron" class="fa-solid fa-chevron-up" style="color:#64748b; transition:transform 0.2s;"></i>
        `;

        // Body to hold the re-parented siblings
        const body = document.createElement('div');
        body.id = 'areaSectionBody';
        body.style.cssText = `padding: 16px;`;

        // Re-parent the three existing siblings into the body
        // (appendChild moves them safely — no data loss)
        body.appendChild(sidebarHeader);
        body.appendChild(areaForm);
        body.appendChild(areaList);

        // Adjust spacing inside the body
        sidebarHeader.style.padding = '0 0 12px 0';
        sidebarHeader.style.borderBottom = '1px solid #e2e8f0';
        sidebarHeader.style.marginBottom = '12px';
        areaForm.style.marginBottom = '12px';
        areaList.style.marginBottom = '0';

        wrapper.appendChild(header);
        wrapper.appendChild(body);

        // Insert the wrapper at the top of the sidebar
        sidebar.insertBefore(wrapper, sidebar.firstChild);

        // Wire up toggle
        let collapsed = false;
        header.addEventListener('click', () => {
            collapsed = !collapsed;
            body.style.display = collapsed ? 'none' : 'block';
            const chevron = document.getElementById('areaSectionChevron');
            if (chevron) {
                chevron.className = collapsed
                    ? 'fa-solid fa-chevron-down'
                    : 'fa-solid fa-chevron-up';
            }
        });
    }

    /**
    /**
     * Build the Resource Allocation section below the area section.
     * Step 2: "Add Hospital" button enabled, shows hospital form inline.
     *         "Add Shelter" button remains disabled until Step 3.
     */
    function buildResourceSection() {
        const sidebar = document.querySelector('.ai-sidebar');
        if (!sidebar) return;

        if (document.getElementById('resourceSectionWrapper')) return;

        const wrapper = document.createElement('div');
        wrapper.id = 'resourceSectionWrapper';
        wrapper.style.cssText = `
            border: 1px solid #e2e8f0;
            border-radius: 10px;
            margin-bottom: 20px;
            background: #ffffff;
            overflow: hidden;
        `;

        // Header
        const header = document.createElement('div');
        header.style.cssText = `
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 12px 16px;
            background: #f8fafc;
            cursor: pointer;
            user-select: none;
            border-bottom: 1px solid #e2e8f0;
        `;
        header.innerHTML = `
            <div style="display:flex; align-items:center; gap:8px; font-weight:700; font-size:14px; color:#0f172a;">
                <i class="fa-solid fa-hospital" style="color:#10b981;"></i>
                Resource Allocation
            </div>
            <i id="resourceSectionChevron" class="fa-solid fa-chevron-up" style="color:#64748b; transition:transform 0.2s;"></i>
        `;

        // Body
        const body = document.createElement('div');
        body.id = 'resourceSectionBody';
        body.style.cssText = `padding: 16px;`;

        body.innerHTML = `
            <p style="color:#64748b; font-size:12px; line-height:1.5; margin-bottom:14px;">
                Register hospitals and shelters. Newly registered resources are marked as
                <b>pending</b> until NDMA admin approval.
            </p>

            <div style="display:flex; gap:10px; margin-bottom:16px;">
                <button id="btnAddHospital" style="flex:1; padding:10px; background:#06b6d4; color:#fff; border:none; border-radius:6px; font-size:12.5px; font-weight:600; cursor:pointer;">
                    <i class="fa-solid fa-hospital"></i> Add Hospital
                </button>
                <button id="btnAddShelter" style="flex:1; padding:10px; background:#065f46; color:#fff; border:none; border-radius:6px; font-size:12.5px; font-weight:600; cursor:pointer;">
                    <i class="fa-solid fa-house-chimney"></i> Add Shelter
                </button>
            </div>

            <!-- Hospital form container (hidden by default) -->
            <div id="hospitalFormContainer" style="display:none; background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:14px; margin-bottom:16px;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                    <div style="font-weight:700; font-size:12.5px; color:#0e7490;">
                        <i class="fa-solid fa-hospital"></i> New Hospital Registration
                    </div>
                    <button id="btnCancelHospital" style="background:none; border:none; color:#64748b; cursor:pointer; font-size:13px;" title="Cancel">
                        <i class="fa-solid fa-xmark"></i>
                    </button>
                </div>

                <div id="hospitalPlacementHint" style="background:#fef3c7; border:1px solid #f59e0b; border-radius:5px; padding:7px 10px; font-size:11px; color:#78350f; margin-bottom:12px;">
                    <i class="fa-solid fa-location-dot"></i>
                    <b>Placement Mode:</b> Click on the map to set the hospital location.
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Latitude</label>
                        <input type="text" id="res_latitude" readonly placeholder="Click map to capture" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box; background:#f1f5f9;">
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Longitude</label>
                        <input type="text" id="res_longitude" readonly placeholder="Click map to capture" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box; background:#f1f5f9;">
                    </div>
                </div>

                <div style="display:flex; flex-direction:column; gap:9px;">
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Hospital Name *</label>
                        <input type="text" id="res_hospital_name" placeholder="e.g. District Hospital" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Contact Number *</label>
                        <input type="text" id="res_contact_number" placeholder="e.g. 08272-228333" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Address *</label>
                        <textarea id="res_address" rows="2" placeholder="Full physical address" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box; resize:vertical;"></textarea>
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Hospital Type *</label>
                        <select id="res_hospital_type" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                            <option value="Government">Government</option>
                            <option value="Private">Private</option>
                            <option value="Clinic">Clinic</option>
                            <option value="Other">Other</option>
                        </select>
                    </div>

                    <div style="border-top:1px solid #e2e8f0; padding-top:10px; margin-top:4px; font-weight:700; font-size:11px; color:#0f172a;">
                        Capacity
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Total Beds</label>
                            <input type="number" id="res_total_beds" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Available Beds</label>
                            <input type="number" id="res_available_beds" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Total ICU Beds</label>
                            <input type="number" id="res_icu_beds" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Available ICU Beds</label>
                            <input type="number" id="res_available_icu_beds" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                    </div>

                    <div style="border-top:1px solid #e2e8f0; padding-top:10px; margin-top:4px; font-weight:700; font-size:11px; color:#0f172a;">
                        Ambulances
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Fleet Size (total)</label>
                            <input type="number" id="res_ambulance_count" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Any Available Now?</label>
                            <select id="res_ambulance_available" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="true">Yes</option>
                                <option value="false">No</option>
                            </select>
                        </div>
                    </div>

                    <div id="hospitalFormMessage" style="font-size:11.5px; margin-top:6px; display:none;"></div>

                    <button id="btnSaveHospital" disabled style="width:100%; padding:10px; background:#06b6d4; color:#fff; border:none; border-radius:6px; font-size:12.5px; font-weight:600; cursor:not-allowed; opacity:0.55; margin-top:6px;">
                        <i class="fa-solid fa-save"></i> Save Hospital (Step 5)
                    </button>
                </div>
            </div>

            <!-- Shelter form container (hidden by default) -->
            <div id="shelterFormContainer" style="display:none; background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:14px; margin-bottom:16px;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
                    <div style="font-weight:700; font-size:12.5px; color:#065f46;">
                        <i class="fa-solid fa-house-chimney"></i> New Shelter Registration
                    </div>
                    <button id="btnCancelShelter" style="background:none; border:none; color:#64748b; cursor:pointer; font-size:13px;" title="Cancel">
                        <i class="fa-solid fa-xmark"></i>
                    </button>
                </div>

                <div id="shelterPlacementHint" style="background:#fef3c7; border:1px solid #f59e0b; border-radius:5px; padding:7px 10px; font-size:11px; color:#78350f; margin-bottom:12px;">
                    <i class="fa-solid fa-location-dot"></i>
                    <b>Placement Mode:</b> Click on the map to set the shelter location.
                </div>

                <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Latitude</label>
                        <input type="text" id="res_shelter_latitude" readonly placeholder="Click map to capture" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box; background:#f1f5f9;">
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Longitude</label>
                        <input type="text" id="res_shelter_longitude" readonly placeholder="Click map to capture" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box; background:#f1f5f9;">
                    </div>
                </div>



                <div style="display:flex; flex-direction:column; gap:9px;">
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Shelter Name *</label>
                        <input type="text" id="res_shelter_name" placeholder="e.g. Relief Camp Sagar" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Contact Number *</label>
                        <input type="text" id="res_shelter_contact_number" placeholder="e.g. 08182-123456" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Address *</label>
                        <textarea id="res_shelter_address" rows="2" placeholder="Full physical address" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box; resize:vertical;"></textarea>
                    </div>
                    <div>
                        <label style="font-size:11px; color:#334155; font-weight:600;">Shelter Type *</label>
                        <select id="res_shelter_type" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                            <option value="Relief Camp">Relief Camp</option>
                            <option value="Community Hall">Community Hall</option>
                            <option value="School">School</option>
                            <option value="Temple">Temple</option>
                            <option value="Other">Other</option>
                        </select>
                    </div>

                    <div style="border-top:1px solid #e2e8f0; padding-top:10px; margin-top:4px; font-weight:700; font-size:11px; color:#0f172a;">
                        Capacity
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Total Capacity</label>
                            <input type="number" id="res_total_capacity" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Available Capacity</label>
                            <input type="number" id="res_available_capacity" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Total Rooms</label>
                            <input type="number" id="res_total_rooms" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Available Rooms</label>
                            <input type="number" id="res_available_rooms" min="0" value="0" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                        </div>
                    </div>

                    <div style="border-top:1px solid #e2e8f0; padding-top:10px; margin-top:4px; font-weight:700; font-size:11px; color:#0f172a;">
                        Facilities
                    </div>

                    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Food Status</label>
                            <select id="res_food_status" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="Available">Available</option>
                                <option value="Low">Low</option>
                                <option value="Not Available">Not Available</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Water Status</label>
                            <select id="res_water_status" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="Available">Available</option>
                                <option value="Low">Low</option>
                                <option value="Not Available">Not Available</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Sanitation Status</label>
                            <select id="res_sanitation_status" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="Available">Available</option>
                                <option value="Low">Low</option>
                                <option value="Not Available">Not Available</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Operational Status</label>
                            <select id="res_operational_status" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="ACTIVE">ACTIVE</option>
                                <option value="FULL">FULL</option>
                                <option value="CLOSED">CLOSED</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Medical Aid</label>
                            <select id="res_medical_aid" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="true">Yes</option>
                                <option value="false">No</option>
                            </select>
                        </div>
                        <div>
                            <label style="font-size:11px; color:#334155; font-weight:600;">Power Backup</label>
                            <select id="res_power_backup" style="width:100%; padding:7px; border-radius:5px; border:1px solid #cbd5e1; margin-top:3px; font-size:12px; box-sizing:border-box;">
                                <option value="true">Yes</option>
                                <option value="false">No</option>
                            </select>
                        </div>
                    </div>

                    <div id="shelterFormMessage" style="font-size:11.5px; margin-top:6px; display:none;"></div>

                    <button id="btnSaveShelter" disabled style="width:100%; padding:10px; background:#065f46; color:#fff; border:none; border-radius:6px; font-size:12.5px; font-weight:600; cursor:not-allowed; opacity:0.55; margin-top:6px;">
                        <i class="fa-solid fa-save"></i> Save Shelter (Step 5)
                    </button>
                </div>
            </div>

            <div style="border-top:1px solid #e2e8f0; padding-top:12px;">
                <div style="font-weight:700; font-size:12px; color:#0f172a; margin-bottom:8px;">
                    <i class="fa-solid fa-list-check" style="color:#3b82f6;"></i> Approved Resources
                </div>
                <div id="resourceList" style="display:flex; flex-direction:column; gap:8px;">
                    <p style="font-size:11.5px; color:#94a3b8; text-align:center; font-style:italic; padding:12px; background:#f8fafc; border-radius:6px; border:1px dashed #cbd5e1;">
                        No approved resources loaded yet. Loading comes in Step 6.
                    </p>
                </div>
            </div>
        `;

        wrapper.appendChild(header);
        wrapper.appendChild(body);

        const areaWrapper = document.getElementById('areaSectionWrapper');
        if (areaWrapper && areaWrapper.parentNode === sidebar) {
            sidebar.insertBefore(wrapper, areaWrapper.nextSibling);
        } else {
            sidebar.appendChild(wrapper);
        }

        // Collapse toggle
        let collapsed = false;
        header.addEventListener('click', () => {
            collapsed = !collapsed;
            body.style.display = collapsed ? 'none' : 'block';
            const chevron = document.getElementById('resourceSectionChevron');
            if (chevron) {
                chevron.className = collapsed
                    ? 'fa-solid fa-chevron-down'
                    : 'fa-solid fa-chevron-up';
            }
        });

        // Wire up the Add Hospital button
        const addHospitalBtn = document.getElementById('btnAddHospital');
        if (addHospitalBtn) {
            addHospitalBtn.addEventListener('click', openHospitalForm);
        }

        const cancelHospitalBtn = document.getElementById('btnCancelHospital');
        if (cancelHospitalBtn) {
            cancelHospitalBtn.addEventListener('click', closeHospitalForm);
        }

        // Wire up the Add Shelter button
        const addShelterBtn = document.getElementById('btnAddShelter');
        if (addShelterBtn) {
            addShelterBtn.addEventListener('click', openShelterForm);
        }

        const cancelShelterBtn = document.getElementById('btnCancelShelter');
        if (cancelShelterBtn) {
            cancelShelterBtn.addEventListener('click', closeShelterForm);
        }


                // Wire up the Save buttons (Step 5)
        const saveHospitalBtn = document.getElementById('btnSaveHospital');
        if (saveHospitalBtn) {
            saveHospitalBtn.addEventListener('click', saveHospitalResource);
        }
        const saveShelterBtn = document.getElementById('btnSaveShelter');
        if (saveShelterBtn) {
            saveShelterBtn.addEventListener('click', saveShelterResource);
        }
    }


    // ---------------------------------------------------------
    // 11.6. RESOURCE FORM OPEN / CLOSE / VALIDATE + MAP PLACEMENT
    // ---------------------------------------------------------

    /**
     * Activate map placement mode for the given resource type.
     */
    function activateResourcePlacement(type) {
        // Cancel any previous placement
        cancelResourcePlacement();

        resourcePlacementMode = type;
        resourcePlacementCoords = null;

        // Change map cursor to crosshair
        const mapEl = document.getElementById('aiMap');
        if (mapEl) mapEl.style.cursor = 'crosshair';

        // Show hint in the appropriate form
        if (type === 'hospital') {
            const hint = document.getElementById('hospitalPlacementHint');
            if (hint) {
                hint.style.background = '#dbeafe';
                hint.style.borderColor = '#3b82f6';
                hint.style.color = '#1e40af';
                hint.innerHTML = '<i class="fa-solid fa-crosshairs"></i> <b>Placement Active:</b> Click on the map to place the hospital.';
            }
        } else if (type === 'shelter') {
            const hint = document.getElementById('shelterPlacementHint');
            if (hint) {
                hint.style.background = '#d1fae5';
                hint.style.borderColor = '#10b981';
                hint.style.color = '#065f46';
                hint.innerHTML = '<i class="fa-solid fa-crosshairs"></i> <b>Placement Active:</b> Click on the map to place the shelter.';
            }
        }
    }

    /**
     * Cancel any active resource placement and remove temp marker.
     */
    function cancelResourcePlacement() {
        resourcePlacementMode = null;
        resourcePlacementCoords = null;

        if (resourceTempMarker) {
            window.aiMap.removeLayer(resourceTempMarker);
            resourceTempMarker = null;
        }

        const mapEl = document.getElementById('aiMap');
        if (mapEl) mapEl.style.cursor = '';

        // Restore hint visuals
        const hospHint = document.getElementById('hospitalPlacementHint');
        if (hospHint) {
            hospHint.style.background = '#fef3c7';
            hospHint.style.borderColor = '#f59e0b';
            hospHint.style.color = '#78350f';
            hospHint.innerHTML = '<i class="fa-solid fa-location-dot"></i> <b>Placement Mode:</b> Click on the map to set the hospital location.';
        }
        const shelHint = document.getElementById('shelterPlacementHint');
        if (shelHint) {
            shelHint.style.background = '#fef3c7';
            shelHint.style.borderColor = '#f59e0b';
            shelHint.style.color = '#78350f';
            shelHint.innerHTML = '<i class="fa-solid fa-location-dot"></i> <b>Placement Mode:</b> Click on the map to set the shelter location.';
        }
    }

    /**
     * Handle a map click while placement mode is active.
     * Placed/moves a yellow marker, fills lat/lon in the correct form.
     */
    function handleResourcePlacementClick(e) {
        if (!resourcePlacementMode) return;

        const lat = e.latlng.lat;
        const lng = e.latlng.lng;
        resourcePlacementCoords = { lat, lng };

        // Remove previous temp marker if any
        if (resourceTempMarker) {
            window.aiMap.removeLayer(resourceTempMarker);
        }

        // Create a yellow pulsing marker
        resourceTempMarker = L.marker([lat, lng], {
            icon: L.divIcon({
                className: 'resource-placement-marker',
                html: `<div style="
                    width: 28px; height: 28px;
                    background: #fbbf24;
                    border: 3px solid #ffffff;
                    border-radius: 50%;
                    box-shadow: 0 0 0 4px rgba(251, 191, 36, 0.35), 0 4px 10px rgba(0,0,0,0.3);
                    animation: pulseYellow 1.5s infinite;
                "></div>`,
                iconSize: [28, 28],
                iconAnchor: [14, 14]
            })
        }).addTo(window.aiMap);

        resourceTempMarker.bindTooltip(
            `${lat.toFixed(6)}, ${lng.toFixed(6)}`,
            { permanent: false, direction: 'top', offset: [0, -14] }
        );

        // Fill the correct form and enable its Save button
        if (resourcePlacementMode === 'hospital') {
            const latEl = document.getElementById('res_latitude');
            const lonEl = document.getElementById('res_longitude');
            if (latEl) latEl.value = lat.toFixed(6);
            if (lonEl) lonEl.value = lng.toFixed(6);

            const saveBtn = document.getElementById('btnSaveHospital');
            if (saveBtn) {
                saveBtn.disabled = false;
                saveBtn.style.opacity = '1';
                saveBtn.style.cursor = 'pointer';
                saveBtn.innerHTML = '<i class="fa-solid fa-save"></i> Save Hospital';
            }
        } else if (resourcePlacementMode === 'shelter') {
            const latEl = document.getElementById('res_shelter_latitude');
            const lonEl = document.getElementById('res_shelter_longitude');
            if (latEl) latEl.value = lat.toFixed(6);
            if (lonEl) lonEl.value = lng.toFixed(6);

            const saveBtn = document.getElementById('btnSaveShelter');
            if (saveBtn) {
                saveBtn.disabled = false;
                saveBtn.style.opacity = '1';
                saveBtn.style.cursor = 'pointer';
                saveBtn.innerHTML = '<i class="fa-solid fa-save"></i> Save Shelter';
            }
        }
    }

    /**
     * Inject a keyframe for the pulsing yellow marker (once).
     */
    function injectPulseStyle() {
        if (document.getElementById('resourcePulseStyle')) return;
        const style = document.createElement('style');
        style.id = 'resourcePulseStyle';
        style.textContent = `
            @keyframes pulseYellow {
                0%   { box-shadow: 0 0 0 4px rgba(251,191,36,0.35), 0 4px 10px rgba(0,0,0,0.3); }
                50%  { box-shadow: 0 0 0 8px rgba(251,191,36,0.15), 0 4px 10px rgba(0,0,0,0.3); }
                100% { box-shadow: 0 0 0 4px rgba(251,191,36,0.35), 0 4px 10px rgba(0,0,0,0.3); }
            }
        `;
        document.head.appendChild(style);
    }

    // --- HOSPITAL FORM ---
    function openHospitalForm() {
        // Close shelter form if open
        closeShelterForm();

        const container = document.getElementById('hospitalFormContainer');
        if (container) {
            container.style.display = 'block';
            container.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        const msg = document.getElementById('hospitalFormMessage');
        if (msg) { msg.style.display = 'none'; msg.textContent = ''; }

        activateResourcePlacement('hospital');
    }

    function closeHospitalForm() {
        const container = document.getElementById('hospitalFormContainer');
        if (container) container.style.display = 'none';

        const fields = [
            'res_hospital_name', 'res_contact_number', 'res_address',
            'res_total_beds', 'res_available_beds',
            'res_icu_beds', 'res_available_icu_beds',
            'res_ambulance_count', 'res_latitude', 'res_longitude'
        ];
        fields.forEach(id => {
            const el = document.getElementById(id);
            if (el) el.value = '';
        });

        const typeSel = document.getElementById('res_hospital_type');
        if (typeSel) typeSel.value = 'Government';
        const ambSel = document.getElementById('res_ambulance_available');
        if (ambSel) ambSel.value = 'true';

        const msg = document.getElementById('hospitalFormMessage');
        if (msg) { msg.style.display = 'none'; msg.textContent = ''; }

        // Reset save button
        const saveBtn = document.getElementById('btnSaveHospital');
        if (saveBtn) {
            saveBtn.disabled = true;
            saveBtn.style.opacity = '0.55';
            saveBtn.style.cursor = 'not-allowed';
            saveBtn.innerHTML = '<i class="fa-solid fa-save"></i> Save Hospital (Step 5)';
        }

        if (resourcePlacementMode === 'hospital') {
            cancelResourcePlacement();
        }
    }

    function validateHospitalForm() {
        const name = document.getElementById('res_hospital_name').value.trim();
        const contact = document.getElementById('res_contact_number').value.trim();
        const address = document.getElementById('res_address').value.trim();
        const lat = document.getElementById('res_latitude').value.trim();
        const lon = document.getElementById('res_longitude').value.trim();

        if (!name || name.length < 2) {
            showHospitalFormMessage('Hospital name is required (min 2 characters).', 'error');
            return false;
        }
        if (!contact) {
            showHospitalFormMessage('Contact number is required.', 'error');
            return false;
        }
        if (!address) {
            showHospitalFormMessage('Address is required.', 'error');
            return false;
        }
        if (!lat || !lon) {
            showHospitalFormMessage('Click on the map to set the hospital location.', 'error');
            return false;
        }

        showHospitalFormMessage('', 'none');
        return true;
    }

    function showHospitalFormMessage(text, type) {
        const msg = document.getElementById('hospitalFormMessage');
        if (!msg) return;
        if (type === 'none' || !text) {
            msg.style.display = 'none';
            msg.textContent = '';
            return;
        }
        msg.style.display = 'block';
        msg.textContent = text;
        msg.style.color = type === 'error' ? '#dc2626' : '#059669';
    }

    // --- SHELTER FORM ---
    function openShelterForm() {
        // Close hospital form if open
        closeHospitalForm();

        const container = document.getElementById('shelterFormContainer');
        if (container) {
            container.style.display = 'block';
            container.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
        const msg = document.getElementById('shelterFormMessage');
        if (msg) { msg.style.display = 'none'; msg.textContent = ''; }

        activateResourcePlacement('shelter');
    }

    function closeShelterForm() {
        const container = document.getElementById('shelterFormContainer');
        if (container) container.style.display = 'none';

        const fields = [
            'res_shelter_name', 'res_shelter_contact_number', 'res_shelter_address',
            'res_total_capacity', 'res_available_capacity',
            'res_total_rooms', 'res_available_rooms',
            'res_shelter_latitude', 'res_shelter_longitude'
        ];
        fields.forEach(id => {
            const el = document.getElementById(id);
            if (el) el.value = '';
        });

        const typeSel = document.getElementById('res_shelter_type');
        if (typeSel) typeSel.value = 'Relief Camp';
        const foodSel = document.getElementById('res_food_status');
        if (foodSel) foodSel.value = 'Available';
        const waterSel = document.getElementById('res_water_status');
        if (waterSel) waterSel.value = 'Available';
        const sanSel = document.getElementById('res_sanitation_status');
        if (sanSel) sanSel.value = 'Available';
        const opSel = document.getElementById('res_operational_status');
        if (opSel) opSel.value = 'ACTIVE';
        const medSel = document.getElementById('res_medical_aid');
        if (medSel) medSel.value = 'true';
        const powSel = document.getElementById('res_power_backup');
        if (powSel) powSel.value = 'true';

        const msg = document.getElementById('shelterFormMessage');
        if (msg) { msg.style.display = 'none'; msg.textContent = ''; }

        if (resourcePlacementMode === 'shelter') {
            cancelResourcePlacement();
        }
    }

    function validateShelterForm() {
        const name = document.getElementById('res_shelter_name').value.trim();
        const contact = document.getElementById('res_shelter_contact_number').value.trim();
        const address = document.getElementById('res_shelter_address').value.trim();
        const lat = document.getElementById('res_shelter_latitude').value.trim();
        const lon = document.getElementById('res_shelter_longitude').value.trim();

        if (!name || name.length < 2) {
            showShelterFormMessage('Shelter name is required (min 2 characters).', 'error');
            return false;
        }
        if (!contact) {
            showShelterFormMessage('Contact number is required.', 'error');
            return false;
        }
        if (!address) {
            showShelterFormMessage('Address is required.', 'error');
            return false;
        }
        if (!lat || !lon) {
            showShelterFormMessage('Click on the map to set the shelter location.', 'error');
            return false;
        }

        showShelterFormMessage('', 'none');
        return true;
    }

    function showShelterFormMessage(text, type) {
        const msg = document.getElementById('shelterFormMessage');
        if (!msg) return;
        if (type === 'none' || !text) {
            msg.style.display = 'none';
            msg.textContent = '';
            return;
        }
        msg.style.display = 'block';
        msg.textContent = text;
        msg.style.color = type === 'error' ? '#dc2626' : '#059669';
    }


        // ---------------------------------------------------------
    // 11.7. RESOURCE SAVE FUNCTIONS (Step 5)
    // ---------------------------------------------------------

    // ============================================================
    // DIRECT-APPROVED RESOURCE SAVE (Phase G)
    // ============================================================

    async function saveHospitalResource() {
        if (!validateHospitalForm()) return;

        const lat = parseFloat(document.getElementById('res_latitude').value);
        const lon = parseFloat(document.getElementById('res_longitude').value);

        const payload = {
            hospital_name: document.getElementById('res_hospital_name').value.trim(),
            hospital_type: document.getElementById('res_hospital_type').value,
            contact_number: document.getElementById('res_contact_number').value.trim(),
            address: document.getElementById('res_address').value.trim(),
            total_beds: parseInt(document.getElementById('res_total_beds').value, 10) || 0,
            available_beds: parseInt(document.getElementById('res_available_beds').value, 10) || 0,
            icu_beds: parseInt(document.getElementById('res_icu_beds').value, 10) || 0,
            available_icu_beds: parseInt(document.getElementById('res_available_icu_beds').value, 10) || 0,
            ambulance_count: parseInt(document.getElementById('res_ambulance_count').value, 10) || 0,
            ambulance_available: document.getElementById('res_ambulance_available').value === 'true',
            latitude: lat,
            longitude: lon
        };

        const saveBtn = document.getElementById('btnSaveHospital');
        const origHtml = saveBtn.innerHTML;
        saveBtn.disabled = true;
        saveBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';

        try {
            const res = await fetch('http://127.0.0.1:8000/api/v1/ai-routing/resources/hospitals', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                const detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail || err);
                throw new Error(detail || `Server error ${res.status}`);
            }

            const data = await res.json();

            showHospitalFormMessage(
                `✅ Hospital "${data.hospital_name}" saved as APPROVED (ID: ${data.hospital_id}).`,
                'success'
            );

            if (resourceTempMarker) {
                window.aiMap.removeLayer(resourceTempMarker);
                resourceTempMarker = null;
            }

            addApprovedHospitalMarker({
                id: data.hospital_id,
                hospital_name: data.hospital_name,
                latitude: lat,
                longitude: lon,
                total_beds: payload.total_beds,
                available_beds: payload.available_beds,
                icu_beds: payload.icu_beds,
                available_icu_beds: payload.available_icu_beds,
                ambulance_count: payload.ambulance_count,
                ambulance_available: payload.ambulance_available,
                contact_number: payload.contact_number,
                address: payload.address
            });

            addApprovedResourceToList('hospital', {
                id: data.hospital_id,
                name: data.hospital_name,
                total_beds: payload.total_beds,
                available_beds: payload.available_beds,
                icu_beds: payload.icu_beds,
                available_icu_beds: payload.available_icu_beds,
                ambulance_count: payload.ambulance_count,
                ambulance_available: payload.ambulance_available
            });

            setTimeout(() => closeHospitalForm(), 1500);

        } catch (error) {
            showHospitalFormMessage('Save failed: ' + error.message, 'error');
            saveBtn.disabled = false;
            saveBtn.innerHTML = origHtml;
        }
    }

    async function saveShelterResource() {
        if (!validateShelterForm()) return;

        const lat = parseFloat(document.getElementById('res_shelter_latitude').value);
        const lon = parseFloat(document.getElementById('res_shelter_longitude').value);

        const payload = {
            shelter_name: document.getElementById('res_shelter_name').value.trim(),
            shelter_type: document.getElementById('res_shelter_type').value,
            contact_number: document.getElementById('res_shelter_contact_number').value.trim(),
            address: document.getElementById('res_shelter_address').value.trim(),
            total_capacity: parseInt(document.getElementById('res_total_capacity').value, 10) || 0,
            available_capacity: parseInt(document.getElementById('res_available_capacity').value, 10) || 0,
            total_rooms: parseInt(document.getElementById('res_total_rooms').value, 10) || 0,
            available_rooms: parseInt(document.getElementById('res_available_rooms').value, 10) || 0,
            food_status: document.getElementById('res_food_status').value,
            water_status: document.getElementById('res_water_status').value,
            sanitation_status: document.getElementById('res_sanitation_status').value,
            operational_status: document.getElementById('res_operational_status').value,
            medical_aid: document.getElementById('res_medical_aid').value === 'true',
            power_backup: document.getElementById('res_power_backup').value === 'true',
            latitude: lat,
            longitude: lon
        };

        const saveBtn = document.getElementById('btnSaveShelter');
        const origHtml = saveBtn.innerHTML;
        saveBtn.disabled = true;
        saveBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';

        try {
            const res = await fetch('http://127.0.0.1:8000/api/v1/ai-routing/resources/shelters', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                const detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail || err);
                throw new Error(detail || `Server error ${res.status}`);
            }

            const data = await res.json();

            showShelterFormMessage(
                `✅ Shelter "${data.shelter_name}" saved as APPROVED (ID: ${data.shelter_id}).`,
                'success'
            );

            if (resourceTempMarker) {
                window.aiMap.removeLayer(resourceTempMarker);
                resourceTempMarker = null;
            }

            addApprovedShelterMarker({
                id: data.shelter_id,
                shelter_name: data.shelter_name,
                latitude: lat,
                longitude: lon,
                total_capacity: payload.total_capacity,
                available_capacity: payload.available_capacity,
                total_rooms: payload.total_rooms,
                available_rooms: payload.available_rooms,
                food_status: payload.food_status,
                water_status: payload.water_status,
                contact_number: payload.contact_number,
                address: payload.address
            });

            addApprovedResourceToList('shelter', {
                id: data.shelter_id,
                name: data.shelter_name,
                total_capacity: payload.total_capacity,
                available_capacity: payload.available_capacity,
                total_rooms: payload.total_rooms,
                available_rooms: payload.available_rooms,
                food_status: payload.food_status,
                water_status: payload.water_status
            });

            setTimeout(() => closeShelterForm(), 1500);

        } catch (error) {
            showShelterFormMessage('Save failed: ' + error.message, 'error');
            saveBtn.disabled = false;
            saveBtn.innerHTML = origHtml;
        }
    }

    function addApprovedHospitalMarker(h) {
        const marker = L.marker([h.latitude, h.longitude], {
            icon: L.divIcon({
                className: 'custom-icon',
                html: `<div style="
                    background: #06b6d4;
                    width: 32px; height: 32px;
                    border-radius: 50%;
                    border: 3px solid #ffffff;
                    display: flex; align-items: center; justify-content: center;
                    color: #ffffff;
                    font-size: 15px;
                    box-shadow: 0 3px 8px rgba(0,0,0,0.35);
                "><i class="fa-solid fa-hospital"></i></div>`,
                iconSize: [32, 32],
                iconAnchor: [16, 16]
            })
        }).addTo(window.aiMap);

        marker.bindPopup(`
            <div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 220px;">
                <b style="color:#06b6d4;"><i class="fa-solid fa-hospital"></i> ${escapeHtml(h.hospital_name)}</b>
                <span style="background:#d1fae5; color:#065f46; font-size:10px; padding:2px 6px; border-radius:10px; font-weight:700; margin-left:4px;">✓ APPROVED</span>
                <hr style="margin:6px 0;">
                <b>Beds:</b> ${h.available_beds ?? 0} available / ${h.total_beds} total<br>
                <b>ICU:</b> ${h.available_icu_beds ?? 0} available / ${h.icu_beds} total<br>
                <b>Ambulances:</b> Fleet ${h.ambulance_count} · ${h.ambulance_available ? 'Available' : 'None available'}<br>
                <b>Contact:</b> ${escapeHtml(h.contact_number || '-')}<br>
                <b>Address:</b> ${escapeHtml(h.address || '-')}<br>
                <b>DB ID:</b> ${h.id}
            </div>
        `);
    }

    function addApprovedShelterMarker(s) {
        const marker = L.marker([s.latitude, s.longitude], {
            icon: L.divIcon({
                className: 'custom-icon',
                html: `<div style="
                    background: #065f46;
                    width: 32px; height: 32px;
                    border-radius: 50%;
                    border: 3px solid #ffffff;
                    display: flex; align-items: center; justify-content: center;
                    color: #ffffff;
                    font-size: 15px;
                    box-shadow: 0 3px 8px rgba(0,0,0,0.35);
                "><i class="fa-solid fa-house-chimney"></i></div>`,
                iconSize: [32, 32],
                iconAnchor: [16, 16]
            })
        }).addTo(window.aiMap);

        marker.bindPopup(`
            <div style="font-family: Inter, sans-serif; font-size: 12px; min-width: 220px;">
                <b style="color:#065f46;"><i class="fa-solid fa-house-chimney"></i> ${escapeHtml(s.shelter_name)}</b>
                <span style="background:#d1fae5; color:#065f46; font-size:10px; padding:2px 6px; border-radius:10px; font-weight:700; margin-left:4px;">✓ APPROVED</span>
                <hr style="margin:6px 0;">
                <b>Capacity:</b> ${s.available_capacity ?? 0} available / ${s.total_capacity} total<br>
                <b>Rooms:</b> ${s.available_rooms ?? 0} available / ${s.total_rooms} total<br>
                <b>Food:</b> ${s.food_status} · <b>Water:</b> ${s.water_status}<br>
                <b>Contact:</b> ${escapeHtml(s.contact_number || '-')}<br>
                <b>Address:</b> ${escapeHtml(s.address || '-')}<br>
                <b>DB ID:</b> ${s.id}
            </div>
        `);
    }

    function addApprovedResourceToList(type, data) {
        const listEl = document.getElementById('resourceList');
        if (!listEl) return;

        const placeholder = listEl.querySelector('p');
        if (placeholder && placeholder.textContent.includes('No approved resources')) {
            listEl.innerHTML = '';
        }

        const isHosp = type === 'hospital';
        const color = isHosp ? '#06b6d4' : '#065f46';
        const iconClass = isHosp ? 'fa-hospital' : 'fa-house-chimney';
        const name = data.name;

        const card = document.createElement('div');
        card.style.cssText = `
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-left: 3px solid #10b981;
            border-radius: 6px;
            padding: 10px;
        `;

        if (isHosp) {
            const occupiedBeds = (data.total_beds || 0) - (data.available_beds || 0);
            const occupiedICU = (data.icu_beds || 0) - (data.available_icu_beds || 0);
            card.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:6px;">
                    <div style="font-weight:700; font-size:12px; color:${color};">
                        <i class="fa-solid ${iconClass}"></i> ${escapeHtml(name)}
                    </div>
                    <span style="background:#d1fae5; color:#065f46; font-size:9.5px; padding:2px 6px; border-radius:10px; font-weight:700; white-space:nowrap;">✓ APPROVED</span>
                </div>
                <div style="font-size:10.5px; color:#475569; margin-top:6px; line-height:1.6;">
                    <div><b>Beds:</b> ${data.available_beds || 0} avail / ${data.total_beds || 0} total · ${occupiedBeds} occupied</div>
                    <div><b>ICU:</b> ${data.available_icu_beds || 0} avail / ${data.icu_beds || 0} total · ${occupiedICU} occupied</div>
                    <div><b>Ambulances:</b> Fleet ${data.ambulance_count || 0} · ${data.ambulance_available ? 'Available' : 'None'}</div>
                </div>
                <div style="font-size:10px; color:#94a3b8; margin-top:4px;">ID: ${data.id}</div>
            `;
        } else {
            const occupiedCap = (data.total_capacity || 0) - (data.available_capacity || 0);
            const occupiedRooms = (data.total_rooms || 0) - (data.available_rooms || 0);
            card.innerHTML = `
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:6px;">
                    <div style="font-weight:700; font-size:12px; color:${color};">
                        <i class="fa-solid ${iconClass}"></i> ${escapeHtml(name)}
                    </div>
                    <span style="background:#d1fae5; color:#065f46; font-size:9.5px; padding:2px 6px; border-radius:10px; font-weight:700; white-space:nowrap;">✓ APPROVED</span>
                </div>
                <div style="font-size:10.5px; color:#475569; margin-top:6px; line-height:1.6;">
                    <div><b>Capacity:</b> ${data.available_capacity || 0} avail / ${data.total_capacity || 0} total · ${occupiedCap} occupied</div>
                    <div><b>Rooms:</b> ${data.available_rooms || 0} avail / ${data.total_rooms || 0} total · ${occupiedRooms} occupied</div>
                    <div><b>Food:</b> ${data.food_status} · <b>Water:</b> ${data.water_status}</div>
                </div>
                <div style="font-size:10px; color:#94a3b8; margin-top:4px;">ID: ${data.id}</div>
            `;
        }

        listEl.appendChild(card);
    }





   async function loadApprovedResources() {
        const listEl = document.getElementById('resourceList');
        if (listEl) {
            listEl.innerHTML = '<p style="font-size:11.5px; color:#94a3b8; text-align:center; padding:12px;"><i class="fa-solid fa-spinner fa-spin"></i> Loading approved resources...</p>';
        }

        try {
            // 1. Fetch approved hospitals
            const hRes = await fetch('http://127.0.0.1:8000/api/v1/hospitals/approved');
            const hospitals = hRes.ok ? await hRes.json() : [];

            // 2. Fetch approved shelters
            const sRes = await fetch('http://127.0.0.1:8000/api/v1/shelters/approved');
            const shelters = sRes.ok ? await sRes.json() : [];

            // Clear the loading placeholder
            if (listEl) listEl.innerHTML = '';

            // 3. Draw all approved hospitals
            hospitals.forEach(h => {
                addApprovedHospitalMarker({
                    id: h.id,
                    hospital_name: h.hospital_name,
                    latitude: parseFloat(h.latitude),
                    longitude: parseFloat(h.longitude),
                    total_beds: h.total_beds || 0,
                    available_beds: h.available_beds || 0,
                    icu_beds: h.icu_beds || 0,
                    available_icu_beds: h.available_icu_beds || 0,
                    ambulance_count: h.ambulance_count || 0,
                    ambulance_available: h.ambulance_available === true || h.ambulance_available === 1,
                    contact_number: h.contact_number,
                    address: h.address
                });
                addApprovedResourceToList('hospital', {
                    id: h.id,
                    name: h.hospital_name,
                    total_beds: h.total_beds || 0,
                    available_beds: h.available_beds || 0,
                    icu_beds: h.icu_beds || 0,
                    available_icu_beds: h.available_icu_beds || 0,
                    ambulance_count: h.ambulance_count || 0,
                    ambulance_available: h.ambulance_available === true || h.ambulance_available === 1
                });
            });

            // 4. Draw all approved shelters
            shelters.forEach(s => {
                addApprovedShelterMarker({
                    id: s.id,
                    shelter_name: s.shelter_name,
                    latitude: parseFloat(s.latitude),
                    longitude: parseFloat(s.longitude),
                    total_capacity: s.total_capacity || 0,
                    available_capacity: s.available_capacity || 0,
                    total_rooms: s.total_rooms || 0,
                    available_rooms: s.available_rooms || 0,
                    food_status: s.food_status || 'Available',
                    water_status: s.water_status || 'Available',
                    contact_number: s.contact_number,
                    address: s.address
                });
                addApprovedResourceToList('shelter', {
                    id: s.id,
                    name: s.shelter_name,
                    total_capacity: s.total_capacity || 0,
                    available_capacity: s.available_capacity || 0,
                    total_rooms: s.total_rooms || 0,
                    available_rooms: s.available_rooms || 0,
                    food_status: s.food_status || 'Available',
                    water_status: s.water_status || 'Available'
                });
            });

            // 5. If nothing was loaded, show placeholder
            if (hospitals.length === 0 && shelters.length === 0) {
                if (listEl) {
                    listEl.innerHTML = '<p style="font-size:11.5px; color:#94a3b8; text-align:center; font-style:italic; padding:12px; background:#f8fafc; border-radius:6px; border:1px dashed #cbd5e1;">No approved resources in the database yet.</p>';
                }
            }

        } catch (error) {
            console.error('Failed to load approved resources:', error);
            if (listEl) {
                listEl.innerHTML = '<p style="font-size:11.5px; color:#ef4444; text-align:center; padding:12px;">⚠ Failed to load resources: ' + escapeHtml(error.message) + '</p>';
            }
        }
    }


    
    // ---------------------------------------------------------
    // 12. WIRE UP
    // ---------------------------------------------------------
    // ---------------------------------------------------------
    // 12. WIRE UP
    // ---------------------------------------------------------
    document.addEventListener('DOMContentLoaded', function () {
        initMap();

        makeAreaSectionCollapsible();
        buildResourceSection();

        loadApprovedResources();

        renderAreaList();
        loadAreasFromDatabase();
        loadDisastersFromDatabase();

        dom.saveBtn.addEventListener('click', handleSaveArea);
        dom.clearBtn.addEventListener('click', handleClearForm);
    });

})();  


    // ============================================================
    // STEP 6: LOAD ALL APPROVED RESOURCES FROM DATABASE ON PAGE LOAD
    // ============================================================

 