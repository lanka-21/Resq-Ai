/* =========================================================
   AI-FEATURED ROUTING — DEDICATED GIS ROUTING SCREEN (SCREEN 2)
   Isolated from Screen 1 dashboard and completely independent of main ResQAI GIS.
   ========================================================= */

(function () {
    'use strict';

    const API_BASE = 'http://127.0.0.1:8000/api/v1/ai-routing';
    const SHIVAMOGGA_CENTER = [13.93157, 75.56791];

    const HOSPITAL_PALETTE = ['#0284c7', '#2563eb', '#7c3aed', '#0891b2', '#4f46e5', '#0369a1'];
    const SHELTER_PALETTE = ['#059669', '#10b981', '#0d9488', '#16a34a', '#15803d', '#047857'];

    const RESOURCE_LABELS = {
        general_beds: 'General Beds',
        icu_beds: 'ICU Beds',
        ambulances: 'Ambulances',
        medical_staff: 'Medical Staff',
        shelter_spots: 'Shelter Spots',
    };

    let currentDisasterId = null;
    let currentData = null;
    let gisMap = null;
    let activeAbortController = null;
    let activeRequestSeq = 0;

    let layerGroups = {
        coverage: null,
        areas: null,
        disaster: null,
        blockedRoads: null,
        origins: null,
        facilities: null,
        routes: null,
        altRoutes: null,
    };

    // Map routeKey -> { layerGroup, altLayer, bounds, marker, facility }
    let routeRegistry = new Map();

    function escapeHtml(str) {
        if (str === null || str === undefined) return '';
        const div = document.createElement('div');
        div.textContent = String(str);
        return div.innerHTML;
    }

    function getScreenEl() {
        return document.getElementById('gisRoutingScreen');
    }

    function getDashboardEl() {
        return document.getElementById('dashboardView');
    }

    function destroyGisMap() {
        if (gisMap) {
            try {
                gisMap.remove();
            } catch (e) {
                console.warn('GIS map cleanup warning:', e);
            }
            gisMap = null;
        }
        Object.keys(layerGroups).forEach(k => {
            layerGroups[k] = null;
        });
        routeRegistry.clear();
    }

    function buildScreenShell() {
        const screen = getScreenEl();
        if (!screen) return;

        screen.innerHTML = `
            <header class="gis-header">
                <div class="gis-header-left">
                    <span class="gis-header-badge">
                        <i class="fa-solid fa-route"></i> GIS Road-Network Routing
                    </span>
                    <div class="gis-header-title">
                        <strong id="gisHeaderDisasterName">Loading disaster...</strong>
                        <span id="gisHeaderSub">OSMnx street-level routing powered by Phase E &amp; Phase H intelligence</span>
                    </div>
                </div>

                <div class="gis-header-controls">
                    <div class="gis-control-group" title="Local OSMnx road-network buffer around saved areas">
                        <label for="gisBufferSelect">Buffer:</label>
                        <select id="gisBufferSelect">
                            <option value="1000">1.0 km</option>
                            <option value="1500" selected>1.5 km</option>
                            <option value="2000">2.0 km</option>
                        </select>
                    </div>

                    <div class="gis-control-group">
                        <label class="gis-control-check" title="Compute penalized secondary road branches when available">
                            <input type="checkbox" id="gisAltPathsToggle">
                            <span>Alt Paths</span>
                        </label>
                    </div>

                    <button id="gisRecomputeBtn" class="gis-btn gis-btn-recompute">
                        <i class="fa-solid fa-rotate"></i> Recompute
                    </button>

                    <button id="gisBackToDashboardBtn" class="gis-btn gis-btn-back">
                        <i class="fa-solid fa-arrow-left"></i> CANCEL / BACK TO DASHBOARD
                    </button>
                </div>
            </header>

            <div class="gis-body">
                <aside class="gis-sidebar" id="gisSidebarContent">
                    <div class="gis-section-card">
                        <div class="gis-section-title">Initializing GIS routing view...</div>
                    </div>
                </aside>

                <main class="gis-map-pane">
                    <div id="gisRoutingMap"></div>

                    <div id="gisLoadingOverlay" class="gis-loading-overlay">
                        <div class="gis-loading-card">
                            <i class="fa-solid fa-spinner fa-spin"></i>
                            <h4>Building Street-Level GIS Routes</h4>
                            <p>Loading cached local OSMnx road network for saved areas, applying blocked-road checks, and computing Phase H facility routes...</p>
                        </div>
                    </div>

                    <div class="gis-map-legend">
                        <div class="gis-legend-title"><i class="fa-solid fa-map-location-dot"></i> GIS Routing Legend</div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-swatch" style="background: rgba(220,38,38,0.25); border: 2px solid #dc2626;"></span>
                            <span>Disaster Boundary</span>
                        </div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-swatch" style="background: rgba(16,185,129,0.18); border: 2px solid #10b981;"></span>
                            <span>Affected Geographical Area</span>
                        </div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-swatch" style="background: transparent; border: 2px dashed #475569;"></span>
                            <span>Local Road Network Coverage Buffer</span>
                        </div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-swatch" style="background: rgba(153,27,27,0.55); border: 2px solid #7f1d1d;"></span>
                            <span>Blocked Road / Obstacle</span>
                        </div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-line" style="background: #2563eb;"></span>
                            <span>Hospital Street Route</span>
                        </div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-line" style="background: #059669;"></span>
                            <span>Shelter Street Route</span>
                        </div>
                        <div class="gis-legend-row">
                            <span class="gis-legend-line" style="background: #a855f7; border-top: 1px dashed #a855f7;"></span>
                            <span>Alternative Route Branch</span>
                        </div>
                    </div>
                </main>
            </div>
        `;

        document.getElementById('gisBackToDashboardBtn').addEventListener('click', closeGisRoutingScreen);
        document.getElementById('gisRecomputeBtn').addEventListener('click', () => {
            if (currentDisasterId !== null) {
                fetchAndRenderRoutes(currentDisasterId);
            }
        });
    }

    function initGisMap() {
        destroyGisMap();

        gisMap = L.map('gisRoutingMap', {
            center: SHIVAMOGGA_CENTER,
            zoom: 14,
            minZoom: 10,
            maxZoom: 19,
            zoomControl: true,
        });

        L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors, HOT | Local OSMnx Graph',
            maxZoom: 19,
        }).addTo(gisMap);

        layerGroups.coverage = L.layerGroup().addTo(gisMap);
        layerGroups.areas = L.layerGroup().addTo(gisMap);
        layerGroups.disaster = L.layerGroup().addTo(gisMap);
        layerGroups.blockedRoads = L.layerGroup().addTo(gisMap);
        layerGroups.altRoutes = L.layerGroup().addTo(gisMap);
        layerGroups.routes = L.layerGroup().addTo(gisMap);
        layerGroups.origins = L.layerGroup().addTo(gisMap);
        layerGroups.facilities = L.layerGroup().addTo(gisMap);
    }

    async function openGisRoutingScreen(disasterId) {
        currentDisasterId = parseInt(disasterId, 10);
        if (!currentDisasterId) return;

        const dashboard = getDashboardEl();
        const screen = getScreenEl();
        if (!screen) return;

        if (dashboard) {
            dashboard.style.display = 'none';
        }
        screen.classList.remove('gis-screen-hidden');

        buildScreenShell();
        initGisMap();

        // Ensure Leaflet calculates container dimensions cleanly after display toggle
        setTimeout(() => {
            if (gisMap) gisMap.invalidateSize();
        }, 60);

        await fetchAndRenderRoutes(currentDisasterId);
    }

    function closeGisRoutingScreen() {
        activeRequestSeq++;
        if (activeAbortController) {
            activeAbortController.abort();
            activeAbortController = null;
        }
        destroyGisMap();
        currentData = null;
        currentDisasterId = null;

        const screen = getScreenEl();
        if (screen) {
            screen.classList.add('gis-screen-hidden');
            screen.innerHTML = '';
        }

        const dashboard = getDashboardEl();
        if (dashboard) {
            dashboard.style.display = '';
        }

        // Restore Screen 1 Leaflet canvas cleanly without reloading or clearing state
        if (window.aiMap) {
            setTimeout(() => {
                window.aiMap.invalidateSize();
            }, 60);
        }
    }

    async function fetchAndRenderRoutes(disasterId) {
        if (activeAbortController) {
            activeAbortController.abort();
        }
        const requestSeq = ++activeRequestSeq;
        const controller = new AbortController();
        activeAbortController = controller;

        const overlay = document.getElementById('gisLoadingOverlay');
        const recomputeBtn = document.getElementById('gisRecomputeBtn');
        const bufferSelect = document.getElementById('gisBufferSelect');
        const altToggle = document.getElementById('gisAltPathsToggle');

        const bufferMeters = bufferSelect ? parseFloat(bufferSelect.value) : 1500;
        const includeAlt = altToggle ? altToggle.checked : false;

        if (overlay) overlay.style.display = 'flex';
        if (recomputeBtn) {
            recomputeBtn.disabled = true;
            recomputeBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Routing...';
        }

        try {
            const res = await fetch(`${API_BASE}/gis-route`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                signal: controller.signal,
                body: JSON.stringify({
                    disaster_id: disasterId,
                    buffer_meters: bufferMeters,
                    include_alternative_paths: includeAlt,
                    force_refresh_network: false,
                }),
            });

            if (requestSeq !== activeRequestSeq || currentDisasterId !== disasterId) {
                return;
            }

            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `Server error ${res.status}`);
            }

            const data = await res.json();
            if (requestSeq !== activeRequestSeq || currentDisasterId !== disasterId) {
                return;
            }
            currentData = data;
            renderGisResult(data);
        } catch (err) {
            if (err && err.name === 'AbortError') {
                return;
            }
            if (requestSeq !== activeRequestSeq || currentDisasterId !== disasterId) {
                return;
            }
            const sidebar = document.getElementById('gisSidebarContent');
            if (sidebar) {
                sidebar.innerHTML = `
                    <div style="background:#fee2e2; border:1px solid #fca5a5; color:#991b1b; padding:14px; border-radius:8px; font-size:12.5px; line-height:1.5;">
                        <strong><i class="fa-solid fa-circle-exclamation"></i> GIS Routing Failed</strong>
                        <p style="margin-top:6px;">${escapeHtml(err.message)}</p>
                    </div>
                `;
            }
        } finally {
            if (activeAbortController === controller) {
                activeAbortController = null;
            }
            if (requestSeq === activeRequestSeq) {
                if (overlay) overlay.style.display = 'none';
                if (recomputeBtn) {
                    recomputeBtn.disabled = false;
                    recomputeBtn.innerHTML = '<i class="fa-solid fa-rotate"></i> Recompute';
                }
            }
        }
    }

    function clearMapLayers() {
        Object.values(layerGroups).forEach(group => {
            if (group) group.clearLayers();
        });
        routeRegistry.clear();
    }

    function formatResourceChips(resources) {
        return (resources || []).map(r => {
            const label = RESOURCE_LABELS[r.resource_type] || r.resource_type;
            return `<span class="gis-resource-chip">${escapeHtml(label)}: <b>+${r.allocated_quantity}</b></span>`;
        }).join('');
    }

    function formatResourceLines(resources) {
        return (resources || []).map(r => {
            const label = RESOURCE_LABELS[r.resource_type] || r.resource_type;
            return `• ${escapeHtml(label)}: <b>+${r.allocated_quantity}</b> (cap ${r.facility_capacity_before} → ${r.facility_capacity_after})`;
        }).join('<br>');
    }

    function buildFacilityIcon(ftype, status, color) {
        const isHosp = ftype === 'hospital';
        const iconCls = isHosp ? 'fa-hospital' : 'fa-house-chimney';
        const bg = status === 'routed' ? color : (status === 'excluded_out_of_coverage' ? '#d97706' : '#dc2626');
        const borderStyle = status === 'routed' ? '3px solid #ffffff' : '3px dashed #fef08a';
        const opacity = status === 'routed' ? '1' : '0.88';

        return L.divIcon({
            className: 'gis-facility-marker',
            html: `<div style="
                background: ${bg};
                width: 30px; height: 30px;
                border-radius: 50%;
                border: ${borderStyle};
                opacity: ${opacity};
                display: flex; align-items: center; justify-content: center;
                color: #ffffff;
                font-size: 13px;
                box-shadow: 0 3px 10px rgba(0,0,0,0.38);
            "><i class="fa-solid ${iconCls}"></i></div>`,
            iconSize: [30, 30],
            iconAnchor: [15, 15],
        });
    }

    function buildOriginIcon(areaName) {
        return L.divIcon({
            className: 'gis-origin-marker',
            html: `<div style="
                background: #f59e0b;
                width: 24px; height: 24px;
                border-radius: 50%;
                border: 3px solid #1e293b;
                display: flex; align-items: center; justify-content: center;
                color: #1e293b;
                font-size: 11px;
                font-weight: 800;
                box-shadow: 0 0 0 4px rgba(245, 158, 11, 0.35), 0 3px 8px rgba(0,0,0,0.35);
            " title="Origin: ${escapeHtml(areaName)}"><i class="fa-solid fa-location-crosshairs"></i></div>`,
            iconSize: [24, 24],
            iconAnchor: [12, 12],
        });
    }

    function renderGisResult(data) {
        clearMapLayers();

        // Update Header
        const titleEl = document.getElementById('gisHeaderDisasterName');
        const subEl = document.getElementById('gisHeaderSub');
        if (titleEl) {
            const extra = [
                data.disaster_type,
                data.disaster_magnitude ? `M${data.disaster_magnitude}` : null,
                data.disaster_severity || null,
            ].filter(Boolean).join(' · ');
            titleEl.textContent = `${data.incident_name} (${extra})`;
        }
        if (subEl) {
            subEl.textContent = `Local OSMnx Graph: ${data.network.node_count} nodes · ${data.network.edge_count} edges · ${data.network.total_road_length_km} km (${data.network.cache_hit ? 'Cached' : 'Downloaded'})`;
        }

        const focusBounds = L.latLngBounds([]);

        // 1. Coverage Buffer Polygon
        if (data.network && data.network.coverage_polygon_geojson) {
            const covLayer = L.geoJSON(data.network.coverage_polygon_geojson, {
                style: {
                    color: '#475569',
                    weight: 2,
                    dashArray: '6, 6',
                    fillColor: '#94a3b8',
                    fillOpacity: 0.05,
                },
            });
            covLayer.bindTooltip(
                `Local Road Coverage (${(data.network.buffer_meters / 1000).toFixed(2)} km buffer around ${data.network.areas_included.join(', ')})`,
                { sticky: true }
            );
            covLayer.addTo(layerGroups.coverage);
        }

        // 2. Disaster Polygon
        if (data.disaster_polygon_geojson) {
            const disLayer = L.geoJSON(data.disaster_polygon_geojson, {
                style: {
                    color: '#dc2626',
                    weight: 2.5,
                    fillColor: '#dc2626',
                    fillOpacity: 0.2,
                },
            });
            disLayer.bindTooltip(`Disaster: ${escapeHtml(data.incident_name)} (${data.disaster_type})`, { sticky: true });
            disLayer.addTo(layerGroups.disaster);
            if (disLayer.getBounds().isValid()) focusBounds.extend(disLayer.getBounds());
        }

        // 3. Blocked Roads
        (data.blocked_roads || []).forEach(b => {
            const blkLayer = L.geoJSON(b.polygon_geojson, {
                style: {
                    color: '#7f1d1d',
                    weight: 2,
                    fillColor: '#991b1b',
                    fillOpacity: 0.45,
                },
            });
            blkLayer.bindPopup(`
                <div style="font-size:12px;">
                    <b style="color:#991b1b;"><i class="fa-solid fa-road-barrier"></i> Blocked Road Obstacle</b><br>
                    <b>Reason:</b> ${escapeHtml(b.reason || 'Road obstacle')}<br>
                    <b>Graph Edges Excluded:</b> ${b.edges_blocked_count}
                </div>
            `);
            blkLayer.addTo(layerGroups.blockedRoads);
        });

        // 4. Affected Areas, Origins, Routes, and Facilities
        let hospColorIdx = 0;
        let shelterColorIdx = 0;

        (data.areas || []).forEach(area => {
            if (area.area_polygon_geojson) {
                const areaLayer = L.geoJSON(area.area_polygon_geojson, {
                    style: {
                        color: '#10b981',
                        weight: 2.5,
                        fillColor: '#10b981',
                        fillOpacity: 0.14,
                    },
                });
                areaLayer.bindTooltip(
                    `<b>${escapeHtml(area.area_name)}</b> · ${area.intersection_percentage}% overlap · ${area.estimated_affected_population} affected`,
                    { sticky: true }
                );
                areaLayer.addTo(layerGroups.areas);
                if (areaLayer.getBounds().isValid()) focusBounds.extend(areaLayer.getBounds());
            }

            if (area.origin_point && area.origin_point.snapped_lat !== null && area.origin_point.snapped_lon !== null) {
                const op = area.origin_point;
                const originMarker = L.marker([op.snapped_lat, op.snapped_lon], {
                    icon: buildOriginIcon(area.area_name),
                    zIndexOffset: 500,
                });
                originMarker.bindPopup(`
                    <div style="font-size:12px; min-width:210px;">
                        <b style="color:#b45309;"><i class="fa-solid fa-location-crosshairs"></i> Road Access Origin: ${escapeHtml(area.area_name)}</b>
                        <hr style="margin:5px 0;">
                        <b>Method:</b> ${escapeHtml(op.selection_method || '-')}<br>
                        <b>OSM Node ID:</b> ${op.node_id}<br>
                        <b>Snap Offset:</b> ${op.snap_distance_m ?? '-'} m<br>
                        <b>Coordinates:</b> ${op.snapped_lat}, ${op.snapped_lon}
                    </div>
                `);
                originMarker.addTo(layerGroups.origins);
                focusBounds.extend([op.snapped_lat, op.snapped_lon]);
            }

            (area.routes || []).forEach(route => {
                const routeKey = `${area.area_id}_${route.facility_type}_${route.facility_id}`;
                const color = route.facility_type === 'hospital'
                    ? HOSPITAL_PALETTE[hospColorIdx++ % HOSPITAL_PALETTE.length]
                    : SHELTER_PALETTE[shelterColorIdx++ % SHELTER_PALETTE.length];
                route._uiColor = color;
                route._routeKey = routeKey;

                let routeLayerGroup = null;
                let altLayer = null;
                let routeBounds = L.latLngBounds([]);

                if (route.status === 'routed' && route.route_geojson) {
                    routeLayerGroup = L.layerGroup().addTo(layerGroups.routes);

                    const casing = L.geoJSON(route.route_geojson, {
                        style: {
                            color: '#ffffff',
                            weight: 8,
                            opacity: 0.9,
                            lineCap: 'round',
                            lineJoin: 'round',
                        },
                    });
                    const mainLine = L.geoJSON(route.route_geojson, {
                        style: {
                            color: color,
                            weight: 4.5,
                            opacity: 0.95,
                            lineCap: 'round',
                            lineJoin: 'round',
                        },
                    });

                    const roadListText = (route.road_names && route.road_names.length)
                        ? escapeHtml(route.road_names.slice(0, 6).join(' → '))
                        : 'Unnamed local street segments';

                    const popupHtml = `
                        <div style="font-size:12px; min-width:240px;">
                            <b style="color:${color};">
                                <i class="fa-solid ${route.facility_type === 'hospital' ? 'fa-hospital' : 'fa-house-chimney'}"></i>
                                ${escapeHtml(area.area_name)} → ${escapeHtml(route.facility_name)}
                            </b>
                            <span style="background:#dcfce7; color:#166534; font-size:10px; padding:1px 6px; border-radius:8px; font-weight:700; margin-left:4px;">STREET ROUTE</span>
                            <hr style="margin:6px 0;">
                            <b>Road Distance:</b> ${route.road_distance_km} km<br>
                            <b>Est. Travel Time:</b> ${route.estimated_travel_time_min} min<br>
                            <b>Segments / Nodes:</b> ${route.edge_count} edges / ${route.node_path_length} nodes<br>
                            <b>Roads:</b> ${roadListText}<br>
                            <div style="margin-top:6px; padding-top:6px; border-top:1px solid #e2e8f0;">
                                <b>Phase H Allocation (ID #${route.facility_id}):</b><br>
                                ${formatResourceLines(route.allocated_resources)}
                            </div>
                        </div>
                    `;

                    mainLine.bindTooltip(
                        `${escapeHtml(area.area_name)} → ${escapeHtml(route.facility_name)}: <b>${route.road_distance_km} km</b> (~${route.estimated_travel_time_min} min)`,
                        { sticky: true }
                    );
                    mainLine.bindPopup(popupHtml);

                    mainLine.on('mouseover', () => mainLine.setStyle({ weight: 7 }));
                    mainLine.on('mouseout', () => mainLine.setStyle({ weight: 4.5 }));

                    casing.addTo(routeLayerGroup);
                    mainLine.addTo(routeLayerGroup);

                    if (mainLine.getBounds().isValid()) {
                        routeBounds.extend(mainLine.getBounds());
                        focusBounds.extend(mainLine.getBounds());
                    }

                    if (route.alternative_route_geojson) {
                        altLayer = L.geoJSON(route.alternative_route_geojson, {
                            style: {
                                color: '#a855f7',
                                weight: 3.5,
                                dashArray: '7, 7',
                                opacity: 0.85,
                            },
                        });
                        altLayer.bindTooltip(
                            `Alternative Route → ${escapeHtml(route.facility_name)}: ${route.alternative_distance_km} km (~${route.alternative_travel_time_min} min)`,
                            { sticky: true }
                        );
                        altLayer.addTo(layerGroups.altRoutes);
                    }
                }

                let marker = null;
                if (route.latitude !== null && route.longitude !== null) {
                    marker = L.marker([route.latitude, route.longitude], {
                        icon: buildFacilityIcon(route.facility_type, route.status, color),
                        zIndexOffset: route.status === 'routed' ? 600 : 300,
                    });

                    const statusLabel = route.status === 'routed'
                        ? `<span style="background:#dcfce7;color:#166534;padding:1px 6px;border-radius:8px;font-size:10px;font-weight:700;">ROUTED</span>`
                        : route.status === 'excluded_out_of_coverage'
                            ? `<span style="background:#fef3c7;color:#92400e;padding:1px 6px;border-radius:8px;font-size:10px;font-weight:700;">OUT OF LOCAL COVERAGE</span>`
                            : `<span style="background:#fee2e2;color:#991b1b;padding:1px 6px;border-radius:8px;font-size:10px;font-weight:700;">UNREACHABLE</span>`;

                    marker.bindPopup(`
                        <div style="font-size:12px; min-width:230px;">
                            <b style="color:${color};">${escapeHtml(route.facility_name)}</b> ${statusLabel}
                            <div style="font-size:11px; color:#64748b; margin-top:2px;">
                                ${route.facility_type.toUpperCase()} · Facility ID #${route.facility_id}
                            </div>
                            <hr style="margin:6px 0;">
                            ${route.status === 'routed'
                                ? `<b>Road Distance:</b> ${route.road_distance_km} km<br><b>Est. Travel Time:</b> ${route.estimated_travel_time_min} min<br>`
                                : `<b>Status Note:</b> ${escapeHtml(route.status_reason)}<br>`
                            }
                            <b>Phase H Euclidean Dist:</b> ${route.phase_h_distance_km} km<br>
                            <div style="margin-top:6px; padding-top:6px; border-top:1px solid #e2e8f0;">
                                <b>Allocated Resources:</b><br>
                                ${formatResourceLines(route.allocated_resources)}
                            </div>
                        </div>
                    `);
                    marker.addTo(layerGroups.facilities);

                    if (route.status === 'routed') {
                        focusBounds.extend([route.latitude, route.longitude]);
                    }
                    if (!routeBounds.isValid()) {
                        routeBounds.extend([route.latitude, route.longitude]);
                    }
                }

                routeRegistry.set(routeKey, {
                    layerGroup: routeLayerGroup,
                    altLayer,
                    bounds: routeBounds,
                    marker,
                    route,
                });
            });
        });

        if (focusBounds.isValid()) {
            gisMap.fitBounds(focusBounds, { padding: [45, 45] });
        }

        renderSidebar(data);
    }

    function renderSidebar(data) {
        const sidebar = document.getElementById('gisSidebarContent');
        if (!sidebar) return;

        const s = data.summary;
        const net = data.network;

        const areasHtml = (data.areas || []).length === 0
            ? `<div class="gis-section-card" style="text-align:center; color:#64748b; font-size:12px;">
                    No saved geographical areas intersect this disaster polygon.
               </div>`
            : data.areas.map(area => {
                const origin = area.origin_point;
                const originHtml = origin
                    ? `<div class="gis-origin-meta">
                            <b><i class="fa-solid fa-location-crosshairs"></i> Road Origin:</b>
                            Node #${origin.node_id ?? 'N/A'} (${escapeHtml(origin.selection_method || '-')}) ·
                            Snap: ${origin.snap_distance_m ?? '-'} m
                       </div>`
                    : '';

                const routesHtml = (area.routes || []).length === 0
                    ? `<div style="font-size:11.5px; color:#64748b; font-style:italic;">No facilities allocated to this area by Phase H.</div>`
                    : area.routes.map(r => {
                        const typeBadge = r.facility_type === 'hospital'
                            ? `<span class="gis-badge gis-badge-hospital">Hospital #${r.facility_id}</span>`
                            : `<span class="gis-badge gis-badge-shelter">Shelter #${r.facility_id}</span>`;

                        const statusBadge = r.status === 'routed'
                            ? `<span class="gis-badge gis-badge-routed">Routed</span>`
                            : r.status === 'excluded_out_of_coverage'
                                ? `<span class="gis-badge gis-badge-excluded">Out of Coverage</span>`
                                : `<span class="gis-badge gis-badge-unreachable">Unreachable</span>`;

                        const cardStatusCls = r.status === 'excluded_out_of_coverage'
                            ? 'status-excluded'
                            : (r.status === 'unreachable' ? 'status-unreachable' : '');

                        const metricsHtml = r.status === 'routed'
                            ? `<div class="gis-metrics-row">
                                    <span><i class="fa-solid fa-road"></i> <b>${r.road_distance_km} km</b></span>
                                    <span><i class="fa-solid fa-clock"></i> <b>${r.estimated_travel_time_min} min</b></span>
                                    <span style="color:#64748b;">(Phase H straight: ${r.phase_h_distance_km} km)</span>
                               </div>
                               ${r.alternative_distance_km !== null
                                    ? `<div style="font-size:10.5px; color:#7e22ce;"><i class="fa-solid fa-code-branch"></i> Alt branch: ${r.alternative_distance_km} km · ${r.alternative_travel_time_min} min</div>`
                                    : ''
                               }
                               <div class="gis-streets-info">
                                    <b>Streets:</b> ${r.road_names && r.road_names.length ? escapeHtml(r.road_names.slice(0, 5).join(' → ')) : 'Local street segments'}
                                    ${r.destination_snap ? ` · Snap: ${r.destination_snap.snap_distance_m} m` : ''}
                               </div>`
                            : `<div class="gis-status-note">
                                    <i class="fa-solid fa-circle-info"></i> ${escapeHtml(r.status_reason)}
                               </div>`;

                        const controlsHtml = `
                            <div class="gis-route-actions">
                                ${r.status === 'routed'
                                    ? `<label class="gis-route-toggle-label">
                                            <input type="checkbox" class="gis-route-vis-toggle" data-route-key="${escapeHtml(r._routeKey)}" checked>
                                            Show route
                                       </label>`
                                    : `<span style="font-size:10.5px; color:#64748b;">No local street polyline</span>`
                                }
                                ${r.latitude !== null && r.longitude !== null
                                    ? `<button class="gis-focus-btn" data-route-key="${escapeHtml(r._routeKey)}">
                                            <i class="fa-solid fa-magnifying-glass-location"></i> Focus
                                       </button>`
                                    : ''
                                }
                            </div>
                        `;

                        return `
                            <div class="gis-route-card ${cardStatusCls}">
                                <div class="gis-route-top">
                                    <div class="gis-facility-title">
                                        <span class="gis-color-dot" style="background:${r._uiColor};"></span>
                                        <span>${escapeHtml(r.facility_name)}</span>
                                    </div>
                                    <div style="display:flex; gap:4px; flex-wrap:wrap; justify-content:flex-end;">
                                        ${typeBadge}
                                        ${statusBadge}
                                    </div>
                                </div>
                                <div class="gis-resources-list">
                                    ${formatResourceChips(r.allocated_resources)}
                                </div>
                                ${metricsHtml}
                                ${controlsHtml}
                            </div>
                        `;
                    }).join('');

                return `
                    <div class="gis-area-block">
                        <div class="gis-area-header">
                            <div>
                                <div class="gis-area-name"><i class="fa-solid fa-location-dot"></i> ${escapeHtml(area.area_name)}</div>
                                <div class="gis-area-sub">
                                    ${area.intersection_percentage}% overlap ·
                                    ${area.estimated_affected_population} people ·
                                    ${area.estimated_affected_houses} houses
                                </div>
                            </div>
                            <div style="font-size:10.5px; font-weight:700; color:#0f172a; white-space:nowrap;">
                                ${area.routed_count} routed
                            </div>
                        </div>
                        ${originHtml}
                        ${routesHtml}
                    </div>
                `;
            }).join('');

        const limitationsHtml = (data.limitation_notes || []).length > 0
            ? `<div class="gis-limitations-box">
                    <strong><i class="fa-solid fa-triangle-exclamation"></i> Routing &amp; Coverage Notes</strong>
                    <ul>
                        ${data.limitation_notes.map(n => `<li>${escapeHtml(n)}</li>`).join('')}
                    </ul>
               </div>`
            : '';

        sidebar.innerHTML = `
            <div class="gis-summary-grid">
                <div class="gis-kpi-card">
                    <div class="gis-kpi-label">Routed Branches</div>
                    <div class="gis-kpi-value accent-green">${s.routed_count} / ${s.total_facility_assignments}</div>
                </div>
                <div class="gis-kpi-card">
                    <div class="gis-kpi-label">Total Road Distance</div>
                    <div class="gis-kpi-value accent-blue">${s.total_road_distance_km} km</div>
                </div>
                <div class="gis-kpi-card">
                    <div class="gis-kpi-label">Avg Travel Time</div>
                    <div class="gis-kpi-value">${s.avg_travel_time_min !== null ? s.avg_travel_time_min + ' min' : 'N/A'}</div>
                </div>
                <div class="gis-kpi-card">
                    <div class="gis-kpi-label">Excluded / Unreach.</div>
                    <div class="gis-kpi-value ${s.excluded_out_of_coverage_count + s.unreachable_count > 0 ? 'accent-amber' : ''}">
                        ${s.excluded_out_of_coverage_count} / ${s.unreachable_count}
                    </div>
                </div>
            </div>

            <div class="gis-section-card">
                <div class="gis-section-title">
                    <span><i class="fa-solid fa-network-wired" style="color:#2563eb;"></i> Local OSMnx Road Graph</span>
                    <span class="gis-badge ${net.cache_hit ? 'gis-badge-routed' : 'gis-badge-hospital'}">
                        ${net.cache_hit ? 'Cache Hit' : 'Downloaded'}
                    </span>
                </div>
                <div class="gis-network-meta">
                    <div><b>Areas:</b> ${escapeHtml(net.areas_included.join(', '))}</div>
                    <div><b>Buffer:</b> ${(net.buffer_meters / 1000).toFixed(2)} km · <b>Nodes:</b> ${net.node_count} · <b>Edges:</b> ${net.edge_count}</div>
                    <div><b>Blocked Edges Removed:</b> ${net.blocked_edges_removed}</div>
                </div>
            </div>

            <div class="gis-section-card">
                <div class="gis-section-title">
                    <span><i class="fa-solid fa-sliders" style="color:#0284c7;"></i> Map Layer Controls</span>
                </div>
                <div class="gis-layer-toggles">
                    <label class="gis-toggle-item"><input type="checkbox" id="toggleLayerCoverage" checked> Coverage Buffer</label>
                    <label class="gis-toggle-item"><input type="checkbox" id="toggleLayerDisaster" checked> Disaster Zone</label>
                    <label class="gis-toggle-item"><input type="checkbox" id="toggleLayerAreas" checked> Affected Areas</label>
                    <label class="gis-toggle-item"><input type="checkbox" id="toggleLayerBlocked" checked> Blocked Roads</label>
                </div>
                <div class="gis-bulk-actions">
                    <button id="gisShowAllRoutesBtn" class="gis-mini-btn"><i class="fa-solid fa-eye"></i> Show All Routes</button>
                    <button id="gisHideAllRoutesBtn" class="gis-mini-btn"><i class="fa-solid fa-eye-slash"></i> Hide All Routes</button>
                </div>
            </div>

            ${areasHtml}

            ${limitationsHtml}

            <div class="gis-section-card" style="font-size:11px; color:#475569; line-height:1.5;">
                <div class="gis-section-title" style="margin-bottom:4px;">
                    <span><i class="fa-solid fa-calculator"></i> Methodology</span>
                </div>
                ${escapeHtml(data.methodology_note)}
            </div>
        `;

        wireSidebarInteractions();
    }

    function wireSidebarInteractions() {
        const layerCheckboxes = [
            ['toggleLayerCoverage', layerGroups.coverage],
            ['toggleLayerDisaster', layerGroups.disaster],
            ['toggleLayerAreas', layerGroups.areas],
            ['toggleLayerBlocked', layerGroups.blockedRoads],
        ];
        layerCheckboxes.forEach(([id, group]) => {
            const el = document.getElementById(id);
            if (!el || !group || !gisMap) return;
            el.addEventListener('change', () => {
                if (el.checked) {
                    if (!gisMap.hasLayer(group)) gisMap.addLayer(group);
                } else {
                    if (gisMap.hasLayer(group)) gisMap.removeLayer(group);
                }
            });
        });

        document.querySelectorAll('.gis-route-vis-toggle').forEach(cb => {
            cb.addEventListener('change', () => {
                const entry = routeRegistry.get(cb.dataset.routeKey);
                if (!entry) return;
                if (cb.checked) {
                    if (entry.layerGroup && !layerGroups.routes.hasLayer(entry.layerGroup)) {
                        layerGroups.routes.addLayer(entry.layerGroup);
                    }
                    if (entry.altLayer && !layerGroups.altRoutes.hasLayer(entry.altLayer)) {
                        layerGroups.altRoutes.addLayer(entry.altLayer);
                    }
                } else {
                    if (entry.layerGroup && layerGroups.routes.hasLayer(entry.layerGroup)) {
                        layerGroups.routes.removeLayer(entry.layerGroup);
                    }
                    if (entry.altLayer && layerGroups.altRoutes.hasLayer(entry.altLayer)) {
                        layerGroups.altRoutes.removeLayer(entry.altLayer);
                    }
                }
            });
        });

        document.querySelectorAll('.gis-focus-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const entry = routeRegistry.get(btn.dataset.routeKey);
                if (!entry || !gisMap) return;
                if (entry.bounds && entry.bounds.isValid()) {
                    gisMap.fitBounds(entry.bounds, { padding: [70, 70], maxZoom: 17 });
                }
                if (entry.marker) {
                    entry.marker.openPopup();
                }
            });
        });

        const showAllBtn = document.getElementById('gisShowAllRoutesBtn');
        const hideAllBtn = document.getElementById('gisHideAllRoutesBtn');
        if (showAllBtn) {
            showAllBtn.addEventListener('click', () => {
                document.querySelectorAll('.gis-route-vis-toggle').forEach(cb => {
                    if (!cb.checked) {
                        cb.checked = true;
                        cb.dispatchEvent(new Event('change'));
                    }
                });
            });
        }
        if (hideAllBtn) {
            hideAllBtn.addEventListener('click', () => {
                document.querySelectorAll('.gis-route-vis-toggle').forEach(cb => {
                    if (cb.checked) {
                        cb.checked = false;
                        cb.dispatchEvent(new Event('change'));
                    }
                });
            });
        }
    }

    // Global delegated listener for any "SHOW GIS ROUTING" button on Screen 1
    // (works inside Leaflet popups, #impactPanel, and disaster list cards)
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('.show-gis-routing-btn');
        if (!btn) return;
        const disasterId = btn.dataset.disasterId;
        if (!disasterId) return;
        e.preventDefault();
        e.stopPropagation();
        openGisRoutingScreen(disasterId);
    });

    window.AiGisRouting = {
        open: openGisRoutingScreen,
        close: closeGisRoutingScreen,
    };
})();
