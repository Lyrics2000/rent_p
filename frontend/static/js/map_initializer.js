// The map on the search page: the outline of the searched place, and a price pin for every property
var MAPINITIALIZER = MAPINITIALIZER || (function(){
    var _args = {}; // private
    var pins = null;
    var pinsByKey = {};
    var outline = null;
    var highlighted = null;

    // Everywhere outside the searched place is shaded
    const WORLD = [[-90, -360], [90, -360], [90, 360], [-90, 360]];

    const POPUP = {className: 'room-popup', minWidth: 250, maxWidth: 250, autoPanPadding: [16, 16]};

    const priceIcon = (amount, count) => L.divIcon({className: '', html: RoomCard.pin(amount, count), iconSize: [0, 0], popupAnchor: [0, -32]});

    // Rooms in one building share a point, so no zoom can ever pull them apart
    function inOneBuilding(cluster) {
        const pins = cluster.getAllChildMarkers();
        return pins.every(pin => pin.getLatLng().equals(pins[0].getLatLng()));
    }

    function clusterIcon(cluster) {
        if (inOneBuilding(cluster)) {
            const amounts = cluster.getAllChildMarkers().map(pin => pin.options.amount);
            return priceIcon(Math.min(...amounts), amounts.length);
        }
        return L.divIcon({className: '', html: `<span class="map-cluster">${cluster.getChildCount()}</span>`, iconSize: [42, 42]});
    }

    function drawOutline(rings, bounds) {
        if (outline) {
            outline.remove();
            outline = null;
        }
        if (rings.length > 0) {
            outline = L.polygon([WORLD, ...rings], {color: '#fb4e2e', weight: 2.5, fillColor: '#262626', fillOpacity: .25, interactive: false});
        } else if (bounds && _args.area.criteria_location) {
            // No boundary is known for this place, so circle it instead
            const center = L.latLng(_args.center);
            outline = L.circle(center, {
                color: '#fb4e2e',
                weight: 2.5,
                fillOpacity: 0,
                interactive: false,
                radius: Math.max(300, center.distanceTo([bounds.getNorth(), center.lng]))
            });
        }
        if (outline) outline.addTo(map);
    }

    function highlight(pin) {
        if (highlighted) highlighted.classList.remove('is-active');
        const icon = pin && pin.getElement();
        highlighted = icon ? icon.querySelector('.price-pin') : null;
        if (highlighted) highlighted.classList.add('is-active');
    }

    return {
        // center [lat, lng], area the data sent with the search, rings the outlines as lists of [lon, lat]
        init : function(Args) {
            _args = Args;
        },

        initializeMap : function() {
            const rings = (_args.rings || []).map(ring => ring.map(point => L.latLng(point[1], point[0])));
            const area = _args.area;

            // Fit the searched area before any tiles load
            let areaBounds = null;
            if (rings.length > 0) {
                areaBounds = L.latLngBounds(rings.flat());
            } else if (area.xminm !== undefined) {
                areaBounds = L.latLngBounds([area.xminm, area.yminm], [area.xmaxm, area.ymaxm]);
            }
            if (areaBounds) {
                map.fitBounds(areaBounds, {padding: [20, 20], maxZoom: 17, animate: false});
            } else {
                map.setView(_args.center, 15, {animate: false});
            }

            if (!pins) {
                L.tileLayer('https://{s}.google.com/vt/lyrs=m&x={x}&y={y}&z={z}',{
                    maxZoom: 20,
                    subdomains:['mt0','mt1','mt2','mt3']
                }).addTo(map);
                pins = L.markerClusterGroup({iconCreateFunction: clusterIcon, maxClusterRadius: 60, showCoverageOnHover: false}).addTo(map);
            }
            drawOutline(rings, areaBounds);
        },

        showRooms : function(rooms) {
            map.closePopup();
            pins.clearLayers();
            pinsByKey = {};
            highlighted = null;
            rooms.filter(room => room.card.point).forEach(room => {
                const card = room.card;
                const pin = L.marker(card.point, {
                    icon: priceIcon(card.amount),
                    amount: card.amount,
                    title: `${card.title} ${card.subtitle}`.trim()
                });
                pin.bindPopup(RoomCard.popup(room), POPUP);
                pin.on('mouseover', () => pin.openPopup());
                pin.on('popupopen', () => highlight(pin));
                pin.on('popupclose', () => highlight(null));
                pinsByKey[card.key] = pin;
            });
            pins.addLayers(Object.values(pinsByKey));
        },

        // Opens a room's card over its pin, or over the group its pin is hidden in
        focusRoom : function(room) {
            const pin = pinsByKey[room.card.key];
            if (!pin) return;
            const shown = pins.getVisibleParent(pin);
            if (shown === pin) {
                pin.openPopup();
                return;
            }
            const raised = shown && shown.getElement().querySelector('.price-pin') ? -32 : -14;
            L.popup({...POPUP, offset: [0, raised]}).setLatLng(shown ? shown.getLatLng() : pin.getLatLng()).setContent(RoomCard.popup(room)).openOn(map);
            highlight(shown);
        }
    };
}());
